"""Tests for the automated, stage-validated, resumable DamSafe pipeline.

All fixtures, outputs, states, and reports remain in ``tmp_path``.
No raw data or real project registries are modified.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

from damsafe.cli import main
from damsafe.core.paths import DATA_RAW_DIR
from damsafe.data.metadata import DatasetMetadata
from damsafe.pipeline.runner import (
    PIPELINE_REPORT_FILENAME,
    TEMP_FILE_SUFFIX,
    PipelineConfig,
    _promote_temp_safely,
    _safe_remove_temp,
    get_pipeline_status,
    run_pipeline,
)
from damsafe.pipeline.validation import (
    STATUS_FAIL,
    STATUS_PASS,
    STATUS_WARNING,
    compute_overall_status,
    validate_checksum,
    validate_metadata_and_provenance,
)

_HAS_GIS = all(
    importlib.util.find_spec(pkg) is not None
    for pkg in ("rasterio", "pyproj", "numpy")
)
requires_gis = pytest.mark.skipif(
    not _HAS_GIS,
    reason="rasterio, pyproj, and numpy are required for GeoTIFF pipeline tests",
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_geotiff(
    path: Path,
    *,
    crs: str | None = "EPSG:4326",
    bounds: tuple[float, float, float, float] = (77.70, 11.70, 77.95, 11.90),
    nodata: float | None = -9999.0,
) -> None:
    import numpy as np
    import rasterio
    from rasterio.crs import CRS
    from rasterio.transform import from_bounds

    data = np.full((8, 8), 240.0, dtype=np.float32)
    data[0, 0] = -9999.0
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=8,
        width=8,
        count=1,
        dtype=data.dtype,
        crs=CRS.from_user_input(crs) if crs is not None else None,
        transform=from_bounds(*bounds, 8, 8),
        nodata=nodata,
    ) as dst:
        dst.write(data, 1)


# ---------------------------------------------------------------------------
# Pure-Python validation, cleanup, and CLI tests
# ---------------------------------------------------------------------------

def test_compute_overall_status_priority() -> None:
    """Severity ordering is FAIL > WARNING > PASS."""
    assert compute_overall_status([]) == STATUS_PASS
    assert compute_overall_status([STATUS_PASS, STATUS_PASS]) == STATUS_PASS
    assert compute_overall_status([STATUS_PASS, STATUS_WARNING]) == STATUS_WARNING
    assert compute_overall_status([STATUS_WARNING, STATUS_FAIL, STATUS_PASS]) == STATUS_FAIL


def test_validate_checksum_pass_and_fail(tmp_path: Path) -> None:
    """Checksum validator detects matching and altered files."""
    f = tmp_path / "sample.bin"
    f.write_bytes(b"damsafe content")
    expected = _sha256(f)
    assert validate_checksum(f, expected).status == STATUS_PASS

    f.write_bytes(b"tampered content")
    assert validate_checksum(f, expected).status == STATUS_FAIL


def test_validate_metadata_warns_missing_datum_and_fails_contradictory_crs() -> None:
    """Missing vertical datum warns; contradictory CRS fails."""
    meta = DatasetMetadata(
        dataset_id="id-1",
        dataset_name="Test DEM",
        data_category="dem",
        original_filename="test.tif",
        file_format=".tif",
        sha256_checksum="a" * 64,
        horizontal_crs="EPSG:4326",
        vertical_datum=None,
        provenance="estimated",
    )
    checks = validate_metadata_and_provenance(meta, raster_crs="EPSG:4326")
    by_name = {c.name: c for c in checks}
    assert by_name["metadata_schema"].status == STATUS_PASS
    assert by_name["vertical_datum"].status == STATUS_WARNING
    assert by_name["crs_consistency"].status == STATUS_PASS

    # Contradictory CRS must FAIL.
    bad_checks = validate_metadata_and_provenance(meta, raster_crs="EPSG:32643")
    bad_by_name = {c.name: c for c in bad_checks}
    assert bad_by_name["crs_consistency"].status == STATUS_FAIL


def test_safe_remove_temp_protects_non_temp_and_source(tmp_path: Path) -> None:
    """Cleanup removes only *.damsafe_tmp.tif outside data/raw/."""
    source = tmp_path / "source.tif"
    source.write_bytes(b"keep me")
    normal_out = tmp_path / "valid_output.tif"
    normal_out.write_bytes(b"keep me too")
    temp_file = tmp_path / f"partial{TEMP_FILE_SUFFIX}"
    temp_file.write_bytes(b"incomplete")

    assert _safe_remove_temp(source, source) is False
    assert source.exists()
    assert _safe_remove_temp(normal_out, source) is False
    assert normal_out.exists()
    assert _safe_remove_temp(temp_file, source) is True
    assert not temp_file.exists()


def test_pipeline_preflight_blocks_unsafe_output_dir(tmp_path: Path) -> None:
    """Preflight halts if output_dir points inside data/raw/."""
    src = tmp_path / "src.tif"
    src.write_bytes(b"stub")
    report = run_pipeline(
        PipelineConfig(
            source_dem=src,
            output_dir=DATA_RAW_DIR / "dem",
            report_dir=tmp_path / "reports",
        )
    )
    assert report.overall_status == STATUS_FAIL
    assert report.halted_at_stage == "preflight"


def test_cli_pipeline_help_and_empty_status(tmp_path: Path, capsys) -> None:
    """CLI ``pipeline --help`` and empty ``pipeline status`` exit cleanly."""
    with pytest.raises(SystemExit) as exc_info:
        main(["pipeline", "--help"])
    assert exc_info.value.code == 0
    out = capsys.readouterr().out
    assert "run" in out
    assert "status" in out

    rc = main(["pipeline", "status", "--report-dir", str(tmp_path / "empty")])
    assert rc == 0
    assert "No pipeline run recorded" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# Real GeoTIFF end-to-end pipeline integration tests
# ---------------------------------------------------------------------------

@requires_gis
def test_pipeline_full_run_and_resume(tmp_path: Path) -> None:
    """Full automated pipeline validates every stage and resumes cleanly."""
    src = tmp_path / "mettur_syn.tif"
    out_dir = tmp_path / "processed"
    rep_dir = tmp_path / "reports"
    reg_dir = tmp_path / "registry"
    _write_geotiff(src, crs="EPSG:4326", bounds=(77.70, 11.70, 77.95, 11.90))
    before = _sha256(src)

    cfg = PipelineConfig(
        source_dem=src,
        output_dir=out_dir,
        report_dir=rep_dir,
        target_crs="EPSG:32643",
        resolution_x=4000.0,
        resolution_y=4000.0,
        resampling="bilinear",
        provenance="estimated",
        block_size=4,
        resume=True,
        register_source=True,
        registry_metadata_dir=reg_dir,
    )

    first = run_pipeline(cfg)
    assert first.overall_status == STATUS_WARNING  # unverified vertical datum
    assert first.halted_at_stage is None
    assert [s.stage for s in first.stages] == [
        "preflight",
        "ingest_assess",
        "reproject",
        "resample",
    ]
    assert _sha256(src) == before
    assert (rep_dir / PIPELINE_REPORT_FILENAME).exists()

    # Re-running with identical config resumes validated stages.
    second = run_pipeline(cfg)
    assert second.halted_at_stage is None
    reused_stages = {s.stage for s in second.stages if s.reused_from_cache}
    assert {"ingest_assess", "reproject", "resample"}.issubset(reused_stages)

    # Tampering with an output forces re-execution of that stage.
    rp_out = Path(
        next(s for s in first.stages if s.stage == "reproject").output_files[0]
    )
    rp_out.write_bytes(b"corrupted")
    third = run_pipeline(cfg)
    rp_stage = next(s for s in third.stages if s.stage == "reproject")
    assert rp_stage.reused_from_cache is False
    assert rp_stage.status in (STATUS_PASS, STATUS_WARNING)


@requires_gis
def test_pipeline_halts_on_missing_crs_and_contradictory_crs(tmp_path: Path) -> None:
    """Pipeline stops automatically on missing or contradictory CRS."""
    no_crs = tmp_path / "no_crs.tif"
    _write_geotiff(no_crs, crs=None)
    report = run_pipeline(
        PipelineConfig(
            source_dem=no_crs,
            output_dir=tmp_path / "out1",
            report_dir=tmp_path / "rep1",
            target_crs="EPSG:32643",
        )
    )
    assert report.overall_status == STATUS_FAIL
    assert report.halted_at_stage == "ingest_assess"
    assert all(s.stage != "reproject" for s in report.stages)

    valid_crs = tmp_path / "epsg4326.tif"
    _write_geotiff(valid_crs, crs="EPSG:4326")
    bad_meta_report = run_pipeline(
        PipelineConfig(
            source_dem=valid_crs,
            output_dir=tmp_path / "out2",
            report_dir=tmp_path / "rep2",
            declared_crs="EPSG:32643",
        )
    )
    assert bad_meta_report.overall_status == STATUS_FAIL
    assert bad_meta_report.halted_at_stage == "ingest_assess"


@requires_gis
def test_pipeline_cleans_temp_on_failure_preserving_source(tmp_path: Path) -> None:
    """Failing clip stage removes .damsafe_tmp.tif without touching source."""
    src = tmp_path / "src.tif"
    out_dir = tmp_path / "out"
    _write_geotiff(src, crs="EPSG:4326", bounds=(77.70, 11.70, 77.95, 11.90))
    before = _sha256(src)

    report = run_pipeline(
        PipelineConfig(
            source_dem=src,
            output_dir=out_dir,
            report_dir=tmp_path / "rep",
            clip_bounds=(10.0, 10.0, 11.0, 11.0),  # disjoint from raster
            geometry_crs="EPSG:4326",
        )
    )
    assert report.overall_status == STATUS_FAIL
    assert report.halted_at_stage == "clip"
    assert _sha256(src) == before
    leftover_temps = list(out_dir.glob(f"*{TEMP_FILE_SUFFIX}")) if out_dir.exists() else []
    assert leftover_temps == []


@requires_gis
def test_cli_pipeline_run_and_status(tmp_path: Path, capsys) -> None:
    """CLI ``pipeline run`` and ``pipeline status`` work end-to-end."""
    src = tmp_path / "cli_pl.tif"
    out_dir = tmp_path / "out"
    rep_dir = tmp_path / "rep"
    _write_geotiff(src, crs="EPSG:4326", bounds=(77.70, 11.70, 77.95, 11.90))

    rc = main([
        "pipeline", "run", str(src),
        "--target-crs", "EPSG:32643",
        "--output-dir", str(out_dir),
        "--report-dir", str(rep_dir),
    ])
    assert rc == 0
    assert "Overall status: WARNING" in capsys.readouterr().out

    rc_status = main(["pipeline", "status", "--report-dir", str(rep_dir)])
    assert rc_status == 0
    status_out = capsys.readouterr().out
    assert "Overall status: WARNING" in status_out

    status = get_pipeline_status(report_dir=rep_dir)
    assert status["report_exists"] is True
    assert json.loads((rep_dir / PIPELINE_REPORT_FILENAME).read_text(encoding="utf-8"))["overall_status"] == STATUS_WARNING


# ---------------------------------------------------------------------------
# Dry-run, existing-output protection, CRS mismatch, and idempotency tests
# ---------------------------------------------------------------------------

def test_promote_temp_safely_protects_existing_outputs(tmp_path: Path) -> None:
    """_promote_temp_safely never silently overwrites a different valid output."""
    existing = tmp_path / "stage_out.tif"
    existing.write_bytes(b"original valid output")

    # Different content writes to a deterministic content-addressed path.
    new_temp = tmp_path / f"stage_out{TEMP_FILE_SUFFIX}"
    new_temp.write_bytes(b"new different output")
    promoted = _promote_temp_safely(new_temp, existing)
    assert existing.read_bytes() == b"original valid output"
    assert promoted != existing
    assert promoted.exists()
    assert promoted.read_bytes() == b"new different output"
    assert not new_temp.exists()

    # Identical content is idempotent: removes temp and returns existing.
    same_temp = tmp_path / f"same{TEMP_FILE_SUFFIX}"
    same_temp.write_bytes(b"original valid output")
    reused = _promote_temp_safely(same_temp, existing)
    assert reused == existing
    assert not same_temp.exists()


@requires_gis
def test_dry_run_performs_no_filesystem_modifications(tmp_path: Path, capsys) -> None:
    """Dry-run creates zero output, report, state, or registry files."""
    src = tmp_path / "mettur_dry.tif"
    out_dir = tmp_path / "out_dry"
    rep_dir = tmp_path / "rep_dry"
    reg_dir = tmp_path / "reg_dry"
    _write_geotiff(src, crs="EPSG:4326", bounds=(77.70, 11.70, 77.95, 11.90))
    before = _sha256(src)

    rc = main([
        "pipeline", "run", str(src),
        "--dry-run",
        "--target-crs", "EPSG:32643",
        "--clip-bounds", "77.70", "11.70", "77.95", "11.90",
        "--geometry-crs", "EPSG:4326",
        "--reproject-geometry",
        "--resolution-x", "3000.0",
        "--resolution-y", "3000.0",
        "--output-dir", str(out_dir),
        "--report-dir", str(rep_dir),
        "--register",
        "--registry-metadata-dir", str(reg_dir),
    ])
    assert rc == 0
    stdout = capsys.readouterr().out
    assert "Dry-Run Plan" in stdout
    assert "Planned stages (no files written):" in stdout
    assert not out_dir.exists()
    assert not rep_dir.exists()
    assert not reg_dir.exists()
    assert _sha256(src) == before


@requires_gis
def test_dry_run_fails_on_invalid_crs_mismatch_and_bounds(tmp_path: Path) -> None:
    """Dry-run rejects invalid target CRS, CRS mismatch, and invalid bounds."""
    src = tmp_path / "mettur_bad.tif"
    _write_geotiff(src, crs="EPSG:4326", bounds=(77.70, 11.70, 77.95, 11.90))

    bad_crs = run_pipeline(
        PipelineConfig(
            source_dem=src,
            output_dir=tmp_path / "out",
            report_dir=tmp_path / "rep",
            target_crs="INVALID_CRS",
            dry_run=True,
        )
    )
    assert bad_crs.overall_status == STATUS_FAIL

    # CRS mismatch after reproject without --reproject-geometry must FAIL.
    mismatch = run_pipeline(
        PipelineConfig(
            source_dem=src,
            output_dir=tmp_path / "out",
            report_dir=tmp_path / "rep",
            target_crs="EPSG:32643",
            clip_bounds=(77.70, 11.70, 77.95, 11.90),
            geometry_crs="EPSG:4326",
            reproject_geometry=False,
            dry_run=True,
        )
    )
    assert mismatch.overall_status == STATUS_FAIL
    assert any(c.name == "clip_crs_mismatch" for c in mismatch.stages[0].checks)

    bad_bounds = run_pipeline(
        PipelineConfig(
            source_dem=src,
            output_dir=tmp_path / "out",
            report_dir=tmp_path / "rep",
            clip_bounds=(77.95, 11.90, 77.70, 11.70),
            geometry_crs="EPSG:4326",
            dry_run=True,
        )
    )
    assert bad_bounds.overall_status == STATUS_FAIL


@requires_gis
def test_failed_stage_preserves_previous_valid_outputs_and_idempotent(
    tmp_path: Path,
) -> None:
    """Re-run with same config is idempotent; failing downstream keeps prior valid output."""
    src = tmp_path / "idem.tif"
    out_dir = tmp_path / "out"
    rep_dir = tmp_path / "rep"
    _write_geotiff(src, crs="EPSG:4326", bounds=(77.70, 11.70, 77.95, 11.90))

    # Initial valid run with reproject + clip (EPSG:4326 bounds transformed to EPSG:32643).
    valid_cfg = PipelineConfig(
        source_dem=src,
        output_dir=out_dir,
        report_dir=rep_dir,
        target_crs="EPSG:32643",
        clip_bounds=(77.70, 11.70, 77.95, 11.90),
        geometry_crs="EPSG:4326",
        reproject_geometry=True,
    )
    r1 = run_pipeline(valid_cfg)
    assert r1.halted_at_stage is None
    rp_file = Path(next(s for s in r1.stages if s.stage == "reproject").output_files[0])
    clip_file = Path(next(s for s in r1.stages if s.stage == "clip").output_files[0])
    rp_sum = _sha256(rp_file)
    clip_sum = _sha256(clip_file)

    # Second run with identical config is idempotent (reuses outputs).
    r2 = run_pipeline(valid_cfg)
    assert r2.halted_at_stage is None
    assert _sha256(rp_file) == rp_sum
    assert _sha256(clip_file) == clip_sum

    # Failing clip (disjoint bounds) must preserve previous valid outputs.
    fail_cfg = PipelineConfig(
        source_dem=src,
        output_dir=out_dir,
        report_dir=rep_dir,
        target_crs="EPSG:32643",
        clip_bounds=(10.0, 10.0, 11.0, 11.0),
        geometry_crs="EPSG:4326",
        reproject_geometry=True,
    )
    r3 = run_pipeline(fail_cfg)
    assert r3.overall_status == STATUS_FAIL
    assert r3.halted_at_stage == "clip"
    assert rp_file.exists() and _sha256(rp_file) == rp_sum
    assert clip_file.exists() and _sha256(clip_file) == clip_sum


def test_cli_pipeline_run_help_shows_dry_run(capsys) -> None:
    """``pipeline run --help`` explicitly lists ``--dry-run``."""
    with pytest.raises(SystemExit) as exc_info:
        main(["pipeline", "run", "--help"])
    assert exc_info.value.code == 0
    assert "--dry-run" in capsys.readouterr().out


def test_cli_pipeline_run_passes_dry_run_flag(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CLI forwards ``--dry-run`` into ``PipelineConfig.dry_run``."""
    from damsafe import cli
    from damsafe.pipeline.validation import PipelineValidationReport

    captured_configs: list[PipelineConfig] = []

    def _fake_run(cfg: PipelineConfig) -> PipelineValidationReport:
        captured_configs.append(cfg)
        return PipelineValidationReport(
            pipeline_id="test",
            run_timestamp="2026-12-26T00:00:00+00:00",
            overall_status=STATUS_PASS,
            halted_at_stage=None,
            halt_reason=None,
            stages=[],
        )

    monkeypatch.setattr(cli, "run_pipeline", _fake_run)
    src = tmp_path / "dummy.tif"
    src.write_bytes(b"stub")

    assert main(["pipeline", "run", str(src), "--dry-run"]) == 0
    assert main(["pipeline", "run", str(src)]) == 0
    assert [c.dry_run for c in captured_configs] == [True, False]


@requires_gis
def test_pipeline_different_configs_do_not_overwrite_each_other(tmp_path: Path) -> None:
    """Different target CRS configs produce distinct files and keep both intact."""
    src = tmp_path / "multi_cfg.tif"
    out_dir = tmp_path / "out"
    rep_dir = tmp_path / "rep"
    _write_geotiff(src, crs="EPSG:4326", bounds=(77.70, 11.70, 77.95, 11.90))

    r1 = run_pipeline(
        PipelineConfig(
            source_dem=src,
            output_dir=out_dir,
            report_dir=rep_dir,
            target_crs="EPSG:32643",
        )
    )
    out1 = Path(next(s for s in r1.stages if s.stage == "reproject").output_files[0])
    sum1 = _sha256(out1)

    r2 = run_pipeline(
        PipelineConfig(
            source_dem=src,
            output_dir=out_dir,
            report_dir=rep_dir,
            target_crs="EPSG:3857",
        )
    )
    out2 = Path(next(s for s in r2.stages if s.stage == "reproject").output_files[0])
    assert out1 != out2
    assert out1.exists() and _sha256(out1) == sum1
    assert out2.exists()
