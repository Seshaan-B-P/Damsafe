"""Synthetic tests for NRSC Bhuvan CartoDEM planning, safe import, and CLI.

Never uses real Bhuvan credentials, network access, or download quota.
All fixtures, archives, registries, and reports live in ``tmp_path``.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import zipfile
from pathlib import Path

import pytest

from damsafe.cli import main
from damsafe.data import bhuvan
from damsafe.data.bhuvan import (
    BHUVAN_DAILY_DOWNLOAD_LIMIT,
    BHUVAN_PORTAL_URL,
    INITIAL_METTUR_AOI,
    BoundingBox,
    DownloadQuotaTracker,
    assess_imported_bhuvan_dems,
    extract_zip_safely,
    generate_aoi_manifest,
    get_bhuvan_status,
    import_bhuvan_incoming,
    inspect_zip_safely,
    open_bhuvan_portal,
    save_aoi_manifest,
)
from damsafe.data.registry import DatasetRegistry

_HAS_GIS = all(
    importlib.util.find_spec(pkg) is not None
    for pkg in ("rasterio", "pyproj", "numpy")
)
requires_gis = pytest.mark.skipif(
    not _HAS_GIS,
    reason="rasterio, pyproj, and numpy are required for GeoTIFF tests",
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

    data = np.full((6, 6), 240.0, dtype=np.float32)
    data[0, 0] = -9999.0
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=6,
        width=6,
        count=1,
        dtype=data.dtype,
        crs=CRS.from_user_input(crs) if crs is not None else None,
        transform=from_bounds(*bounds, 6, 6),
        nodata=nodata,
    ) as dst:
        dst.write(data, 1)


# ---------------------------------------------------------------------------
# Pure-Python AOI, quota, portal, and ZIP safety tests
# ---------------------------------------------------------------------------

def test_initial_mettur_aoi_and_validation() -> None:
    """Initial Mettur AOI matches specification and invalid bounds fail."""
    assert INITIAL_METTUR_AOI.west == 77.70
    assert INITIAL_METTUR_AOI.east == 77.95
    assert INITIAL_METTUR_AOI.south == 11.70
    assert INITIAL_METTUR_AOI.north == 11.90

    with pytest.raises(ValueError, match="west"):
        BoundingBox(west=78.0, south=11.0, east=77.0, north=12.0)
    with pytest.raises(ValueError, match="south"):
        BoundingBox(west=77.0, south=12.0, east=78.0, north=11.0)
    with pytest.raises(ValueError, match="Longitude"):
        BoundingBox(west=-181.0, south=11.0, east=78.0, north=12.0)
    with pytest.raises(ValueError, match="Latitude"):
        BoundingBox(west=77.0, south=-91.0, east=78.0, north=12.0)
    with pytest.raises(ValueError, match="finite"):
        BoundingBox(west=float("nan"), south=11.0, east=78.0, north=12.0)


def test_aoi_manifest_generation_and_save(tmp_path: Path) -> None:
    """AOI manifest records EPSG:4326, tile IDs, limit, and non-final flag."""
    manifest = generate_aoi_manifest(
        selected_tiles=["C43F11", "C43F12"],
        tile_metadata={"C43F11": {"notes": "user-selected tile"}},
    )
    assert manifest.crs == "EPSG:4326"
    assert manifest.portal_url == BHUVAN_PORTAL_URL
    assert manifest.daily_download_limit == BHUVAN_DAILY_DOWNLOAD_LIMIT
    assert manifest.is_final_simulation_domain is False
    assert manifest.selected_tiles == ["C43F11", "C43F12"]

    out = tmp_path / "aoi_manifest.json"
    save_aoi_manifest(manifest, output_path=out)
    parsed = json.loads(out.read_text(encoding="utf-8"))
    assert parsed["product"] == "CartoDEM Version-3 R1"
    assert parsed["bounds"]["west"] == 77.70


def test_quota_tracker_records_and_deduplicates(tmp_path: Path) -> None:
    """Quota tracker enforces 10/day counting and deduplicates SHA-256."""
    ledger = tmp_path / "quota.json"
    tracker = DownloadQuotaTracker(ledger_path=ledger, daily_limit=2)
    assert tracker.count_for_date("2026-12-24") == 0
    assert tracker.remaining_for_date("2026-12-24") == 2

    tracker.record_download("tile1.zip", "a" * 64, date_str="2026-12-24")
    # Duplicate checksum must not double-count.
    tracker.record_download("tile1_copy.zip", "a" * 64, date_str="2026-12-24")
    assert tracker.count_for_date("2026-12-24") == 1
    assert tracker.remaining_for_date("2026-12-24") == 1

    tracker.record_download("tile2.zip", "b" * 64, date_str="2026-12-24")
    assert tracker.remaining_for_date("2026-12-24") == 0


def test_open_bhuvan_portal_uses_official_url(monkeypatch: pytest.MonkeyPatch) -> None:
    """Portal launcher opens only the official NRSC Bhuvan URL."""
    called: list[str] = []

    def _fake_open(url: str) -> bool:
        called.append(url)
        return True

    monkeypatch.setattr(bhuvan.webbrowser, "open", _fake_open)
    assert open_bhuvan_portal() is True
    assert called == [BHUVAN_PORTAL_URL]


def test_zip_safety_checks_reject_bad_archives(tmp_path: Path) -> None:
    """Corrupt ZIP, path traversal, and zip-bomb ratios are rejected."""
    corrupt = tmp_path / "corrupt.zip"
    corrupt.write_bytes(b"not a zip archive")
    with pytest.raises(ValueError, match="Not a valid ZIP"):
        inspect_zip_safely(corrupt)

    traversal = tmp_path / "traversal.zip"
    with zipfile.ZipFile(traversal, "w") as zf:
        zf.writestr("../escape.tif", b"bad")
    with pytest.raises(ValueError, match="unsafe path"):
        inspect_zip_safely(traversal)

    bomb = tmp_path / "bomb.zip"
    with zipfile.ZipFile(bomb, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("zeros.tif", b"\x00" * (2 * 1024 * 1024))
    with pytest.raises(ValueError, match="compression ratio"):
        inspect_zip_safely(bomb, max_compression_ratio=10.0)


def test_extract_zip_safely_refuses_overwrite(tmp_path: Path) -> None:
    """Safe ZIP extraction extracts clean files and refuses overwriting."""
    archive = tmp_path / "good.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("sub/tile.txt", b"hello")

    dest = tmp_path / "extracted"
    files = extract_zip_safely(archive, dest)
    assert len(files) == 1
    assert files[0].read_bytes() == b"hello"

    with pytest.raises(FileExistsError):
        extract_zip_safely(archive, dest)


def test_cli_data_bhuvan_help(capsys) -> None:
    """``data bhuvan --help`` exits 0 and lists all subcommands."""
    with pytest.raises(SystemExit) as exc_info:
        main(["data", "bhuvan", "--help"])
    assert exc_info.value.code == 0
    out = capsys.readouterr().out
    for cmd in ("prepare-aoi", "open-portal", "import", "assess", "status"):
        assert cmd in out


# ---------------------------------------------------------------------------
# Real GeoTIFF & isolated registry integration tests
# ---------------------------------------------------------------------------

@requires_gis
def test_import_bhuvan_zip_and_duplicate_detection(tmp_path: Path) -> None:
    """Imports valid ZIP, preserves source, registers, assesses, deduplicates."""
    incoming = tmp_path / "incoming"
    archives = tmp_path / "archives"
    extracted = tmp_path / "extracted"
    meta_dir = tmp_path / "metadata" / "bhuvan"
    reg = DatasetRegistry(metadata_dir=tmp_path / "metadata")
    incoming.mkdir()

    # Create a real synthetic GeoTIFF and pack it into a ZIP.
    tif_src = tmp_path / "tile_mettur.tif"
    _write_geotiff(tif_src, crs="EPSG:4326", nodata=-9999.0)
    zip_path = incoming / "cartodem_tile.zip"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.write(tif_src, arcname="tile_mettur.tif")
    zip_before = _sha256(zip_path)

    # First import succeeds.
    summary = import_bhuvan_incoming(
        incoming_dir=incoming,
        archive_dir=archives,
        extract_dir=extracted,
        metadata_dir=meta_dir,
        registry=reg,
        download_date="2026-12-24",
        run_assessment=True,
    )
    assert summary.imported_count == 1
    assert summary.duplicate_count == 0
    assert summary.rejected_count == 0
    assert summary.quota_used_today == 1
    assert summary.quota_remaining_today == 9
    assert _sha256(zip_path) == zip_before

    # Check registered dataset never assumes vertical datum.
    datasets = reg.list_datasets()
    assert len(datasets) == 1
    assert datasets[0].vertical_datum is None
    assert datasets[0].verification_status == "unverified"
    assert datasets[0].horizontal_crs == "EPSG:4326"
    assert len(summary.items[0].assessment_reports) == 1

    # Re-importing detects duplicate cleanly.
    dup_summary = import_bhuvan_incoming(
        incoming_dir=incoming,
        archive_dir=archives,
        extract_dir=extracted,
        metadata_dir=meta_dir,
        registry=reg,
        download_date="2026-12-24",
    )
    assert dup_summary.imported_count == 0
    assert dup_summary.duplicate_count == 1


@requires_gis
def test_import_rejects_invalid_geotiff_and_flags_missing_crs(tmp_path: Path) -> None:
    """Invalid GeoTIFF is rejected; missing-CRS GeoTIFF never assumes EPSG:32643."""
    incoming = tmp_path / "incoming"
    archives = tmp_path / "archives"
    extracted = tmp_path / "extracted"
    meta_dir = tmp_path / "metadata" / "bhuvan"
    reg = DatasetRegistry(metadata_dir=tmp_path / "metadata")
    incoming.mkdir()

    bad_tif = incoming / "corrupt.tif"
    bad_tif.write_bytes(b"not a real geotiff")
    no_crs_tif = incoming / "no_crs.tif"
    _write_geotiff(no_crs_tif, crs=None)
    unsupported = incoming / "notes.txt"
    unsupported.write_text("ignore me", encoding="utf-8")

    summary = import_bhuvan_incoming(
        incoming_dir=incoming,
        archive_dir=archives,
        extract_dir=extracted,
        metadata_dir=meta_dir,
        registry=reg,
        download_date="2026-12-24",
    )
    assert summary.rejected_count == 2  # corrupt.tif + notes.txt
    assert summary.imported_count == 1  # no_crs.tif imported with crs=None

    datasets = reg.list_datasets()
    assert len(datasets) == 1
    assert datasets[0].horizontal_crs is None
    assert datasets[0].vertical_datum is None

    reports = assess_imported_bhuvan_dems(
        extract_dir=extracted,
        archive_dir=archives,
        report_dir=meta_dir,
    )
    no_crs_reports = [r for r, _ in reports if r.crs is None and r.is_valid_geotiff]
    assert len(no_crs_reports) == 1
    assert no_crs_reports[0].crs_status == "missing"
    assert no_crs_reports[0].vertical_datum_status == "unverified"


@requires_gis
def test_cli_bhuvan_end_to_end_isolated(tmp_path: Path, capsys) -> None:
    """CLI ``prepare-aoi``, ``import``, ``assess``, ``status`` work in tmp_path."""
    incoming = tmp_path / "incoming"
    archives = tmp_path / "archives"
    extracted = tmp_path / "extracted"
    meta_base = tmp_path / "metadata"
    bhuvan_meta = meta_base / "bhuvan"
    incoming.mkdir()
    _write_geotiff(incoming / "cli_tile.tif", crs="EPSG:4326")

    # prepare-aoi
    rc = main([
        "data", "bhuvan", "prepare-aoi",
        "--tile", "C43F11",
        "--output", str(bhuvan_meta / "aoi_manifest.json"),
    ])
    assert rc == 0
    assert (bhuvan_meta / "aoi_manifest.json").exists()

    # import
    rc = main([
        "data", "bhuvan", "import",
        "--incoming-dir", str(incoming),
        "--archive-dir", str(archives),
        "--extract-dir", str(extracted),
        "--metadata-dir", str(meta_base),
        "--assess",
    ])
    assert rc == 0
    assert "Imported:   1" in capsys.readouterr().out

    # assess
    rc = main([
        "data", "bhuvan", "assess",
        "--extract-dir", str(extracted),
        "--archive-dir", str(archives),
        "--report-dir", str(bhuvan_meta),
    ])
    assert rc == 0

    # status
    rc = main([
        "data", "bhuvan", "status",
        "--incoming-dir", str(incoming),
        "--archive-dir", str(archives),
        "--extract-dir", str(extracted),
        "--metadata-dir", str(bhuvan_meta),
    ])
    assert rc == 0
    out = capsys.readouterr().out
    assert "AOI manifest:" in out
    assert "exists=True" in out

    status = get_bhuvan_status(
        incoming_dir=incoming,
        archive_dir=archives,
        extract_dir=extracted,
        metadata_dir=bhuvan_meta,
    )
    assert status["archive_count"] == 1
    assert status["quality_report_count"] >= 1
