"""Unit and temporary GeoTIFF integration tests for terrain quality assessment.

Covers DEM validation, windowed elevation statistics (min, max, mean, std,
valid fraction), CRS/NoData/vertical-datum checks, unusual elevation flags,
coarse resolution bathymetry warnings, corrupt files, large multi-block
reading, source-file immutability, and the ``data assess`` CLI command.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

from damsafe.cli import main
from damsafe.data.dem_inspection import compute_elevation_statistics
from damsafe.data.terrain_quality import (
    TERRAIN_TYPE_LAND_DEM,
    VERTICAL_DATUM_DECLARED_UNVERIFIED,
    VERTICAL_DATUM_UNVERIFIED,
    TerrainQualityReport,
    assess_terrain_dem,
)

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
    data,
    *,
    crs: str | None = "EPSG:32643",
    bounds: tuple[float, float, float, float] = (0.0, 0.0, 100.0, 100.0),
    nodata: float | None = -9999.0,
) -> None:
    import rasterio
    from rasterio.crs import CRS
    from rasterio.transform import from_bounds

    height, width = data.shape
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=height,
        width=width,
        count=1,
        dtype=data.dtype,
        crs=CRS.from_user_input(crs) if crs is not None else None,
        transform=from_bounds(*bounds, width, height),
        nodata=nodata,
    ) as dst:
        dst.write(data, 1)


# ---------------------------------------------------------------------------
# Pure-Python tests (run even without optional GIS dependencies)
# ---------------------------------------------------------------------------

def test_terrain_quality_report_serialization() -> None:
    """TerrainQualityReport serializes cleanly to dict and JSON."""
    report = TerrainQualityReport(
        file_path="sample.tif",
        file_size_bytes=123,
        sha256_checksum="a" * 64,
        assessment_timestamp="2026-12-24T00:00:00+00:00",
        is_valid_geotiff=True,
    )
    as_dict = report.to_dict()
    assert as_dict["vertical_datum"] is None
    assert as_dict["vertical_datum_status"] == VERTICAL_DATUM_UNVERIFIED
    assert as_dict["terrain_type"] == TERRAIN_TYPE_LAND_DEM
    assert "bathymetry" in as_dict["bathymetry_limitation_note"].lower()

    parsed = json.loads(report.to_json())
    assert parsed["sha256_checksum"] == "a" * 64


def test_assess_terrain_dem_missing_file(tmp_path: Path) -> None:
    """Missing DEM file raises FileNotFoundError."""
    with pytest.raises(FileNotFoundError):
        assess_terrain_dem(tmp_path / "missing.tif")


def test_assess_terrain_dem_argument_validation(tmp_path: Path) -> None:
    """Invalid block_size, provenance, terrain_type, and bounds are rejected."""
    dummy = tmp_path / "dummy.tif"
    dummy.write_bytes(b"placeholder")

    with pytest.raises(ValueError, match="block_size must be positive"):
        assess_terrain_dem(dummy, block_size=0)
    with pytest.raises(ValueError, match="Invalid provenance"):
        assess_terrain_dem(dummy, provenance="fabricated")
    with pytest.raises(ValueError, match="Invalid terrain_type"):
        assess_terrain_dem(dummy, terrain_type="invalid")
    with pytest.raises(ValueError, match="min_plausible_elevation"):
        assess_terrain_dem(dummy, min_plausible_elevation=100.0, max_plausible_elevation=50.0)


def test_compute_elevation_statistics_rejects_bad_block_size(tmp_path: Path) -> None:
    """Non-positive block_size raises ValueError before reading raster."""
    with pytest.raises(ValueError, match="block_size must be positive"):
        compute_elevation_statistics(tmp_path / "any.tif", block_size=0)


def test_cli_data_assess_help(capsys) -> None:
    """``data assess --help`` exits 0 and documents key options."""
    with pytest.raises(SystemExit) as exc_info:
        main(["data", "assess", "--help"])
    assert exc_info.value.code == 0
    out = capsys.readouterr().out
    assert "--provenance" in out
    assert "--vertical-datum" in out
    assert "--block-size" in out
    assert "--output-json" in out


def test_cli_data_assess_refuses_overwrite_source(tmp_path: Path, capsys) -> None:
    """CLI refuses to write JSON report over the source DEM file."""
    dummy = tmp_path / "source.tif"
    dummy.write_bytes(b"placeholder")
    rc = main(["data", "assess", str(dummy), "--output-json", str(dummy)])
    assert rc == 1
    assert "must not overwrite" in capsys.readouterr().out


# ---------------------------------------------------------------------------
# Real GeoTIFF integration tests (require rasterio, pyproj, numpy)
# ---------------------------------------------------------------------------

@requires_gis
def test_assess_valid_geotiff_stats_and_immutability(tmp_path: Path) -> None:
    """Valid DEM report matches exact NumPy stats and leaves source untouched."""
    import numpy as np

    data = np.array(
        [
            [200.0, 210.0, -9999.0],
            [220.0, 230.0, 240.0],
            [250.0, -9999.0, 260.0],
        ],
        dtype=np.float32,
    )
    tif = tmp_path / "valid_dem.tif"
    _write_geotiff(tif, data, crs="EPSG:32643", bounds=(0.0, 0.0, 30.0, 30.0), nodata=-9999.0)
    before = _sha256(tif)

    report = assess_terrain_dem(tif, provenance="estimated", block_size=2)
    valid = data[data != -9999.0].astype(np.float64)

    assert report.is_valid_geotiff is True
    assert report.sha256_checksum == before
    assert _sha256(tif) == before
    assert report.provenance == "estimated"
    assert report.crs_epsg == 32643
    assert report.crs_status == "present_unverified"
    assert report.vertical_datum is None
    assert report.vertical_datum_status == VERTICAL_DATUM_UNVERIFIED
    assert report.nodata_defined is True
    assert report.nodata_value == -9999.0
    assert report.valid_pixel_count == 7
    assert report.nodata_pixel_count == 2
    assert report.total_pixel_count == 9
    assert report.valid_fraction == pytest.approx(7 / 9)
    assert report.elevation_min == pytest.approx(float(valid.min()))
    assert report.elevation_max == pytest.approx(float(valid.max()))
    assert report.elevation_mean == pytest.approx(float(valid.mean()))
    assert report.elevation_std == pytest.approx(float(valid.std()))
    assert report.issues == []


@requires_gis
def test_assess_missing_crs_does_not_assume_default(tmp_path: Path) -> None:
    """Missing CRS is flagged as an issue and never defaulted to EPSG:32643."""
    import numpy as np

    tif = tmp_path / "no_crs.tif"
    _write_geotiff(tif, np.full((4, 4), 100.0, dtype=np.float32), crs=None)

    report = assess_terrain_dem(tif)
    assert report.is_valid_geotiff is True
    assert report.crs is None
    assert report.crs_status == "missing"
    assert report.crs_epsg is None
    assert any("missing" in msg.lower() for msg in report.issues)


@requires_gis
def test_assess_missing_nodata_and_nan_handling(tmp_path: Path) -> None:
    """Missing NoData emits a warning while NaN values are still excluded."""
    import numpy as np

    data = np.array([[10.0, 20.0], [np.nan, 30.0]], dtype=np.float32)
    tif = tmp_path / "no_nodata.tif"
    _write_geotiff(tif, data, nodata=None)

    report = assess_terrain_dem(tif)
    assert report.nodata_defined is False
    assert report.nodata_value is None
    assert report.valid_pixel_count == 3
    assert report.nodata_pixel_count == 1
    assert report.elevation_mean == pytest.approx(20.0)
    assert any("nodata" in w.lower() for w in report.warnings)


@requires_gis
def test_assess_unusual_elevation_and_coarse_resolution_warnings(tmp_path: Path) -> None:
    """Extreme elevations and >=30 m resolution trigger clear warnings."""
    import numpy as np

    data = np.array([[-800.0, 200.0], [300.0, 9500.0]], dtype=np.float32)
    tif = tmp_path / "coarse_extreme.tif"
    # 2x2 over 60x60 m => 30 m pixels in EPSG:32643
    _write_geotiff(tif, data, crs="EPSG:32643", bounds=(0.0, 0.0, 60.0, 60.0))

    report = assess_terrain_dem(tif, vertical_datum="EGM96")
    assert report.vertical_datum == "EGM96"
    assert report.vertical_datum_status == VERTICAL_DATUM_DECLARED_UNVERIFIED
    assert any("unusually low" in w.lower() for w in report.warnings)
    assert any("unusually high" in w.lower() for w in report.warnings)
    assert any("bathymetry" in w.lower() for w in report.warnings)


@requires_gis
def test_assess_all_nodata_raster(tmp_path: Path) -> None:
    """All-NoData raster records zero valid pixels and None statistics."""
    import numpy as np

    tif = tmp_path / "all_nodata.tif"
    _write_geotiff(tif, np.full((4, 4), -9999.0, dtype=np.float32), nodata=-9999.0)

    report = assess_terrain_dem(tif)
    assert report.valid_pixel_count == 0
    assert report.elevation_min is None
    assert report.elevation_max is None
    assert report.elevation_mean is None
    assert report.elevation_std is None
    assert any("zero valid" in msg.lower() for msg in report.issues)


@requires_gis
def test_assess_invalid_corrupt_file(tmp_path: Path) -> None:
    """Non-GeoTIFF corrupt file returns is_valid_geotiff=False cleanly."""
    bad = tmp_path / "corrupt.tif"
    bad.write_bytes(b"definitely not a valid geotiff file")

    report = assess_terrain_dem(bad)
    assert report.is_valid_geotiff is False
    assert report.elevation_min is None
    assert any("invalid" in msg.lower() for msg in report.issues)


@requires_gis
def test_windowed_stats_multiblock_large_raster(tmp_path: Path) -> None:
    """Multi-block windowed stats match full-array NumPy reference exactly."""
    import numpy as np

    rng = np.random.default_rng(42)
    data = rng.uniform(150.0, 450.0, size=(256, 256)).astype(np.float32)
    data[::17, ::13] = -9999.0
    tif = tmp_path / "multiblock.tif"
    _write_geotiff(tif, data, crs="EPSG:32643", bounds=(0.0, 0.0, 2560.0, 2560.0))

    stats = compute_elevation_statistics(tif, block_size=64)
    valid = data[data != -9999.0].astype(np.float64)

    assert stats["count"] == int(valid.size)
    assert stats["nodata_count"] == int(data.size - valid.size)
    assert stats["total_pixels"] == int(data.size)
    assert stats["min"] == pytest.approx(float(valid.min()))
    assert stats["max"] == pytest.approx(float(valid.max()))
    assert stats["mean"] == pytest.approx(float(valid.mean()), rel=1e-6)
    assert stats["std"] == pytest.approx(float(valid.std()), rel=1e-6)


@requires_gis
def test_cli_data_assess_real_geotiff(tmp_path: Path, capsys) -> None:
    """CLI ``data assess`` writes structured JSON and leaves source untouched."""
    import numpy as np

    data = np.linspace(180.0, 320.0, 16, dtype=np.float32).reshape(4, 4)
    tif = tmp_path / "cli_dem.tif"
    report_json = tmp_path / "terrain_report.json"
    _write_geotiff(tif, data, crs="EPSG:32643", bounds=(0.0, 0.0, 40.0, 40.0))
    before = _sha256(tif)

    rc = main([
        "data", "assess", str(tif),
        "--provenance", "interpolated",
        "--block-size", "2",
        "--output-json", str(report_json),
    ])
    assert rc == 0
    assert _sha256(tif) == before
    assert report_json.exists()

    parsed = json.loads(report_json.read_text(encoding="utf-8"))
    assert parsed["is_valid_geotiff"] is True
    assert parsed["provenance"] == "interpolated"
    assert parsed["vertical_datum_status"] == VERTICAL_DATUM_UNVERIFIED
    assert parsed["valid_pixel_count"] == 16
    assert "SHA-256:" in capsys.readouterr().out
