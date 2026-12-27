"""Automated stage validation and reporting for DamSafe pipelines.

Provides machine-readable ``PASS`` / ``WARNING`` / ``FAIL`` validation
checks run before and after every pipeline stage.  Automation never
fabricates missing scientific evidence (such as vertical datum
confirmation, submerged bathymetry, breach parameters, or observed data).
"""

from __future__ import annotations

import datetime
import importlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from damsafe.core.constants import is_valid_provenance
from damsafe.data.dem_inspection import (
    _require_rasterio,
    compute_elevation_statistics,
)
from damsafe.data.metadata import (
    DatasetMetadata,
    calculate_sha256,
    validate_metadata_against_schema,
)
from damsafe.data.terrain_quality import (
    DEFAULT_BLOCK_SIZE,
    DEFAULT_MAX_PLAUSIBLE_ELEVATION_M,
    DEFAULT_MIN_PLAUSIBLE_ELEVATION_M,
)

STATUS_PASS: str = "PASS"
STATUS_WARNING: str = "WARNING"
STATUS_FAIL: str = "FAIL"

VALID_STATUSES: frozenset[str] = frozenset(
    {STATUS_PASS, STATUS_WARNING, STATUS_FAIL}
)

_STATUS_SEVERITY: dict[str, int] = {
    STATUS_PASS: 0,
    STATUS_WARNING: 1,
    STATUS_FAIL: 2,
}

#: Relative tolerance for comparing achieved vs requested raster resolution.
DEFAULT_RESOLUTION_REL_TOL: float = 0.05


def now_iso() -> str:
    """Return current UTC timestamp in ISO 8601 format."""
    return datetime.datetime.now(datetime.UTC).isoformat()


def compute_overall_status(statuses: list[str]) -> str:
    """Aggregate statuses using severity order FAIL > WARNING > PASS."""
    if not statuses:
        return STATUS_PASS
    return max(statuses, key=lambda s: _STATUS_SEVERITY.get(s, 2))


def _try_import_pyproj() -> Any | None:
    try:
        return importlib.import_module("pyproj")
    except ImportError:
        return None


def _crs_equal(crs_a: str, crs_b: str) -> bool | None:
    """Return True/False if CRS equivalence can be verified via pyproj."""
    pyproj = _try_import_pyproj()
    if pyproj is None:
        return crs_a.strip().upper() == crs_b.strip().upper()
    try:
        obj_a = pyproj.CRS.from_user_input(crs_a)
        obj_b = pyproj.CRS.from_user_input(crs_b)
        return bool(obj_a.equals(obj_b))
    except Exception:
        return None


@dataclass(frozen=True)
class CheckResult:
    """Outcome of a single automated technical check."""

    name: str
    status: str
    message: str
    details: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.status not in VALID_STATUSES:
            raise ValueError(
                f"Invalid check status '{self.status}'. "
                f"Must be one of: {sorted(VALID_STATUSES)}"
            )


@dataclass(frozen=True)
class StageValidationReport:
    """Validation report produced for one pipeline stage."""

    stage: str
    status: str
    timestamp: str
    checks: list[CheckResult]
    input_files: list[str] = field(default_factory=list)
    output_files: list[str] = field(default_factory=list)
    source_checksums: dict[str, str] = field(default_factory=dict)
    output_checksums: dict[str, str] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)
    reused_from_cache: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Serialize stage report to a JSON-compatible dict."""
        return asdict(self)

    def to_json(self, indent: int = 2) -> str:
        """Serialize stage report to formatted JSON."""
        return json.dumps(self.to_dict(), indent=indent)


@dataclass(frozen=True)
class PipelineValidationReport:
    """Consolidated machine-readable report for an entire pipeline run."""

    pipeline_id: str
    run_timestamp: str
    overall_status: str
    halted_at_stage: str | None
    halt_reason: str | None
    stages: list[StageValidationReport]

    def to_dict(self) -> dict[str, Any]:
        """Serialize pipeline report to a JSON-compatible dict."""
        return asdict(self)

    def to_json(self, indent: int = 2) -> str:
        """Serialize pipeline report to formatted JSON."""
        return json.dumps(self.to_dict(), indent=indent)


def validate_checksum(
    file_path: Path,
    expected_sha256: str,
    label: str = "file",
) -> CheckResult:
    """Verify a file's SHA-256 matches *expected_sha256*."""
    if not file_path.exists():
        return CheckResult(
            name=f"{label}_checksum",
            status=STATUS_FAIL,
            message=f"{label} disappeared before checksum verification: {file_path}",
        )
    actual = calculate_sha256(file_path)
    if actual != expected_sha256:
        return CheckResult(
            name=f"{label}_checksum",
            status=STATUS_FAIL,
            message=f"{label} checksum mismatch for {file_path.name}",
            details={"expected": expected_sha256, "actual": actual},
        )
    return CheckResult(
        name=f"{label}_checksum",
        status=STATUS_PASS,
        message=f"{label} SHA-256 verified unchanged for {file_path.name}",
        details={"sha256": actual},
    )


def validate_metadata_and_provenance(
    metadata: DatasetMetadata,
    *,
    raster_crs: str | None = None,
) -> list[CheckResult]:
    """Validate metadata completeness, provenance, and CRS consistency.

    Missing vertical datum produces ``WARNING`` (never fabricated).
    Contradictory declared vs actual raster CRS produces ``FAIL``.
    """
    checks: list[CheckResult] = []

    schema_issues = validate_metadata_against_schema(metadata)
    if schema_issues:
        checks.append(
            CheckResult(
                name="metadata_schema",
                status=STATUS_FAIL,
                message=f"Metadata schema validation failed: {'; '.join(schema_issues)}",
                details={"issues": schema_issues},
            )
        )
    else:
        checks.append(
            CheckResult(
                name="metadata_schema",
                status=STATUS_PASS,
                message="Metadata matches required schema fields.",
            )
        )

    if is_valid_provenance(metadata.provenance):
        checks.append(
            CheckResult(
                name="provenance_tag",
                status=STATUS_PASS,
                message=f"Valid provenance tag: {metadata.provenance}",
                details={"provenance": metadata.provenance},
            )
        )
    else:
        checks.append(
            CheckResult(
                name="provenance_tag",
                status=STATUS_FAIL,
                message=f"Invalid provenance tag: {metadata.provenance}",
            )
        )

    if metadata.vertical_datum is None:
        checks.append(
            CheckResult(
                name="vertical_datum",
                status=STATUS_WARNING,
                message=(
                    "Vertical datum is missing/unverified. Pipeline continues "
                    "for horizontal preprocessing only; no datum is assumed."
                ),
            )
        )
    else:
        checks.append(
            CheckResult(
                name="vertical_datum",
                status=STATUS_WARNING,
                message=(
                    f"Vertical datum '{metadata.vertical_datum}' is declared "
                    "but unverified against authoritative documentation."
                ),
                details={"vertical_datum": metadata.vertical_datum},
            )
        )

    # Detect contradictory horizontal CRS between metadata and actual raster.
    if metadata.horizontal_crs is not None and raster_crs is not None:
        equal = _crs_equal(metadata.horizontal_crs, raster_crs)
        if equal is False:
            checks.append(
                CheckResult(
                    name="crs_consistency",
                    status=STATUS_FAIL,
                    message=(
                        f"Contradictory CRS: metadata declares "
                        f"'{metadata.horizontal_crs}' but raster contains "
                        f"'{raster_crs}'."
                    ),
                    details={
                        "declared_crs": metadata.horizontal_crs,
                        "raster_crs": raster_crs,
                    },
                )
            )
        elif equal is None:
            checks.append(
                CheckResult(
                    name="crs_consistency",
                    status=STATUS_WARNING,
                    message="Could not verify CRS equivalence between metadata and raster.",
                    details={
                        "declared_crs": metadata.horizontal_crs,
                        "raster_crs": raster_crs,
                    },
                )
            )
        else:
            checks.append(
                CheckResult(
                    name="crs_consistency",
                    status=STATUS_PASS,
                    message="Declared metadata CRS matches actual raster CRS.",
                    details={"crs": raster_crs},
                )
            )

    return checks


def validate_raster_output(
    output_path: Path,
    *,
    expected_crs: str | int | None = None,
    expected_nodata: float | None = None,
    check_expected_nodata: bool = False,
    expected_resolution: tuple[float, float] | None = None,
    resolution_rel_tol: float = DEFAULT_RESOLUTION_REL_TOL,
    block_size: int = DEFAULT_BLOCK_SIZE,
) -> tuple[list[CheckResult], dict[str, Any]]:
    """Reopen and validate a produced GeoTIFF raster automatically."""
    checks: list[CheckResult] = []
    meta: dict[str, Any] = {}

    if not output_path.exists() or output_path.stat().st_size == 0:
        checks.append(
            CheckResult(
                name="output_exists",
                status=STATUS_FAIL,
                message=f"Output raster is missing or empty: {output_path}",
            )
        )
        return checks, meta

    rasterio = _require_rasterio()
    checksum = calculate_sha256(output_path)
    meta["sha256_checksum"] = checksum
    meta["file_size_bytes"] = output_path.stat().st_size

    try:
        with rasterio.open(output_path) as src:
            width = int(src.width)
            height = int(src.height)
            band_count = int(src.count)
            transform = src.transform
            bounds = src.bounds
            res_x = abs(float(src.res[0]))
            res_y = abs(float(src.res[1]))
            crs_str = str(src.crs) if src.crs is not None else None
            nodata = float(src.nodata) if src.nodata is not None else None
    except Exception as exc:
        checks.append(
            CheckResult(
                name="output_readable",
                status=STATUS_FAIL,
                message=f"Output raster could not be reopened: {exc}",
            )
        )
        return checks, meta

    meta.update(
        {
            "width": width,
            "height": height,
            "band_count": band_count,
            "crs": crs_str,
            "transform": [float(v) for v in tuple(transform)[:6]],
            "bounds": {
                "minx": float(bounds.left),
                "miny": float(bounds.bottom),
                "maxx": float(bounds.right),
                "maxy": float(bounds.top),
            },
            "pixel_resolution_x": res_x,
            "pixel_resolution_y": res_y,
            "nodata_value": nodata,
        }
    )

    checks.append(
        CheckResult(
            name="output_readable",
            status=STATUS_PASS,
            message=f"Output GeoTIFF reopened successfully ({width}x{height}, {band_count} band(s)).",
        )
    )

    # Dimensions & transform validity.
    if width <= 0 or height <= 0 or band_count <= 0:
        checks.append(
            CheckResult(
                name="raster_dimensions",
                status=STATUS_FAIL,
                message=f"Invalid raster dimensions: {width}x{height}x{band_count}",
            )
        )
    else:
        checks.append(
            CheckResult(
                name="raster_dimensions",
                status=STATUS_PASS,
                message=f"Valid dimensions: {width}x{height} ({band_count} band(s)).",
            )
        )

    if transform.a == 0 or transform.e == 0:
        checks.append(
            CheckResult(
                name="affine_transform",
                status=STATUS_FAIL,
                message=f"Degenerate affine transform: {tuple(transform)[:6]}",
            )
        )
    else:
        checks.append(
            CheckResult(
                name="affine_transform",
                status=STATUS_PASS,
                message="Affine transform has non-zero pixel scale.",
            )
        )

    if not (bounds.left < bounds.right and bounds.bottom < bounds.top):
        checks.append(
            CheckResult(
                name="raster_bounds",
                status=STATUS_FAIL,
                message=f"Invalid bounds ordering: {tuple(bounds)}",
            )
        )
    else:
        checks.append(
            CheckResult(
                name="raster_bounds",
                status=STATUS_PASS,
                message="Raster bounds are properly ordered.",
            )
        )

    # CRS verification.
    if crs_str is None:
        checks.append(
            CheckResult(
                name="output_crs",
                status=STATUS_FAIL,
                message="Output raster has no CRS assigned.",
            )
        )
    elif expected_crs is not None:
        equal = _crs_equal(crs_str, str(expected_crs))
        if equal is True:
            checks.append(
                CheckResult(
                    name="output_crs",
                    status=STATUS_PASS,
                    message=f"Output CRS matches expected {expected_crs}.",
                    details={"crs": crs_str},
                )
            )
        elif equal is False:
            checks.append(
                CheckResult(
                    name="output_crs",
                    status=STATUS_FAIL,
                    message=f"Output CRS '{crs_str}' does not match expected '{expected_crs}'.",
                )
            )
        else:
            checks.append(
                CheckResult(
                    name="output_crs",
                    status=STATUS_WARNING,
                    message=f"Could not compare output CRS '{crs_str}' against '{expected_crs}'.",
                )
            )
    else:
        checks.append(
            CheckResult(
                name="output_crs",
                status=STATUS_PASS,
                message=f"Output CRS present: {crs_str}",
            )
        )

    # Resolution check.
    if expected_resolution is not None:
        exp_x, exp_y = abs(float(expected_resolution[0])), abs(float(expected_resolution[1]))
        dx = abs(res_x - exp_x) / exp_x if exp_x > 0 else 0.0
        dy = abs(res_y - exp_y) / exp_y if exp_y > 0 else 0.0
        if dx <= resolution_rel_tol and dy <= resolution_rel_tol:
            checks.append(
                CheckResult(
                    name="output_resolution",
                    status=STATUS_PASS,
                    message=f"Output resolution ({res_x}, {res_y}) matches target ({exp_x}, {exp_y}).",
                )
            )
        else:
            checks.append(
                CheckResult(
                    name="output_resolution",
                    status=STATUS_FAIL,
                    message=(
                        f"Output resolution ({res_x}, {res_y}) differs from target "
                        f"({exp_x}, {exp_y}) beyond {resolution_rel_tol:.0%} tolerance."
                    ),
                )
            )

    # NoData preservation check.
    if check_expected_nodata and nodata != expected_nodata:
        checks.append(
            CheckResult(
                name="nodata_preservation",
                status=STATUS_FAIL,
                message=f"NoData mismatch: expected {expected_nodata}, got {nodata}.",
            )
        )
    elif nodata is None:
        checks.append(
            CheckResult(
                name="nodata_metadata",
                status=STATUS_WARNING,
                message="Output raster has no NoData value defined.",
            )
        )
    else:
        checks.append(
            CheckResult(
                name="nodata_preservation",
                status=STATUS_PASS,
                message=f"NoData value preserved: {nodata}",
            )
        )

    # Windowed elevation stats integrity check.
    stats = compute_elevation_statistics(output_path, block_size=block_size)
    meta["elevation_statistics"] = stats
    if stats["count"] == 0:
        checks.append(
            CheckResult(
                name="valid_pixels",
                status=STATUS_FAIL,
                message="Output raster contains zero valid pixels.",
            )
        )
    else:
        checks.append(
            CheckResult(
                name="valid_pixels",
                status=STATUS_PASS,
                message=f"Output contains {stats['count']} / {stats['total_pixels']} valid pixels.",
            )
        )
        if stats["min"] is not None and stats["min"] < DEFAULT_MIN_PLAUSIBLE_ELEVATION_M:
            checks.append(
                CheckResult(
                    name="elevation_range_low",
                    status=STATUS_WARNING,
                    message=f"Minimum elevation {stats['min']:.3f} is below {DEFAULT_MIN_PLAUSIBLE_ELEVATION_M} m.",
                )
            )
        if stats["max"] is not None and stats["max"] > DEFAULT_MAX_PLAUSIBLE_ELEVATION_M:
            checks.append(
                CheckResult(
                    name="elevation_range_high",
                    status=STATUS_WARNING,
                    message=f"Maximum elevation {stats['max']:.3f} is above {DEFAULT_MAX_PLAUSIBLE_ELEVATION_M} m.",
                )
            )

    return checks, meta


__all__ = [
    "DEFAULT_RESOLUTION_REL_TOL",
    "STATUS_FAIL",
    "STATUS_PASS",
    "STATUS_WARNING",
    "VALID_STATUSES",
    "CheckResult",
    "PipelineValidationReport",
    "StageValidationReport",
    "compute_overall_status",
    "now_iso",
    "validate_checksum",
    "validate_metadata_and_provenance",
    "validate_raster_output",
]
