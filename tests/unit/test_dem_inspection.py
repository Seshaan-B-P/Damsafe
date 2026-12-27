"""Tests for DEM / GeoTIFF inspection.

Tests cover missing Rasterio dependency handling, missing-file errors,
and module importability without optional GIS dependencies.
Actual GeoTIFF inspection requires Rasterio and is tested only when
available.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from damsafe.data import dem_inspection
from damsafe.data.dem_inspection import (
    GeoTIFFMetadata,
    RasterioUnavailableError,
    compute_elevation_statistics,
    inspect_dem,
    inspect_geotiff,
)


def _raise_rasterio_unavailable():
    """Simulate Rasterio not being installed."""
    raise RasterioUnavailableError()


def test_module_imports_without_rasterio() -> None:
    """The dem_inspection module imports without Rasterio installed."""
    import damsafe.data.dem_inspection as mod
    assert mod is not None


def test_geotiff_metadata_defaults() -> None:
    """GeoTIFFMetadata defaults all fields to None."""
    meta = GeoTIFFMetadata()
    assert meta.width is None
    assert meta.height is None
    assert meta.band_count is None
    assert meta.crs is None
    assert meta.transform is None
    assert meta.pixel_resolution_x is None
    assert meta.pixel_resolution_y is None
    assert meta.bounds_minx is None
    assert meta.nodata_value is None
    assert meta.data_type is None
    assert meta.elevation_min is None
    assert meta.elevation_max is None
    assert meta.elevation_mean is None
    assert meta.elevation_count is None


def test_geotiff_metadata_to_dict() -> None:
    """GeoTIFFMetadata.to_dict returns a JSON-compatible dict."""
    meta = GeoTIFFMetadata(
        width=100,
        height=200,
        crs="EPSG:32643",
        nodata_value=-9999.0,
    )
    d = meta.to_dict()
    assert d["width"] == 100
    assert d["height"] == 200
    assert d["crs"] == "EPSG:32643"
    assert d["nodata_value"] == -9999.0
    assert "elevation_statistics" in d


def test_inspect_geotiff_missing_file(tmp_path: Path) -> None:
    """inspect_geotiff raises FileNotFoundError for missing files."""
    missing = tmp_path / "nonexistent.tif"
    with pytest.raises(FileNotFoundError):
        inspect_geotiff(missing)


def test_inspect_geotiff_requires_rasterio(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """inspect_geotiff raises RasterioUnavailableError when Rasterio missing."""
    # Create a dummy file so we get past the existence check
    dummy = tmp_path / "dummy.tif"
    dummy.write_bytes(b"not a real geotiff")
    monkeypatch.setattr(
        dem_inspection, "_require_rasterio", _raise_rasterio_unavailable
    )
    with pytest.raises(RasterioUnavailableError):
        inspect_geotiff(dummy)


def test_compute_elevation_statistics_requires_rasterio(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """compute_elevation_statistics raises RasterioUnavailableError."""
    dummy = tmp_path / "dummy.tif"
    dummy.write_bytes(b"not a real geotiff")
    monkeypatch.setattr(
        dem_inspection, "_require_rasterio", _raise_rasterio_unavailable
    )
    with pytest.raises(RasterioUnavailableError):
        compute_elevation_statistics(dummy)


def test_inspect_dem_requires_rasterio_for_stats(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """inspect_dem with compute_stats=True raises RasterioUnavailableError."""
    dummy = tmp_path / "dummy.tif"
    dummy.write_bytes(b"not a real geotiff")
    monkeypatch.setattr(
        dem_inspection, "_require_rasterio", _raise_rasterio_unavailable
    )
    with pytest.raises(RasterioUnavailableError):
        inspect_dem(dummy, compute_stats=True)


def test_inspect_dem_without_stats_requires_rasterio(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """inspect_dem without stats still requires Rasterio for GeoTIFF reading."""
    dummy = tmp_path / "dummy.tif"
    dummy.write_bytes(b"not a real geotiff")
    monkeypatch.setattr(
        dem_inspection, "_require_rasterio", _raise_rasterio_unavailable
    )
    with pytest.raises(RasterioUnavailableError):
        inspect_dem(dummy, compute_stats=False)


def test_inspect_dem_missing_file(tmp_path: Path) -> None:
    """inspect_dem raises FileNotFoundError for missing files."""
    missing = tmp_path / "nonexistent.tif"
    with pytest.raises(FileNotFoundError):
        inspect_dem(missing)


def test_rasterio_unavailable_error_message() -> None:
    """RasterioUnavailableError has a clear error message."""
    err = RasterioUnavailableError()
    assert "Rasterio" in str(err)
    assert "not installed" in str(err)
    assert "fabricated" in str(err)
