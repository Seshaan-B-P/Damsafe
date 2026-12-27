"""Resumable, automatically validated terrain-preprocessing pipeline.

Executes preflight checks, DEM quality assessment, and optional horizontal
reprojection, clipping, and resampling stages with automated validation
after every stage, safe temporary-file cleanup, checksum verification, and
resume support from the last successfully validated stage.

Never deletes original inputs or previously validated outputs.
Never assumes a horizontal CRS or vertical datum.
"""

from __future__ import annotations

import hashlib
import importlib
import importlib.util
import json
import shutil
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from damsafe.core.constants import PROVENANCE_ESTIMATED, is_valid_provenance
from damsafe.core.logging import get_logger
from damsafe.core.paths import DATA_METADATA_DIR, DATA_PROCESSED_DIR, DATA_RAW_DIR
from damsafe.data.metadata import calculate_sha256
from damsafe.data.registry import DatasetRegistry
from damsafe.data.terrain_quality import DEFAULT_BLOCK_SIZE, assess_terrain_dem
from damsafe.pipeline.validation import (
    STATUS_FAIL,
    STATUS_PASS,
    STATUS_WARNING,
    CheckResult,
    PipelineValidationReport,
    StageValidationReport,
    compute_overall_status,
    now_iso,
    validate_checksum,
    validate_metadata_and_provenance,
    validate_raster_output,
)
from damsafe.preprocessing.dem_clipping import clip_raster
from damsafe.preprocessing.dem_resampling import resample_raster
from damsafe.preprocessing.raster_processing import reproject_raster

logger = get_logger(__name__)

DEFAULT_PIPELINE_REPORT_DIR: Path = DATA_METADATA_DIR / "pipeline"
PIPELINE_STATE_FILENAME: str = "pipeline_state.json"
PIPELINE_REPORT_FILENAME: str = "pipeline_report.json"

#: Explicit suffix used for incomplete temporary files safe to clean up.
TEMP_FILE_SUFFIX: str = ".damsafe_tmp.tif"


@dataclass(frozen=True)
class PipelineConfig:
    """Configuration for an automated DamSafe terrain pipeline run."""

    source_dem: Path
    output_dir: Path = DATA_PROCESSED_DIR
    report_dir: Path = DEFAULT_PIPELINE_REPORT_DIR
    target_crs: str | None = None
    clip_bounds: tuple[float, float, float, float] | None = None
    geometry_crs: str | None = None
    reproject_geometry: bool = False
    resolution_x: float | None = None
    resolution_y: float | None = None
    resampling: str = "bilinear"
    provenance: str = PROVENANCE_ESTIMATED
    vertical_datum: str | None = None
    declared_crs: str | None = None
    block_size: int = DEFAULT_BLOCK_SIZE
    resume: bool = True
    register_source: bool = False
    registry_metadata_dir: Path | None = None
    dry_run: bool = False


def _config_signature(payload: dict[str, Any]) -> str:
    """Return a deterministic SHA-256 signature for a stage config dict."""
    canonical = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _safe_remove_temp(temp_path: Path, source_path: Path) -> bool:
    """Remove *temp_path* only if it is unmistakably an incomplete temp file.

    Never deletes original inputs, valid outputs, or anything in ``data/raw/``.
    """
    if not temp_path.name.endswith(TEMP_FILE_SUFFIX):
        logger.warning("Refusing to remove non-temp file: %s", temp_path)
        return False
    resolved = temp_path.resolve()
    if resolved == source_path.resolve():
        logger.warning("Refusing to remove source file: %s", temp_path)
        return False
    if resolved.is_relative_to(DATA_RAW_DIR.resolve()):
        logger.warning("Refusing to remove file inside data/raw/: %s", temp_path)
        return False
    if temp_path.exists():
        temp_path.unlink()
        return True
    return False


def _load_state(state_path: Path) -> dict[str, Any]:
    if not state_path.exists():
        return {"stages": {}}
    try:
        loaded = json.loads(state_path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict) and isinstance(loaded.get("stages"), dict):
            return loaded
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Could not read pipeline state %s: %s", state_path, exc)
    return {"stages": {}}


def _save_state(state_path: Path, state: dict[str, Any]) -> None:
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(state, indent=2), encoding="utf-8")


def _can_resume_stage(
    state: dict[str, Any],
    stage_name: str,
    signature: str,
    expected_input_checksum: str,
) -> tuple[bool, Path | None, str | None]:
    """Check whether a stage can safely be reused from previous validation."""
    record = state.get("stages", {}).get(stage_name)
    if not isinstance(record, dict):
        return False, None, None
    if record.get("status") not in (STATUS_PASS, STATUS_WARNING):
        return False, None, None
    if record.get("config_signature") != signature:
        return False, None, None
    if record.get("input_checksum") != expected_input_checksum:
        return False, None, None

    out_path_str = record.get("output_path")
    out_checksum = record.get("output_checksum")
    if out_path_str is None:
        # Stages without file outputs (e.g. ingest_assess) can resume if signature matches.
        return True, None, expected_input_checksum

    out_path = Path(out_path_str)
    if not out_path.exists() or not out_checksum:
        return False, None, None
    if calculate_sha256(out_path) != out_checksum:
        return False, None, None
    return True, out_path, out_checksum


def _record_stage_and_report(
    *,
    stage_report: StageValidationReport,
    state: dict[str, Any],
    state_path: Path,
    signature: str,
    input_checksum: str,
    output_path: Path | None,
    output_checksum: str | None,
) -> None:
    state.setdefault("stages", {})[stage_report.stage] = {
        "status": stage_report.status,
        "timestamp": stage_report.timestamp,
        "config_signature": signature,
        "input_checksum": input_checksum,
        "output_path": str(output_path) if output_path else None,
        "output_checksum": output_checksum,
        "report": stage_report.to_dict(),
    }
    _save_state(state_path, state)


def _save_final_report(
    report: PipelineValidationReport,
    report_dir: Path,
) -> Path:
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / PIPELINE_REPORT_FILENAME
    report_path.write_text(report.to_json(indent=2), encoding="utf-8")
    return report_path


def _deterministic_output_path(
    output_dir: Path,
    stem: str,
    stage_name: str,
    config_signature: str,
) -> Path:
    """Return a deterministic output path scoped to stage config signature."""
    return output_dir / f"{stem}_{stage_name}_{config_signature[:12]}.tif"


def _promote_temp_safely(temp_out: Path, final_out: Path) -> Path:
    """Promote *temp_out* without silently overwriting a different valid output.

    - If *final_out* does not exist, atomically moves *temp_out* there.
    - If *final_out* exists with identical SHA-256, discards *temp_out* and
      returns *final_out* (idempotent).
    - If *final_out* exists with different content, preserves *final_out* and
      moves *temp_out* to a deterministic content-addressed filename.
    """
    if not final_out.exists():
        temp_out.replace(final_out)
        return final_out

    new_sum = calculate_sha256(temp_out)
    old_sum = calculate_sha256(final_out)
    if new_sum == old_sum:
        temp_out.unlink()
        return final_out

    alt_out = final_out.with_name(f"{final_out.stem}_{new_sum[:8]}{final_out.suffix}")
    if not alt_out.exists():
        temp_out.replace(alt_out)
        return alt_out
    temp_out.unlink()
    return alt_out


def _free_disk_bytes(path: Path) -> int | None:
    """Return free disk bytes on the nearest existing ancestor of *path*."""
    candidate = path.resolve()
    while not candidate.exists():
        parent = candidate.parent
        if parent == candidate:
            return None
        candidate = parent
    try:
        return int(shutil.disk_usage(candidate).free)
    except OSError:
        return None


def _run_dry_run_checks(
    config: PipelineConfig,
    preflight_checks: list[CheckResult],
    source_path: Path,
    source_checksum: str,
    output_dir: Path,
    pipeline_id: str,
    run_timestamp: str,
) -> PipelineValidationReport:
    """Perform full read-only validation and planning with ZERO filesystem writes."""
    checks = list(preflight_checks)
    planned_stages: list[dict[str, Any]] = []
    source_crs_str: str | None = None
    width = height = band_count = 0
    itemsize = 4
    est_bytes = 0

    try:
        rasterio = importlib.import_module("rasterio")
        pyproj = importlib.import_module("pyproj")
    except ImportError:
        rasterio = None
        pyproj = None

    if rasterio is not None and source_path.exists() and source_path.is_file():
        try:
            with rasterio.open(source_path) as src:
                width = int(src.width)
                height = int(src.height)
                band_count = int(src.count)
                source_crs_str = str(src.crs) if src.crs is not None else None
                try:
                    import numpy as np  # type: ignore[import-not-found]

                    itemsize = int(np.dtype(src.dtypes[0]).itemsize)
                except (ImportError, TypeError, ValueError) as exc:
                    logger.debug("Could not inspect dtype itemsize in dry-run: %s", exc)
                est_bytes = width * height * band_count * itemsize
                src_bounds = src.bounds
                src_crs_obj = src.crs
            checks.append(
                CheckResult(
                    name="source_readable",
                    status=STATUS_PASS,
                    message=f"Source DEM readable ({width}x{height}, {band_count} band(s)).",
                )
            )
        except Exception as exc:
            checks.append(
                CheckResult(
                    name="source_readable",
                    status=STATUS_FAIL,
                    message=f"Source DEM could not be opened: {exc}",
                )
            )
            src_bounds = None
            src_crs_obj = None
    else:
        src_bounds = None
        src_crs_obj = None

    if source_crs_str is None and src_bounds is not None:
        checks.append(
            CheckResult(
                name="source_crs",
                status=STATUS_FAIL,
                message="Source DEM has no CRS defined; no CRS is assumed.",
            )
        )
    elif source_crs_str is not None:
        checks.append(
            CheckResult(
                name="source_crs",
                status=STATUS_PASS,
                message=f"Source CRS present: {source_crs_str}",
            )
        )

    if config.vertical_datum is None:
        checks.append(
            CheckResult(
                name="vertical_datum",
                status=STATUS_WARNING,
                message="Vertical datum is unverified/unspecified; no datum is assumed.",
            )
        )

    if config.declared_crs is not None and source_crs_str is not None and pyproj is not None:
        try:
            d_obj = pyproj.CRS.from_user_input(config.declared_crs)
            s_obj = pyproj.CRS.from_user_input(source_crs_str)
            if not d_obj.equals(s_obj):
                checks.append(
                    CheckResult(
                        name="declared_crs_consistency",
                        status=STATUS_FAIL,
                        message=(
                            f"Declared CRS '{config.declared_crs}' contradicts "
                            f"source raster CRS '{source_crs_str}'."
                        ),
                    )
                )
        except Exception as exc:
            checks.append(
                CheckResult(
                    name="declared_crs_valid",
                    status=STATUS_FAIL,
                    message=f"Invalid declared_crs '{config.declared_crs}': {exc}",
                )
            )

    # Track effective CRS across planned stages.
    effective_crs_str = source_crs_str
    planned_stages.append({"stage": "ingest_assess", "output_path": None})

    # Plan reproject stage.
    if config.target_crs is not None:
        rp_sig = _config_signature(
            {
                "stage": "reproject",
                "target_crs": config.target_crs,
                "resampling": config.resampling,
                "block_size": config.block_size,
            }
        )
        rp_out = _deterministic_output_path(output_dir, source_path.stem, "reproject", rp_sig)
        if pyproj is not None:
            try:
                target_crs_obj = pyproj.CRS.from_user_input(config.target_crs)
                checks.append(
                    CheckResult(
                        name="target_crs_valid",
                        status=STATUS_PASS,
                        message=f"Target CRS valid: {config.target_crs}",
                    )
                )
                effective_crs_str = str(config.target_crs)
                if rasterio is not None and src_crs_obj is not None and src_bounds is not None:
                    from rasterio.warp import calculate_default_transform  # type: ignore[import-not-found]

                    _, est_w, est_h = calculate_default_transform(
                        src_crs_obj, target_crs_obj, width, height, *src_bounds
                    )
                    est_rp_bytes = int(est_w) * int(est_h) * band_count * itemsize
                    est_bytes += est_rp_bytes
                    planned_stages.append(
                        {
                            "stage": "reproject",
                            "output_path": str(rp_out),
                            "estimated_dimensions": [int(est_w), int(est_h)],
                            "estimated_bytes": est_rp_bytes,
                            "exists": rp_out.exists(),
                        }
                    )
                else:
                    planned_stages.append(
                        {"stage": "reproject", "output_path": str(rp_out), "exists": rp_out.exists()}
                    )
            except Exception as exc:
                checks.append(
                    CheckResult(
                        name="target_crs_valid",
                        status=STATUS_FAIL,
                        message=f"Invalid target_crs '{config.target_crs}': {exc}",
                    )
                )

    # Plan clip stage.
    if config.clip_bounds is not None:
        minx, miny, maxx, maxy = config.clip_bounds
        if not (minx < maxx and miny < maxy):
            checks.append(
                CheckResult(
                    name="clip_bounds_valid",
                    status=STATUS_FAIL,
                    message=f"Invalid clip bounds ordering: {config.clip_bounds}",
                )
            )
        else:
            checks.append(
                CheckResult(
                    name="clip_bounds_valid",
                    status=STATUS_PASS,
                    message=f"Clip bounds structurally valid: {config.clip_bounds}",
                )
            )

        if config.geometry_crs is not None and pyproj is not None:
            try:
                g_obj = pyproj.CRS.from_user_input(config.geometry_crs)
                checks.append(
                    CheckResult(
                        name="geometry_crs_valid",
                        status=STATUS_PASS,
                        message=f"Geometry CRS valid: {config.geometry_crs}",
                    )
                )
                if effective_crs_str is not None:
                    eff_obj = pyproj.CRS.from_user_input(effective_crs_str)
                    if not g_obj.equals(eff_obj) and not config.reproject_geometry:
                        checks.append(
                            CheckResult(
                                name="clip_crs_mismatch",
                                status=STATUS_FAIL,
                                message=(
                                    f"Geometry CRS '{config.geometry_crs}' does not match "
                                    f"stage CRS '{effective_crs_str}'. Pass "
                                    "--reproject-geometry to transform bounds explicitly."
                                ),
                            )
                        )
            except Exception as exc:
                checks.append(
                    CheckResult(
                        name="geometry_crs_valid",
                        status=STATUS_FAIL,
                        message=f"Invalid geometry_crs '{config.geometry_crs}': {exc}",
                    )
                )

        clip_sig = _config_signature(
            {
                "stage": "clip",
                "clip_bounds": list(config.clip_bounds),
                "geometry_crs": config.geometry_crs,
                "reproject_geometry": config.reproject_geometry,
            }
        )
        clip_out = _deterministic_output_path(output_dir, source_path.stem, "clip", clip_sig)
        planned_stages.append(
            {
                "stage": "clip",
                "output_path": str(clip_out),
                "clip_bounds": list(config.clip_bounds),
                "geometry_crs": config.geometry_crs,
                "reproject_geometry": config.reproject_geometry,
                "exists": clip_out.exists(),
            }
        )

    # Plan resample stage.
    if config.resolution_x is not None and config.resolution_y is not None:
        if config.resolution_x <= 0 or config.resolution_y <= 0:
            checks.append(
                CheckResult(
                    name="resample_resolution_positive",
                    status=STATUS_FAIL,
                    message=(
                        f"Resampling resolution must be positive: "
                        f"({config.resolution_x}, {config.resolution_y})"
                    ),
                )
            )
        rs_sig = _config_signature(
            {
                "stage": "resample",
                "resolution_x": config.resolution_x,
                "resolution_y": config.resolution_y,
                "resampling": config.resampling,
            }
        )
        rs_out = _deterministic_output_path(output_dir, source_path.stem, "resample", rs_sig)
        planned_stages.append(
            {
                "stage": "resample",
                "output_path": str(rs_out),
                "target_resolution": [config.resolution_x, config.resolution_y],
                "method": config.resampling,
                "exists": rs_out.exists(),
            }
        )

    # Warn if any planned output already exists (will be preserved / resumed).
    for stage_info in planned_stages:
        if stage_info.get("exists"):
            checks.append(
                CheckResult(
                    name=f"existing_output_{stage_info['stage']}",
                    status=STATUS_WARNING,
                    message=(
                        f"Existing output detected at {stage_info['output_path']}; "
                        "it will be reused if valid or preserved (never silently overwritten)."
                    ),
                )
            )

    # Disk space check.
    free_bytes = _free_disk_bytes(output_dir)
    if free_bytes is not None and est_bytes > 0:
        if free_bytes < est_bytes:
            checks.append(
                CheckResult(
                    name="disk_space",
                    status=STATUS_FAIL,
                    message=(
                        f"Insufficient free disk space: {free_bytes} bytes free, "
                        f"~{est_bytes} bytes estimated."
                    ),
                )
            )
        else:
            checks.append(
                CheckResult(
                    name="disk_space",
                    status=STATUS_PASS,
                    message=(
                        f"Disk space OK: ~{est_bytes / (1024 * 1024):.2f} MiB estimated, "
                        f"{free_bytes / (1024 * 1024):.1f} MiB free."
                    ),
                )
            )

    overall = compute_overall_status([c.status for c in checks])
    dry_report = StageValidationReport(
        stage="dry_run",
        status=overall,
        timestamp=now_iso(),
        checks=checks,
        input_files=[str(source_path)],
        source_checksums={str(source_path): source_checksum} if source_checksum else {},
        metadata={
            "dry_run": True,
            "planned_stages": planned_stages,
            "estimated_total_bytes": est_bytes,
            "free_disk_bytes": free_bytes,
            "memory_notes": (
                "CPU-only, sequential execution. Reproject/resample use bounded "
                "GDAL warp_mem_limit=64 MiB; clip reads/writes band by band "
                "(no full custom tiled warping claimed)."
            ),
        },
    )
    return PipelineValidationReport(
        pipeline_id=pipeline_id,
        run_timestamp=run_timestamp,
        overall_status=overall,
        halted_at_stage="dry_run" if overall == STATUS_FAIL else None,
        halt_reason="Dry-run detected one or more critical issues." if overall == STATUS_FAIL else None,
        stages=[dry_report],
    )


def run_pipeline(config: PipelineConfig) -> PipelineValidationReport:
    """Execute the automated DamSafe terrain pipeline with validation & resume."""
    pipeline_id = str(uuid.uuid4())
    run_timestamp = now_iso()
    source_path = Path(config.source_dem)
    output_dir = Path(config.output_dir)
    report_dir = Path(config.report_dir)
    state_path = report_dir / PIPELINE_STATE_FILENAME

    state = _load_state(state_path) if config.resume else {"stages": {}}
    stages: list[StageValidationReport] = []

    def _halt(stage_name: str, reason: str) -> PipelineValidationReport:
        overall = compute_overall_status([s.status for s in stages] + [STATUS_FAIL])
        report = PipelineValidationReport(
            pipeline_id=pipeline_id,
            run_timestamp=run_timestamp,
            overall_status=overall,
            halted_at_stage=stage_name,
            halt_reason=reason,
            stages=stages,
        )
        _save_final_report(report, report_dir)
        return report

    # ------------------------------------------------------------------
    # Stage 1: Preflight checks
    # ------------------------------------------------------------------
    preflight_checks: list[CheckResult] = []
    source_checksum = ""

    if not source_path.exists() or not source_path.is_file():
        preflight_checks.append(
            CheckResult(
                name="source_exists",
                status=STATUS_FAIL,
                message=f"Source DEM file not found: {source_path}",
            )
        )
    else:
        source_checksum = calculate_sha256(source_path)
        preflight_checks.append(
            CheckResult(
                name="source_exists",
                status=STATUS_PASS,
                message=f"Source DEM exists ({source_path.stat().st_size} bytes).",
                details={"sha256": source_checksum},
            )
        )

    for pkg in ("rasterio", "pyproj", "numpy"):
        available = importlib.util.find_spec(pkg) is not None
        preflight_checks.append(
            CheckResult(
                name=f"dependency_{pkg}",
                status=STATUS_PASS if available else STATUS_FAIL,
                message=(
                    f"Required GIS package '{pkg}' is available."
                    if available
                    else f"Required GIS package '{pkg}' is not installed."
                ),
            )
        )

    if output_dir.resolve().is_relative_to(DATA_RAW_DIR.resolve()):
        preflight_checks.append(
            CheckResult(
                name="output_dir_safe",
                status=STATUS_FAIL,
                message="Output directory must not reside inside data/raw/.",
            )
        )
    else:
        preflight_checks.append(
            CheckResult(
                name="output_dir_safe",
                status=STATUS_PASS,
                message=f"Output directory is separate from data/raw/: {output_dir}",
            )
        )

    if not is_valid_provenance(config.provenance):
        preflight_checks.append(
            CheckResult(
                name="provenance_arg",
                status=STATUS_FAIL,
                message=f"Invalid provenance tag: {config.provenance}",
            )
        )

    if config.clip_bounds is not None and config.geometry_crs is None:
        preflight_checks.append(
            CheckResult(
                name="clip_geometry_crs",
                status=STATUS_FAIL,
                message="clip_bounds requires explicit geometry_crs; no CRS is assumed.",
            )
        )

    if (config.resolution_x is None) != (config.resolution_y is None):
        preflight_checks.append(
            CheckResult(
                name="resample_resolution_pair",
                status=STATUS_FAIL,
                message="Both resolution_x and resolution_y must be specified together.",
            )
        )

    if config.block_size <= 0:
        preflight_checks.append(
            CheckResult(
                name="block_size",
                status=STATUS_FAIL,
                message=f"block_size must be positive: got {config.block_size}",
            )
        )

    preflight_status = compute_overall_status([c.status for c in preflight_checks])
    if config.dry_run:
        return _run_dry_run_checks(
            config=config,
            preflight_checks=preflight_checks,
            source_path=source_path,
            source_checksum=source_checksum,
            output_dir=output_dir,
            pipeline_id=pipeline_id,
            run_timestamp=run_timestamp,
        )

    preflight_report = StageValidationReport(
        stage="preflight",
        status=preflight_status,
        timestamp=now_iso(),
        checks=preflight_checks,
        input_files=[str(source_path)],
        source_checksums={str(source_path): source_checksum} if source_checksum else {},
    )
    stages.append(preflight_report)
    if preflight_status == STATUS_FAIL:
        return _halt("preflight", "One or more preflight checks failed.")

    # ------------------------------------------------------------------
    # Stage 2: Terrain Ingestion & Quality Assessment
    # ------------------------------------------------------------------
    assess_sig = _config_signature(
        {
            "stage": "ingest_assess",
            "provenance": config.provenance,
            "vertical_datum": config.vertical_datum,
            "declared_crs": config.declared_crs,
            "block_size": config.block_size,
        }
    )
    reusable, _, _ = (
        _can_resume_stage(state, "ingest_assess", assess_sig, source_checksum)
        if config.resume
        else (False, None, None)
    )

    current_path = source_path
    current_checksum = source_checksum
    current_nodata: float | None = None
    source_crs: str | None = None

    if reusable:
        prev = state["stages"]["ingest_assess"]["report"]
        current_nodata = prev.get("metadata", {}).get("nodata_value")
        source_crs = prev.get("metadata", {}).get("crs")
        stages.append(
            StageValidationReport(
                stage="ingest_assess",
                status=prev["status"],
                timestamp=now_iso(),
                checks=[
                    CheckResult(
                        name="resumed",
                        status=STATUS_PASS,
                        message="Reused previously validated ingest_assess stage.",
                    )
                ],
                input_files=[str(source_path)],
                source_checksums={str(source_path): source_checksum},
                metadata=prev.get("metadata", {}),
                reused_from_cache=True,
            )
        )
    else:
        assess_checks: list[CheckResult] = []
        terrain_report = assess_terrain_dem(
            source_path,
            provenance=config.provenance,
            vertical_datum=config.vertical_datum,
            block_size=config.block_size,
        )
        source_crs = terrain_report.crs
        current_nodata = terrain_report.nodata_value

        if not terrain_report.is_valid_geotiff:
            assess_checks.append(
                CheckResult(
                    name="geotiff_valid",
                    status=STATUS_FAIL,
                    message="; ".join(terrain_report.issues) or "Invalid GeoTIFF.",
                )
            )
        else:
            assess_checks.append(
                CheckResult(
                    name="geotiff_valid",
                    status=STATUS_PASS,
                    message=f"Valid GeoTIFF ({terrain_report.width}x{terrain_report.height}).",
                )
            )
            for issue in terrain_report.issues:
                assess_checks.append(
                    CheckResult(
                        name="terrain_issue",
                        status=STATUS_FAIL,
                        message=issue,
                    )
                )
            for warning in terrain_report.warnings:
                assess_checks.append(
                    CheckResult(
                        name="terrain_warning",
                        status=STATUS_WARNING,
                        message=warning,
                    )
                )

        # Detect contradictory declared CRS vs actual raster CRS.
        if config.declared_crs is not None and source_crs is not None:
            from damsafe.pipeline.validation import _crs_equal

            equal = _crs_equal(config.declared_crs, source_crs)
            if equal is False:
                assess_checks.append(
                    CheckResult(
                        name="crs_consistency",
                        status=STATUS_FAIL,
                        message=(
                            f"Contradictory CRS: declared '{config.declared_crs}' "
                            f"does not match raster CRS '{source_crs}'."
                        ),
                    )
                )

        # Verify source file remained unchanged.
        assess_checks.append(validate_checksum(source_path, source_checksum, label="source"))

        # Optional registry validation/registration.
        if config.register_source and terrain_report.is_valid_geotiff:
            reg = DatasetRegistry(metadata_dir=config.registry_metadata_dir)
            meta = reg.register(
                file_path=source_path,
                data_category="dem",
                provenance=config.provenance,
                horizontal_crs=source_crs,
                vertical_datum=config.vertical_datum,
                spatial_bounds=terrain_report.bounds,
                verification_status="unverified",
            )
            assess_checks.extend(
                validate_metadata_and_provenance(meta, raster_crs=source_crs)
            )

        assess_status = compute_overall_status([c.status for c in assess_checks])
        assess_meta = {
            "crs": source_crs,
            "nodata_value": current_nodata,
            "vertical_datum_status": terrain_report.vertical_datum_status,
            "elevation_min": terrain_report.elevation_min,
            "elevation_max": terrain_report.elevation_max,
            "elevation_mean": terrain_report.elevation_mean,
            "elevation_std": terrain_report.elevation_std,
            "valid_pixel_count": terrain_report.valid_pixel_count,
            "total_pixel_count": terrain_report.total_pixel_count,
        }
        assess_report = StageValidationReport(
            stage="ingest_assess",
            status=assess_status,
            timestamp=now_iso(),
            checks=assess_checks,
            input_files=[str(source_path)],
            source_checksums={str(source_path): source_checksum},
            metadata=assess_meta,
        )
        stages.append(assess_report)
        _record_stage_and_report(
            stage_report=assess_report,
            state=state,
            state_path=state_path,
            signature=assess_sig,
            input_checksum=source_checksum,
            output_path=None,
            output_checksum=None,
        )
        if assess_status == STATUS_FAIL:
            return _halt("ingest_assess", "Terrain assessment detected critical unsafe condition.")

    # ------------------------------------------------------------------
    # Stage 3: Reproject (optional)
    # ------------------------------------------------------------------
    if config.target_crs is not None:
        rp_sig = _config_signature(
            {
                "stage": "reproject",
                "target_crs": config.target_crs,
                "resampling": config.resampling,
                "block_size": config.block_size,
            }
        )
        final_out = _deterministic_output_path(output_dir, source_path.stem, "reproject", rp_sig)
        temp_out = output_dir / f"{final_out.stem}{TEMP_FILE_SUFFIX}"
        reusable, cached_out, cached_sum = (
            _can_resume_stage(state, "reproject", rp_sig, current_checksum)
            if config.resume
            else (False, None, None)
        )
        if reusable and cached_out is not None and cached_sum is not None:
            stages.append(
                StageValidationReport(
                    stage="reproject",
                    status=state["stages"]["reproject"]["status"],
                    timestamp=now_iso(),
                    checks=[
                        CheckResult(
                            name="resumed",
                            status=STATUS_PASS,
                            message="Reused previously validated reproject output.",
                        )
                    ],
                    input_files=[str(current_path)],
                    output_files=[str(cached_out)],
                    source_checksums={str(current_path): current_checksum},
                    output_checksums={str(cached_out): cached_sum},
                    reused_from_cache=True,
                )
            )
            current_path = cached_out
            current_checksum = cached_sum
        else:
            output_dir.mkdir(parents=True, exist_ok=True)
            _safe_remove_temp(temp_out, source_path)
            checks: list[CheckResult] = []
            out_meta: dict[str, Any] = {}
            try:
                reproject_raster(
                    source_path=current_path,
                    target_crs=config.target_crs,
                    output_path=temp_out,
                    resampling=config.resampling,
                    block_size=config.block_size,
                )
                checks.append(validate_checksum(current_path, current_checksum, label="input"))
                val_checks, out_meta = validate_raster_output(
                    temp_out,
                    expected_crs=config.target_crs,
                    expected_nodata=current_nodata,
                    check_expected_nodata=True,
                    block_size=config.block_size,
                )
                checks.extend(val_checks)
            except Exception as exc:
                _safe_remove_temp(temp_out, source_path)
                checks.append(
                    CheckResult(
                        name="reproject_execution",
                        status=STATUS_FAIL,
                        message=f"Reprojection failed: {exc}",
                    )
                )

            rp_status = compute_overall_status([c.status for c in checks])
            if rp_status == STATUS_FAIL:
                _safe_remove_temp(temp_out, source_path)
                rp_report = StageValidationReport(
                    stage="reproject",
                    status=rp_status,
                    timestamp=now_iso(),
                    checks=checks,
                    input_files=[str(current_path)],
                    source_checksums={str(current_path): current_checksum},
                    metadata=out_meta,
                )
                stages.append(rp_report)
                return _halt("reproject", "Reprojection failed automated validation.")

            promoted_out = _promote_temp_safely(temp_out, final_out)
            new_checksum = calculate_sha256(promoted_out)
            rp_report = StageValidationReport(
                stage="reproject",
                status=rp_status,
                timestamp=now_iso(),
                checks=checks,
                input_files=[str(current_path)],
                output_files=[str(promoted_out)],
                source_checksums={str(current_path): current_checksum},
                output_checksums={str(promoted_out): new_checksum},
                metadata=out_meta,
            )
            stages.append(rp_report)
            _record_stage_and_report(
                stage_report=rp_report,
                state=state,
                state_path=state_path,
                signature=rp_sig,
                input_checksum=current_checksum,
                output_path=promoted_out,
                output_checksum=new_checksum,
            )
            current_path = promoted_out
            current_checksum = new_checksum

    # ------------------------------------------------------------------
    # Stage 4: Clip (optional)
    # ------------------------------------------------------------------
    if config.clip_bounds is not None:
        clip_sig = _config_signature(
            {
                "stage": "clip",
                "clip_bounds": list(config.clip_bounds),
                "geometry_crs": config.geometry_crs,
                "reproject_geometry": config.reproject_geometry,
            }
        )
        final_out = _deterministic_output_path(output_dir, source_path.stem, "clip", clip_sig)
        temp_out = output_dir / f"{final_out.stem}{TEMP_FILE_SUFFIX}"
        reusable, cached_out, cached_sum = (
            _can_resume_stage(state, "clip", clip_sig, current_checksum)
            if config.resume
            else (False, None, None)
        )
        if reusable and cached_out is not None and cached_sum is not None:
            stages.append(
                StageValidationReport(
                    stage="clip",
                    status=state["stages"]["clip"]["status"],
                    timestamp=now_iso(),
                    checks=[
                        CheckResult(
                            name="resumed",
                            status=STATUS_PASS,
                            message="Reused previously validated clip output.",
                        )
                    ],
                    input_files=[str(current_path)],
                    output_files=[str(cached_out)],
                    source_checksums={str(current_path): current_checksum},
                    output_checksums={str(cached_out): cached_sum},
                    reused_from_cache=True,
                )
            )
            current_path = cached_out
            current_checksum = cached_sum
        else:
            output_dir.mkdir(parents=True, exist_ok=True)
            _safe_remove_temp(temp_out, source_path)
            checks = []
            out_meta = {}
            try:
                clip_raster(
                    source_path=current_path,
                    bounds=config.clip_bounds,
                    geometry_crs=config.geometry_crs,
                    output_path=temp_out,
                    reproject_geometry=config.reproject_geometry,
                )
                checks.append(validate_checksum(current_path, current_checksum, label="input"))
                val_checks, out_meta = validate_raster_output(
                    temp_out,
                    expected_nodata=current_nodata,
                    check_expected_nodata=True,
                    block_size=config.block_size,
                )
                checks.extend(val_checks)
            except Exception as exc:
                _safe_remove_temp(temp_out, source_path)
                checks.append(
                    CheckResult(
                        name="clip_execution",
                        status=STATUS_FAIL,
                        message=f"Clipping failed: {exc}",
                    )
                )

            clip_status = compute_overall_status([c.status for c in checks])
            if clip_status == STATUS_FAIL:
                _safe_remove_temp(temp_out, source_path)
                clip_report = StageValidationReport(
                    stage="clip",
                    status=clip_status,
                    timestamp=now_iso(),
                    checks=checks,
                    input_files=[str(current_path)],
                    source_checksums={str(current_path): current_checksum},
                    metadata=out_meta,
                )
                stages.append(clip_report)
                return _halt("clip", "Clipping failed automated validation.")

            promoted_out = _promote_temp_safely(temp_out, final_out)
            new_checksum = calculate_sha256(promoted_out)
            clip_report = StageValidationReport(
                stage="clip",
                status=clip_status,
                timestamp=now_iso(),
                checks=checks,
                input_files=[str(current_path)],
                output_files=[str(promoted_out)],
                source_checksums={str(current_path): current_checksum},
                output_checksums={str(promoted_out): new_checksum},
                metadata=out_meta,
            )
            stages.append(clip_report)
            _record_stage_and_report(
                stage_report=clip_report,
                state=state,
                state_path=state_path,
                signature=clip_sig,
                input_checksum=current_checksum,
                output_path=promoted_out,
                output_checksum=new_checksum,
            )
            current_path = promoted_out
            current_checksum = new_checksum

    # ------------------------------------------------------------------
    # Stage 5: Resample (optional)
    # ------------------------------------------------------------------
    if config.resolution_x is not None and config.resolution_y is not None:
        rs_sig = _config_signature(
            {
                "stage": "resample",
                "resolution_x": config.resolution_x,
                "resolution_y": config.resolution_y,
                "resampling": config.resampling,
            }
        )
        final_out = _deterministic_output_path(output_dir, source_path.stem, "resample", rs_sig)
        temp_out = output_dir / f"{final_out.stem}{TEMP_FILE_SUFFIX}"
        reusable, cached_out, cached_sum = (
            _can_resume_stage(state, "resample", rs_sig, current_checksum)
            if config.resume
            else (False, None, None)
        )
        if reusable and cached_out is not None and cached_sum is not None:
            stages.append(
                StageValidationReport(
                    stage="resample",
                    status=state["stages"]["resample"]["status"],
                    timestamp=now_iso(),
                    checks=[
                        CheckResult(
                            name="resumed",
                            status=STATUS_PASS,
                            message="Reused previously validated resample output.",
                        )
                    ],
                    input_files=[str(current_path)],
                    output_files=[str(cached_out)],
                    source_checksums={str(current_path): current_checksum},
                    output_checksums={str(cached_out): cached_sum},
                    reused_from_cache=True,
                )
            )
        else:
            output_dir.mkdir(parents=True, exist_ok=True)
            _safe_remove_temp(temp_out, source_path)
            checks = []
            out_meta = {}
            try:
                resample_raster(
                    source_path=current_path,
                    resolution_x=config.resolution_x,
                    resolution_y=config.resolution_y,
                    output_path=temp_out,
                    method=config.resampling,
                )
                checks.append(validate_checksum(current_path, current_checksum, label="input"))
                val_checks, out_meta = validate_raster_output(
                    temp_out,
                    expected_nodata=current_nodata,
                    check_expected_nodata=True,
                    expected_resolution=(config.resolution_x, config.resolution_y),
                    block_size=config.block_size,
                )
                checks.extend(val_checks)
            except Exception as exc:
                _safe_remove_temp(temp_out, source_path)
                checks.append(
                    CheckResult(
                        name="resample_execution",
                        status=STATUS_FAIL,
                        message=f"Resampling failed: {exc}",
                    )
                )

            rs_status = compute_overall_status([c.status for c in checks])
            if rs_status == STATUS_FAIL:
                _safe_remove_temp(temp_out, source_path)
                rs_report = StageValidationReport(
                    stage="resample",
                    status=rs_status,
                    timestamp=now_iso(),
                    checks=checks,
                    input_files=[str(current_path)],
                    source_checksums={str(current_path): current_checksum},
                    metadata=out_meta,
                )
                stages.append(rs_report)
                return _halt("resample", "Resampling failed automated validation.")

            promoted_out = _promote_temp_safely(temp_out, final_out)
            new_checksum = calculate_sha256(promoted_out)
            rs_report = StageValidationReport(
                stage="resample",
                status=rs_status,
                timestamp=now_iso(),
                checks=checks,
                input_files=[str(current_path)],
                output_files=[str(promoted_out)],
                source_checksums={str(current_path): current_checksum},
                output_checksums={str(promoted_out): new_checksum},
                metadata=out_meta,
            )
            stages.append(rs_report)
            _record_stage_and_report(
                stage_report=rs_report,
                state=state,
                state_path=state_path,
                signature=rs_sig,
                input_checksum=current_checksum,
                output_path=promoted_out,
                output_checksum=new_checksum,
            )

    overall = compute_overall_status([s.status for s in stages])
    final_report = PipelineValidationReport(
        pipeline_id=pipeline_id,
        run_timestamp=run_timestamp,
        overall_status=overall,
        halted_at_stage=None,
        halt_reason=None,
        stages=stages,
    )
    _save_final_report(final_report, report_dir)
    return final_report


def get_pipeline_status(report_dir: Path | None = None) -> dict[str, Any]:
    """Return latest saved pipeline validation report and stage state."""
    target_dir = Path(report_dir) if report_dir else DEFAULT_PIPELINE_REPORT_DIR
    report_path = target_dir / PIPELINE_REPORT_FILENAME
    state_path = target_dir / PIPELINE_STATE_FILENAME

    if not report_path.exists():
        return {
            "report_exists": False,
            "report_path": str(report_path),
            "overall_status": None,
            "halted_at_stage": None,
            "halt_reason": None,
            "stages": [],
        }

    report_data = json.loads(report_path.read_text(encoding="utf-8"))
    state_data = _load_state(state_path)
    return {
        "report_exists": True,
        "report_path": str(report_path),
        "pipeline_id": report_data.get("pipeline_id"),
        "run_timestamp": report_data.get("run_timestamp"),
        "overall_status": report_data.get("overall_status"),
        "halted_at_stage": report_data.get("halted_at_stage"),
        "halt_reason": report_data.get("halt_reason"),
        "stages": report_data.get("stages", []),
        "cached_stage_names": sorted(state_data.get("stages", {}).keys()),
    }


def serialize_pipeline_config(config: PipelineConfig) -> dict[str, Any]:
    """Serialize a :class:`PipelineConfig` to a JSON-compatible dictionary."""
    data = asdict(config)
    for key in ("source_dem", "output_dir", "report_dir", "registry_metadata_dir"):
        if data.get(key) is not None:
            data[key] = str(data[key])
    return data


__all__ = [
    "DEFAULT_PIPELINE_REPORT_DIR",
    "PIPELINE_REPORT_FILENAME",
    "PIPELINE_STATE_FILENAME",
    "TEMP_FILE_SUFFIX",
    "PipelineConfig",
    "get_pipeline_status",
    "run_pipeline",
    "serialize_pipeline_config",
]
