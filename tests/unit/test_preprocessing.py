"""Tests for the GIS preprocessing module.

Tests cover CRS handling, raster reprojection, DEM clipping, and DEM
resampling.  Since Rasterio and PyProj are optional dependencies, tests
that require them are skipped when the packages are not installed.

All test fixtures are synthetic — none represent real Mettur Dam data.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from damsafe.preprocessing.crs import (
    CRSUnavailableError,
    compare_crs,
    default_crs,
    detect_missing_crs,
    get_coordinate_units,
    identify_crs,
    is_geographic_crs,
    make_reprojection_record,
    validate_crs,
)
from damsafe.preprocessing.dem_clipping import (
    ClippingUnavailableError,
    clip_raster,
    validate_geometry,
)
from damsafe.preprocessing.dem_resampling import (
    VALID_RESAMPLING_METHODS,
    ResamplingUnavailableError,
    get_resampling_method_info,
    resample_raster,
)
from damsafe.preprocessing.raster_processing import (
    RasterProcessingUnavailableError,
    reproject_raster,
)


def _has_module(name: str) -> bool:
    """Return True if *name* can be located by Python's import machinery."""
    return importlib.util.find_spec(name) is not None


_HAS_RASTERIO = _has_module("rasterio")
_HAS_PYPROJ = _has_module("pyproj")
_HAS_NUMPY = _has_module("numpy")

requires_pyproj = pytest.mark.skipif(not _HAS_PYPROJ, reason="pyproj not installed")
requires_rasterio = pytest.mark.skipif(not _HAS_RASTERIO, reason="rasterio not installed")
requires_gis = pytest.mark.skipif(
    not (_HAS_RASTERIO and _HAS_PYPROJ and _HAS_NUMPY),
    reason="rasterio, pyproj, and numpy are required for GeoTIFF tests",
)


# ---------------------------------------------------------------------------
# CRS tests — requires pyproj
# ---------------------------------------------------------------------------

@requires_pyproj
def test_crs_module_imports() -> None:
    """The CRS module imports cleanly with pyproj."""
    from damsafe.preprocessing import crs
    assert crs is not None


@requires_pyproj
def test_identify_crs() -> None:
    """identify_crs returns CRSInfo for a valid CRS."""
    info = identify_crs("EPSG:4326")
    assert info.epsg_code == 4326
    assert info.is_geographic is True
    assert info.coordinate_units == "degree"
    assert info.is_valid is True


@requires_pyproj
def test_validate_crs() -> None:
    """validate_crs returns True for valid CRS, False for invalid."""
    assert validate_crs("EPSG:4326") is True
    assert validate_crs("EPSG:32643") is True
    assert validate_crs("INVALID_CRS") is False


@requires_pyproj
def test_is_geographic_crs() -> None:
    """is_geographic_crs correctly classifies CRS types."""
    assert is_geographic_crs("EPSG:4326") is True
    assert is_geographic_crs("EPSG:32643") is False


@requires_pyproj
def test_get_coordinate_units() -> None:
    """get_coordinate_units returns unit name."""
    assert get_coordinate_units("EPSG:4326") == "degree"
    assert get_coordinate_units("EPSG:32643") == "metre"


def test_detect_missing_crs_true() -> None:
    """detect_missing_crs returns True when both CRS fields are None."""
    assert detect_missing_crs(None, None) is True


def test_detect_missing_crs_false_wkt() -> None:
    """detect_missing_crs returns False when WKT is present."""
    assert detect_missing_crs("GEOGCS[...]", None) is False


def test_detect_missing_crs_false_epsg() -> None:
    """detect_missing_crs returns False when EPSG is present."""
    assert detect_missing_crs(None, 4326) is False


def test_default_crs() -> None:
    """default_crs returns EPSG:32643."""
    assert default_crs() == 32643


def test_make_reprojection_record() -> None:
    """make_reprojection_record creates a ReprojectionRecord."""
    record = make_reprojection_record(
        source_crs="EPSG:4326",
        target_crs="EPSG:32643",
        transformation_method="pyproj",
        input_file="data/raw/dem/input.tif",
        output_file="data/processed/dem_output.tif",
    )
    assert record.source_crs == "EPSG:4326"
    assert record.target_crs == "EPSG:32643"
    assert record.transformation_method == "pyproj"
    assert record.input_file == "data/raw/dem/input.tif"
    assert record.output_file == "data/processed/dem_output.tif"


@requires_pyproj
def test_compare_crs_equivalent() -> None:
    """compare_crs returns equivalent=True for same CRS."""
    result = compare_crs("EPSG:4326", "EPSG:4326")
    assert result.are_equivalent is True
    assert result.same_datum is True


@requires_pyproj
def test_compare_crs_different() -> None:
    """compare_crs returns equivalent=False for different CRS."""
    result = compare_crs("EPSG:4326", "EPSG:32643")
    assert result.are_equivalent is False


# ---------------------------------------------------------------------------
# Geometry validation tests
# ---------------------------------------------------------------------------

def test_validate_geometry_valid() -> None:
    """validate_geometry accepts valid bounds."""
    spec = validate_geometry((0.0, 0.0, 10.0, 10.0), crs="EPSG:4326")
    assert spec.is_valid is True
    assert spec.bounds == (0.0, 0.0, 10.0, 10.0)
    assert spec.crs == "EPSG:4326"


def test_validate_geometry_invalid_minx() -> None:
    """validate_geometry rejects minx >= maxx."""
    spec = validate_geometry((10.0, 0.0, 5.0, 10.0))
    assert spec.is_valid is False
    assert "minx" in spec.notes


def test_validate_geometry_invalid_miny() -> None:
    """validate_geometry rejects miny >= maxy."""
    spec = validate_geometry((0.0, 10.0, 10.0, 5.0))
    assert spec.is_valid is False
    assert "miny" in spec.notes


def test_validate_geometry_no_crs() -> None:
    """validate_geometry accepts bounds without CRS."""
    spec = validate_geometry((0.0, 0.0, 10.0, 10.0), crs=None)
    assert spec.is_valid is True
    assert spec.crs is None
    assert "No CRS specified" in spec.notes


# ---------------------------------------------------------------------------
# Resampling method info tests
# ---------------------------------------------------------------------------

def test_get_resampling_method_info_all_methods() -> None:
    """get_resampling_method_info returns descriptions for all methods."""
    for method in ("nearest", "bilinear", "cubic", "average"):
        info = get_resampling_method_info(method)
        assert isinstance(info, str)
        assert len(info) > 0


def test_get_resampling_method_info_invalid() -> None:
    """get_resampling_method_info raises ValueError for invalid method."""
    with pytest.raises(ValueError, match="Unknown resampling method"):
        get_resampling_method_info("invalid_method")


def test_valid_resampling_methods() -> None:
    """VALID_RESAMPLING_METHODS contains all four methods."""
    assert VALID_RESAMPLING_METHODS == {
        "nearest",
        "bilinear",
        "cubic",
        "average",
    }


# ---------------------------------------------------------------------------
# Raster processing tests — require rasterio
# ---------------------------------------------------------------------------

def _sha256(path: Path) -> str:
    """Return SHA-256 hex digest of a file."""
    import hashlib

    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_synthetic_raster(
    path: Path,
    data,
    *,
    crs: str | None = "EPSG:4326",
    bounds: tuple[float, float, float, float] = (0.0, 0.0, 5.0, 5.0),
    nodata: float | int | None = -9999.0,
) -> None:
    """Write a small synthetic GeoTIFF fixture for a test."""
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


@requires_gis
def test_reproject_raster(tmp_path: Path) -> None:
    """reproject_raster performs a real horizontal reprojection."""
    import numpy as np
    import rasterio
    from rasterio.crs import CRS

    elev_data = np.arange(100.0, 125.0, dtype=np.float32).reshape(5, 5)
    elev_data[0, 0] = -9999.0

    source = tmp_path / "dummy.tif"
    _write_synthetic_raster(
        source, elev_data, bounds=(77.0, 11.0, 78.0, 12.0)
    )
    source_checksum_before = _sha256(source)

    result = reproject_raster(
        source_path=source,
        target_crs="EPSG:32643",
        output_path=tmp_path / "reprojected.tif",
        resampling="bilinear",
    )

    assert result.source_crs.startswith("EPSG:4326") or "WGS 84" in result.source_crs
    assert result.target_crs.startswith("EPSG:32643") or "UTM" in result.target_crs
    assert result.transformation_method == "rasterio.warp.reproject"
    assert result.output_width > 0
    assert result.output_height > 0
    assert result.nodata_value == -9999.0
    assert result.operation == "reproject"
    assert result.resampling == "bilinear"
    assert result.source_checksum == source_checksum_before
    assert result.output_checksum == _sha256(result.output_path)
    assert _sha256(source) == source_checksum_before
    assert set(result.software_versions) >= {
        "damsafe", "python", "numpy", "rasterio", "gdal", "pyproj", "proj"
    }
    assert result.vertical_datum_transformation.startswith("none")
    assert result.output_transform is not None
    assert result.processing_timestamp

    # Reprojection record carries the same provenance.
    record = result.record
    assert record.source_crs == result.source_crs
    assert record.target_crs == result.target_crs
    assert record.input_checksum == source_checksum_before
    assert record.output_checksum == result.output_checksum
    assert record.resampling == "bilinear"
    assert record.output_transform == result.output_transform
    assert record.nodata_value == -9999.0
    assert record.processing_timestamp == result.processing_timestamp
    assert record.vertical_datum_transformation.startswith("none")

    # Verify output exists, has the right CRS/transform/NoData, and
    # preserves NoData values.
    with rasterio.open(result.output_path) as ds:
        assert str(ds.crs) == str(CRS.from_epsg(32643))
        assert ds.nodata == -9999.0
        assert ds.width == result.output_width
        assert ds.height == result.output_height
        assert tuple(ds.transform)[:6] == result.output_transform
        assert ds.transform.a > 0 and ds.transform.e < 0
        output_data = ds.read(1)
        assert np.any(output_data == -9999.0)


@requires_gis
def test_reproject_raster_invalid_target_crs(tmp_path: Path) -> None:
    """reproject_raster raises ValueError for invalid target CRS."""
    dummy = tmp_path / "dummy.tif"
    dummy.write_bytes(b"not a real geotiff")
    with pytest.raises(ValueError, match="Invalid target CRS"):
        reproject_raster(
            source_path=dummy,
            target_crs="INVALID_CRS",
        )


def test_reproject_raster_invalid_resampling(tmp_path: Path) -> None:
    """reproject_raster rejects invalid resampling method."""
    dummy = tmp_path / "dummy.tif"
    dummy.write_bytes(b"not a real geotiff")
    with pytest.raises(ValueError, match="Unsupported resampling method"):
        reproject_raster(
            source_path=dummy,
            target_crs="EPSG:32643",
            resampling="invalid_method",
        )


@requires_gis
def test_resample_raster(tmp_path: Path) -> None:
    """resample_raster performs a real resampling."""
    import numpy as np
    import rasterio
    from rasterio.crs import CRS

    elev_data = np.full((5, 5), 100.0, dtype=np.float32)

    source = tmp_path / "dummy.tif"
    _write_synthetic_raster(source, elev_data)
    source_checksum_before = _sha256(source)

    result = resample_raster(
        source_path=source,
        resolution_x=1.0,
        resolution_y=1.0,
        output_path=tmp_path / "resampled.tif",
        method="bilinear",
    )

    assert result.output_width > 0
    assert result.output_height > 0
    assert result.method == "bilinear"
    assert result.nodata_value == -9999.0
    assert result.source_crs.startswith("EPSG:4326") or "WGS 84" in result.source_crs
    assert result.operation == "resample"
    assert result.requested_resolution_x == 1.0
    assert result.requested_resolution_y == 1.0
    assert result.output_resolution_x == 1.0
    assert result.output_resolution_y == 1.0
    assert result.source_checksum == source_checksum_before
    assert result.output_checksum == _sha256(result.output_path)
    assert _sha256(source) == source_checksum_before
    assert set(result.software_versions) >= {
        "damsafe", "python", "numpy", "rasterio", "gdal"
    }
    assert result.vertical_datum_transformation.startswith("none")
    assert result.output_transform is not None
    assert result.processing_timestamp

    with rasterio.open(result.output_path) as ds:
        assert str(ds.crs) == str(CRS.from_epsg(4326))
        assert ds.nodata == -9999.0
        assert tuple(ds.transform)[:6] == result.output_transform


@requires_gis
def test_resample_all_methods(tmp_path: Path) -> None:
    """All four resampling methods run and respect resolution/NoData."""
    import numpy as np
    import rasterio
    from rasterio.crs import CRS

    data = np.arange(1.0, 17.0, dtype=np.float32).reshape(4, 4)
    data[0, 0] = -9999.0
    source = tmp_path / "continuous.tif"
    _write_synthetic_raster(
        source, data, bounds=(0.0, 0.0, 4.0, 4.0), nodata=-9999.0
    )
    source_checksum_before = _sha256(source)

    for method in ("nearest", "bilinear", "cubic", "average"):
        out = tmp_path / f"out_{method}.tif"
        result = resample_raster(
            source_path=source,
            resolution_x=2.0,
            resolution_y=2.0,
            output_path=out,
            method=method,
        )
        assert result.method == method
        assert result.output_width == 2
        assert result.output_height == 2
        assert abs(result.output_resolution_x - 2.0) < 1e-9
        assert abs(result.output_resolution_y - 2.0) < 1e-9
        assert result.nodata_value == -9999.0
        assert result.output_checksum == _sha256(out)
        assert "rasterio" in result.software_versions
        with rasterio.open(out) as ds:
            assert str(ds.crs) == str(CRS.from_epsg(4326))
            assert ds.nodata == -9999.0
            arr = ds.read(1)
            assert np.all(np.isfinite(arr))
            # Coarsening aligns to the source extent.
            assert ds.bounds.left == 0.0
            assert ds.bounds.bottom == 0.0
            assert ds.bounds.right == 4.0
            assert ds.bounds.top == 4.0

    assert _sha256(source) == source_checksum_before


@requires_gis
def test_resample_nearest_preserves_categorical_classes(tmp_path: Path) -> None:
    """Nearest-neighbour resampling does not invent class values."""
    import numpy as np
    import rasterio

    classes = np.array(
        [
            [1, 1, 2, 2, 3],
            [1, 0, 2, 3, 3],
            [4, 4, 0, 3, 3],
            [4, 5, 5, 5, 6],
            [4, 4, 5, 6, 6],
        ],
        dtype=np.uint8,
    )
    source = tmp_path / "categorical.tif"
    _write_synthetic_raster(source, classes, nodata=0)

    result = resample_raster(
        source_path=source,
        resolution_x=0.5,
        resolution_y=0.5,
        output_path=tmp_path / "categorical_resampled.tif",
        method="nearest",
    )
    with rasterio.open(result.output_path) as ds:
        out = ds.read(1)
        assert ds.nodata == 0
        assert ds.width == 10 and ds.height == 10
        non_nodata = out[out != 0]
        assert set(np.unique(non_nodata).tolist()) <= {1, 2, 3, 4, 5, 6}
        # NoData cells in the source remain NoData.
        assert np.any(out == 0)


@requires_gis
def test_resample_average_coarsening(tmp_path: Path) -> None:
    """Average resampling coarsens by averaging source cells."""
    import numpy as np
    import rasterio

    data = np.arange(1.0, 17.0, dtype=np.float32).reshape(4, 4)
    source = tmp_path / "average_src.tif"
    _write_synthetic_raster(
        source, data, bounds=(0.0, 0.0, 4.0, 4.0), nodata=-9999.0
    )

    result = resample_raster(
        source_path=source,
        resolution_x=2.0,
        resolution_y=2.0,
        output_path=tmp_path / "average_out.tif",
        method="average",
    )
    with rasterio.open(result.output_path) as ds:
        out = ds.read(1)
    expected = np.array(
        [
            [(1 + 2 + 5 + 6) / 4, (3 + 4 + 7 + 8) / 4],
            [(9 + 10 + 13 + 14) / 4, (11 + 12 + 15 + 16) / 4],
        ],
        dtype=np.float32,
    )
    np.testing.assert_allclose(out, expected, rtol=1e-5, atol=1e-5)


@requires_gis
def test_reproject_and_resample_reject_missing_source_crs(
    tmp_path: Path,
) -> None:
    """Operations reject a raster with no CRS rather than assuming one."""
    import numpy as np

    data = np.ones((4, 4), dtype=np.float32) * 10.0
    source = tmp_path / "no_crs.tif"
    _write_synthetic_raster(source, data, crs=None, bounds=(0, 0, 4, 4))

    with pytest.raises(ValueError, match="no CRS"):
        reproject_raster(source, target_crs="EPSG:32643",
                         output_path=tmp_path / "rp.tif")
    with pytest.raises(ValueError, match="no CRS"):
        resample_raster(source, 2.0, 2.0,
                        output_path=tmp_path / "rs.tif")
    with pytest.raises(ValueError, match="no CRS"):
        clip_raster(source, (1.0, 1.0, 3.0, 3.0),
                    geometry_crs="EPSG:4326",
                    output_path=tmp_path / "cl.tif")


@requires_gis
def test_clip_raster_real(tmp_path: Path) -> None:
    """clip_raster clips to declared bounds and records provenance."""
    import numpy as np
    import rasterio
    from rasterio.crs import CRS

    data = np.arange(100.0, 125.0, dtype=np.float32).reshape(5, 5)
    data[2, 2] = -9999.0  # NoData inside the clipped area
    source = tmp_path / "elevation.tif"
    _write_synthetic_raster(source, data)
    source_checksum_before = _sha256(source)

    out = tmp_path / "clipped.tif"
    result = clip_raster(
        source_path=source,
        bounds=(1.0, 1.0, 4.0, 4.0),
        geometry_crs="EPSG:4326",
        output_path=out,
    )

    assert result.output_width == 3
    assert result.output_height == 3
    assert result.source_crs == "EPSG:4326"
    assert result.target_crs == "EPSG:4326"
    assert result.geometry_crs == "EPSG:4326"
    assert result.clip_bounds == (1.0, 1.0, 4.0, 4.0)
    assert result.clip_bounds_crs == "EPSG:4326"
    assert result.geometry_reprojected is False
    assert result.nodata_value == -9999.0
    assert result.source_checksum == source_checksum_before
    assert result.output_checksum == _sha256(out)
    assert _sha256(source) == source_checksum_before
    assert result.operation == "clip"
    assert result.vertical_datum_transformation.startswith("none")
    assert set(result.software_versions) >= {
        "damsafe", "python", "numpy", "rasterio", "gdal", "pyproj", "proj"
    }
    assert result.processing_timestamp

    with rasterio.open(out) as ds:
        assert str(ds.crs) == str(CRS.from_epsg(4326))
        assert ds.nodata == -9999.0
        assert ds.width == 3 and ds.height == 3
        assert tuple(ds.bounds) == (1.0, 1.0, 4.0, 4.0)
        assert tuple(ds.transform)[:6] == result.output_transform
        arr = ds.read(1)
        np.testing.assert_array_equal(arr, data[1:4, 1:4])
        assert np.any(arr == -9999.0)


@requires_gis
def test_clip_raster_reprojects_geometry_when_requested(tmp_path: Path) -> None:
    """Geometry bounds in another CRS are transformed horizontally."""
    import numpy as np
    import pyproj
    import rasterio

    data = np.arange(100.0, 200.0, dtype=np.float32).reshape(10, 10)
    source = tmp_path / "elevation_near_zone.tif"
    _write_synthetic_raster(
        source, data, bounds=(77.0, 11.0, 78.0, 12.0), nodata=-9999.0
    )
    source_checksum_before = _sha256(source)

    geom_bounds_4326 = (77.2, 11.2, 77.8, 11.8)
    transformer = pyproj.Transformer.from_crs(
        "EPSG:4326", "EPSG:32643", always_xy=True
    )
    geom_bounds_utm = transformer.transform_bounds(*geom_bounds_4326)

    # Without reproject_geometry=True, mismatched CRS must be rejected.
    with pytest.raises(ValueError, match="does not match"):
        clip_raster(
            source_path=source,
            bounds=geom_bounds_utm,
            geometry_crs="EPSG:32643",
            output_path=tmp_path / "should_not_exist.tif",
        )

    result = clip_raster(
        source_path=source,
        bounds=geom_bounds_utm,
        geometry_crs="EPSG:32643",
        reproject_geometry=True,
        output_path=tmp_path / "clipped_reproj_geom.tif",
    )
    assert result.geometry_reprojected is True
    assert result.geometry_crs == "EPSG:32643"
    assert result.clip_bounds_crs == "EPSG:4326"
    # transform_bounds densifies the projected box edges, so the returned
    # geographic bounds enclose the corner-only bounds within projection
    # curvature tolerance.
    assert result.clip_bounds == pytest.approx(geom_bounds_4326, abs=0.02)
    assert result.source_crs == "EPSG:4326"
    assert result.target_crs == "EPSG:4326"
    assert result.output_width > 0 and result.output_height > 0
    assert _sha256(source) == source_checksum_before
    with rasterio.open(result.output_path) as ds:
        assert str(ds.crs) == "EPSG:4326"
        # Clipping snaps to source pixel grid, so bounds are within one pixel.
        assert ds.bounds.left >= 77.0 and ds.bounds.right <= 78.0
        assert ds.bounds.bottom >= 11.0 and ds.bounds.top <= 12.0


@requires_gis
def test_clip_raster_target_crs_reprojects_output(tmp_path: Path) -> None:
    """A different target CRS horizontally reprojects the clipped output."""
    import numpy as np
    import rasterio

    data = np.arange(100.0, 125.0, dtype=np.float32).reshape(5, 5)
    source = tmp_path / "elevation_src.tif"
    _write_synthetic_raster(
        source, data, bounds=(77.0, 11.0, 78.0, 12.0), nodata=-9999.0
    )
    source_checksum_before = _sha256(source)

    result = clip_raster(
        source_path=source,
        bounds=(77.2, 11.2, 77.8, 11.8),
        geometry_crs="EPSG:4326",
        target_crs="EPSG:3857",
        output_path=tmp_path / "clipped_3857.tif",
    )
    assert result.source_crs == "EPSG:4326"
    assert result.target_crs == "EPSG:3857"
    assert result.resampling == "bilinear"
    assert _sha256(source) == source_checksum_before
    with rasterio.open(result.output_path) as ds:
        assert str(ds.crs) == "EPSG:3857"
        assert ds.nodata == -9999.0
        assert ds.width == result.output_width
        assert ds.height == result.output_height
        # Output bounds fall inside the projected extent for the synthetic area.
        assert 8_560_000 < ds.bounds.left < 8_700_000
        assert 1_200_000 < ds.bounds.bottom < 1_300_000


@requires_gis
def test_clip_raster_rejects_outside_or_overwriting(tmp_path: Path) -> None:
    """Disjoint bounds and overwriting the source are rejected."""
    import numpy as np

    data = np.ones((4, 4), dtype=np.float32) * 50.0
    source = tmp_path / "src.tif"
    _write_synthetic_raster(source, data, bounds=(0, 0, 4, 4))

    with pytest.raises(ValueError, match="does not overlap"):
        clip_raster(
            source_path=source,
            bounds=(10.0, 10.0, 12.0, 12.0),
            geometry_crs="EPSG:4326",
            output_path=tmp_path / "empty.tif",
        )
    with pytest.raises(ValueError, match="must not overwrite"):
        clip_raster(
            source_path=source,
            bounds=(1.0, 1.0, 3.0, 3.0),
            geometry_crs="EPSG:4326",
            output_path=source,
        )
    # Geometry CRS is mandatory — no CRS is assumed.
    with pytest.raises(ValueError, match="geometry_crs is required"):
        clip_raster(
            source_path=source,
            bounds=(1.0, 1.0, 3.0, 3.0),
            output_path=tmp_path / "no_crs_arg.tif",
        )


def test_missing_dependency_error_paths(monkeypatch) -> None:
    """Unavailable optional dependencies still raise clear errors."""
    from damsafe.preprocessing import crs as crs_module
    from damsafe.preprocessing import dem_clipping as clip_module
    from damsafe.preprocessing import dem_resampling as resample_module
    from damsafe.preprocessing import raster_processing as reproject_module

    def _raise_pyproj():
        raise CRSUnavailableError("pyproj is not installed. test")

    monkeypatch.setattr(crs_module, "_require_pyproj", _raise_pyproj)
    with pytest.raises(CRSUnavailableError, match="pyproj is not installed"):
        identify_crs("EPSG:4326")
    with pytest.raises(CRSUnavailableError, match="pyproj is not installed"):
        validate_crs("EPSG:4326")
    with pytest.raises(CRSUnavailableError, match="pyproj is not installed"):
        is_geographic_crs("EPSG:4326")
    with pytest.raises(CRSUnavailableError, match="pyproj is not installed"):
        get_coordinate_units("EPSG:4326")

    def _raise_rp():
        raise RasterProcessingUnavailableError("rasterio is not installed. test")

    monkeypatch.setattr(reproject_module, "_require_rasterio", _raise_rp)
    with pytest.raises(RasterProcessingUnavailableError, match="rasterio is not installed"):
        reproject_raster(Path("nonexistent.tif"), target_crs="EPSG:32643")

    def _raise_rs():
        raise ResamplingUnavailableError("rasterio is not installed. test")

    monkeypatch.setattr(resample_module, "_require_rasterio", _raise_rs)
    with pytest.raises(ResamplingUnavailableError, match="rasterio is not installed"):
        resample_raster(Path("nonexistent.tif"), 1.0, 1.0)

    def _raise_clip():
        raise ClippingUnavailableError("rasterio is not installed. test")

    monkeypatch.setattr(clip_module, "_require_rasterio", _raise_clip)
    with pytest.raises(ClippingUnavailableError, match="rasterio is not installed"):
        clip_raster(
            Path("nonexistent.tif"),
            (1.0, 1.0, 3.0, 3.0),
            geometry_crs="EPSG:4326",
        )


def test_resample_raster_invalid_resolution(tmp_path: Path) -> None:
    """resample_raster rejects non-positive resolution."""
    dummy = tmp_path / "dummy.tif"
    dummy.write_bytes(b"not a real geotiff")
    with pytest.raises(ValueError, match="Resolution must be positive"):
        resample_raster(
            source_path=dummy,
            resolution_x=0.0,
            resolution_y=10.0,
        )


def test_resample_raster_invalid_method(tmp_path: Path) -> None:
    """resample_raster rejects invalid method."""
    dummy = tmp_path / "dummy.tif"
    dummy.write_bytes(b"not a real geotiff")
    with pytest.raises(ValueError, match="Unsupported resampling method"):
        resample_raster(
            source_path=dummy,
            resolution_x=10.0,
            resolution_y=10.0,
            method="invalid_method",
        )


def test_clip_raster_invalid_bounds(tmp_path: Path) -> None:
    """clip_raster rejects invalid geometry bounds."""
    dummy = tmp_path / "dummy.tif"
    dummy.write_bytes(b"not a real geotiff")
    with pytest.raises(ValueError, match="Invalid clipping geometry"):
        clip_raster(
            source_path=dummy,
            bounds=(10.0, 0.0, 5.0, 10.0),
        )


# ---------------------------------------------------------------------------
# CLI integration tests for preprocess commands
# ---------------------------------------------------------------------------

def test_preprocess_help(capsys) -> None:
    """``preprocess --help`` exits with code 0."""
    from damsafe.cli import main

    with pytest.raises(SystemExit) as exc_info:
        main(["preprocess", "--help"])
    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert "preprocess" in captured.out
    assert "inspect-crs" in captured.out
    assert "reproject" in captured.out
    assert "clip" in captured.out
    assert "resample" in captured.out


def test_preprocess_inspect_crs_help(capsys) -> None:
    """``preprocess inspect-crs --help`` exits with code 0."""
    from damsafe.cli import main

    with pytest.raises(SystemExit) as exc_info:
        main(["preprocess", "inspect-crs", "--help"])
    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert "inspect-crs" in captured.out
    assert "--crs" in captured.out
    assert "--compare" in captured.out


def test_preprocess_reproject_help(capsys) -> None:
    """``preprocess reproject --help`` exits with code 0."""
    from damsafe.cli import main

    with pytest.raises(SystemExit) as exc_info:
        main(["preprocess", "reproject", "--help"])
    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert "reproject" in captured.out
    assert "--target-crs" in captured.out
    assert "Required" in captured.out


def test_preprocess_clip_help(capsys) -> None:
    """``preprocess clip --help`` exits with code 0."""
    from damsafe.cli import main

    with pytest.raises(SystemExit) as exc_info:
        main(["preprocess", "clip", "--help"])
    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert "clip" in captured.out
    assert "--minx" in captured.out
    assert "--miny" in captured.out
    assert "--maxx" in captured.out
    assert "--maxy" in captured.out


def test_preprocess_resample_help(capsys) -> None:
    """``preprocess resample --help`` exits with code 0."""
    from damsafe.cli import main

    with pytest.raises(SystemExit) as exc_info:
        main(["preprocess", "resample", "--help"])
    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert "resample" in captured.out
    assert "--resolution-x" in captured.out
    assert "--resolution-y" in captured.out
    assert "--method" in captured.out


def test_preprocess_reproject_missing_target_crs(capsys) -> None:
    """``preprocess reproject`` without --target-crs exits with code 2."""
    from damsafe.cli import main

    with pytest.raises(SystemExit) as exc_info:
        main(["preprocess", "reproject", "nonexistent.tif"])
    assert exc_info.value.code == 2
    captured = capsys.readouterr()
    assert "--target-crs" in captured.err


# ---------------------------------------------------------------------------
# Additional Phase 3.2 deterministic GeoTIFF integration tests
# ---------------------------------------------------------------------------

def _write_multiband_raster(
    path: Path,
    data,
    *,
    crs: str | None = "EPSG:4326",
    bounds: tuple[float, float, float, float] = (77.0, 11.0, 78.0, 12.0),
    nodata: float | int | None = -9999.0,
) -> None:
    """Write a synthetic multi-band GeoTIFF fixture (shape: bands, h, w)."""
    import rasterio
    from rasterio.crs import CRS
    from rasterio.transform import from_bounds

    count, height, width = data.shape
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        height=height,
        width=width,
        count=count,
        dtype=data.dtype,
        crs=CRS.from_user_input(crs) if crs is not None else None,
        transform=from_bounds(*bounds, width, height),
        nodata=nodata,
    ) as dst:
        dst.write(data)


@requires_gis
def test_reproject_preserves_constant_surface_and_nodata(tmp_path: Path) -> None:
    """Horizontal reprojection preserves constant values within tolerance."""
    import numpy as np
    import rasterio

    data = np.full((8, 8), 250.5, dtype=np.float32)
    data[0, 0] = -9999.0
    source = tmp_path / "const_elev.tif"
    _write_synthetic_raster(
        source, data, bounds=(77.2, 11.4, 77.6, 11.8), nodata=-9999.0
    )
    before = _sha256(source)

    result = reproject_raster(
        source_path=source,
        target_crs="EPSG:32643",
        output_path=tmp_path / "const_utm43n.tif",
        resampling="bilinear",
    )
    assert _sha256(source) == before
    assert result.vertical_datum_transformation.startswith("none")
    assert result.source_checksum == before
    assert result.output_checksum == _sha256(result.output_path)

    with rasterio.open(result.output_path) as ds:
        arr = ds.read(1)
        valid = arr[arr != -9999.0]
        assert valid.size > 0
        np.testing.assert_allclose(valid, 250.5, rtol=1e-4, atol=1e-3)
        assert np.any(arr == -9999.0)


@requires_gis
def test_multiband_reproject_clip_resample(tmp_path: Path) -> None:
    """Multi-band rasters process band by band without losing bands or values."""
    import numpy as np
    import rasterio

    band1 = np.full((6, 6), 100.0, dtype=np.float32)
    band2 = np.full((6, 6), 200.0, dtype=np.float32)
    band1[0, 0] = -9999.0
    band2[5, 5] = -9999.0
    data = np.stack([band1, band2], axis=0)

    source = tmp_path / "multiband.tif"
    _write_multiband_raster(
        source, data, bounds=(0.0, 0.0, 6.0, 6.0), nodata=-9999.0
    )
    before = _sha256(source)

    # 1. Reproject
    rp = reproject_raster(
        source_path=source,
        target_crs="EPSG:3857",
        output_path=tmp_path / "mb_reproj.tif",
        resampling="nearest",
    )
    with rasterio.open(rp.output_path) as ds:
        assert ds.count == 2
        assert ds.nodata == -9999.0
        b1, b2 = ds.read(1), ds.read(2)
        assert np.all(b1[b1 != -9999.0] == 100.0)
        assert np.all(b2[b2 != -9999.0] == 200.0)

    # 2. Clip (same CRS)
    cl_same = clip_raster(
        source_path=source,
        bounds=(1.0, 1.0, 5.0, 5.0),
        geometry_crs="EPSG:4326",
        output_path=tmp_path / "mb_clip_same.tif",
    )
    assert cl_same.requested_bounds == (1.0, 1.0, 5.0, 5.0)
    assert cl_same.reproject_geometry_requested is False
    with rasterio.open(cl_same.output_path) as ds:
        assert ds.count == 2
        assert ds.width == 4 and ds.height == 4
        np.testing.assert_array_equal(ds.read(1), band1[1:5, 1:5])
        np.testing.assert_array_equal(ds.read(2), band2[1:5, 1:5])

    # 3. Clip (target_crs reprojection — exercises band-by-band reprojection)
    cl_reproj = clip_raster(
        source_path=source,
        bounds=(1.0, 1.0, 5.0, 5.0),
        geometry_crs="EPSG:4326",
        target_crs="EPSG:3857",
        output_path=tmp_path / "mb_clip_3857.tif",
    )
    assert cl_reproj.resampling == "bilinear"
    assert cl_reproj.vertical_datum_transformation.startswith("none")
    with rasterio.open(cl_reproj.output_path) as ds:
        assert ds.count == 2
        assert ds.nodata == -9999.0
        b1, b2 = ds.read(1), ds.read(2)
        np.testing.assert_allclose(b1[b1 != -9999.0], 100.0, rtol=1e-4, atol=1e-3)
        np.testing.assert_allclose(b2[b2 != -9999.0], 200.0, rtol=1e-4, atol=1e-3)

    # 4. Resample
    rs = resample_raster(
        source_path=source,
        resolution_x=2.0,
        resolution_y=2.0,
        output_path=tmp_path / "mb_resample.tif",
        method="nearest",
    )
    assert rs.requested_resolution_x == 2.0
    assert rs.requested_resolution_y == 2.0
    with rasterio.open(rs.output_path) as ds:
        assert ds.count == 2
        assert ds.width == 3 and ds.height == 3

    # Source remains completely unchanged across all operations.
    assert _sha256(source) == before


@requires_gis
def test_reproject_and_resample_reject_overwrite_and_bad_block_size(
    tmp_path: Path,
) -> None:
    """reproject_raster and resample_raster refuse to overwrite the source."""
    import numpy as np

    data = np.ones((4, 4), dtype=np.float32) * 10.0
    source = tmp_path / "no_overwrite.tif"
    _write_synthetic_raster(source, data, bounds=(0.0, 0.0, 4.0, 4.0))
    before = _sha256(source)

    with pytest.raises(ValueError, match="block_size must be positive"):
        reproject_raster(
            source_path=source,
            target_crs="EPSG:32643",
            output_path=tmp_path / "bad_bs.tif",
            block_size=0,
        )
    with pytest.raises(ValueError, match="must not overwrite"):
        reproject_raster(
            source_path=source,
            target_crs="EPSG:32643",
            output_path=source,
        )
    with pytest.raises(ValueError, match="must not overwrite"):
        resample_raster(
            source_path=source,
            resolution_x=2.0,
            resolution_y=2.0,
            output_path=source,
        )
    assert _sha256(source) == before


@requires_gis
def test_resample_bilinear_and_cubic_preserve_constant_values(
    tmp_path: Path,
) -> None:
    """Bilinear and cubic resampling preserve a constant interior surface."""
    import numpy as np
    import rasterio

    data = np.full((8, 8), 312.25, dtype=np.float32)
    source = tmp_path / "flat.tif"
    _write_synthetic_raster(
        source, data, bounds=(0.0, 0.0, 8.0, 8.0), nodata=-9999.0
    )

    for method in ("bilinear", "cubic"):
        out = tmp_path / f"flat_{method}.tif"
        resample_raster(
            source_path=source,
            resolution_x=2.0,
            resolution_y=2.0,
            output_path=out,
            method=method,
        )
        with rasterio.open(out) as ds:
            arr = ds.read(1)
            np.testing.assert_allclose(arr, 312.25, rtol=1e-4, atol=1e-3)


# ---------------------------------------------------------------------------
# Phase 3.2 real CLI GeoTIFF execution tests
# ---------------------------------------------------------------------------

@requires_gis
def test_cli_preprocess_inspect_crs_real(tmp_path: Path, capsys) -> None:
    """CLI ``preprocess inspect-crs`` inspects and compares real GeoTIFF CRS."""
    import numpy as np

    from damsafe.cli import main

    data = np.ones((4, 4), dtype=np.float32)
    source = tmp_path / "cli_crs.tif"
    _write_synthetic_raster(source, data, crs="EPSG:4326", bounds=(77.0, 11.0, 78.0, 12.0))

    rc = main(["preprocess", "inspect-crs", str(source), "--compare", "EPSG:32643"])
    assert rc == 0
    out = capsys.readouterr().out
    assert "EPSG:4326" in out
    assert "Equivalent: False" in out

    # Missing CRS warning path
    no_crs = tmp_path / "cli_no_crs.tif"
    _write_synthetic_raster(no_crs, data, crs=None, bounds=(0.0, 0.0, 4.0, 4.0))
    rc_missing = main(["preprocess", "inspect-crs", str(no_crs)])
    assert rc_missing == 0
    out_missing = capsys.readouterr().out
    assert "missing" in out_missing.lower()

    # Nonexistent file returns exit code 1
    assert main(["preprocess", "inspect-crs", str(tmp_path / "missing.tif")]) == 1


@requires_gis
def test_cli_preprocess_reproject_real(tmp_path: Path, capsys) -> None:
    """CLI ``preprocess reproject`` writes a valid reprojected GeoTIFF."""
    import numpy as np
    import rasterio
    from rasterio.crs import CRS

    from damsafe.cli import main

    data = np.full((6, 6), 150.0, dtype=np.float32)
    data[0, 0] = -9999.0
    source = tmp_path / "cli_src.tif"
    out_path = tmp_path / "cli_reproj.tif"
    _write_synthetic_raster(source, data, bounds=(77.0, 11.0, 78.0, 12.0), nodata=-9999.0)
    before = _sha256(source)

    rc = main([
        "preprocess", "reproject", str(source),
        "--target-crs", "EPSG:32643",
        "--output", str(out_path),
        "--resampling", "bilinear",
    ])
    assert rc == 0
    stdout = capsys.readouterr().out
    assert "EPSG:32643" in stdout
    assert out_path.exists()
    assert _sha256(source) == before
    with rasterio.open(out_path) as ds:
        assert str(ds.crs) == str(CRS.from_epsg(32643))
        assert ds.nodata == -9999.0


@requires_gis
def test_cli_preprocess_clip_real(tmp_path: Path, capsys) -> None:
    """CLI ``preprocess clip`` clips a real GeoTIFF and enforces geometry CRS."""
    import numpy as np
    import pyproj
    import rasterio

    from damsafe.cli import main

    data = np.arange(100.0, 136.0, dtype=np.float32).reshape(6, 6)
    source = tmp_path / "cli_clip_src.tif"
    out_same = tmp_path / "cli_clipped.tif"
    _write_synthetic_raster(source, data, bounds=(77.0, 11.0, 78.0, 12.0), nodata=-9999.0)
    before = _sha256(source)

    # Missing --geometry-crs must fail cleanly with exit code 1.
    rc_err = main([
        "preprocess", "clip", str(source),
        "--minx", "77.2", "--miny", "11.2", "--maxx", "77.8", "--maxy", "11.8",
        "--output", str(tmp_path / "should_not_create.tif"),
    ])
    assert rc_err == 1
    assert "geometry_crs is required" in capsys.readouterr().out

    # Same-CRS clip
    rc = main([
        "preprocess", "clip", str(source),
        "--minx", "77.0", "--miny", "11.0", "--maxx", "77.5", "--maxy", "11.5",
        "--geometry-crs", "EPSG:4326",
        "--output", str(out_same),
    ])
    assert rc == 0
    assert out_same.exists()
    with rasterio.open(out_same) as ds:
        assert str(ds.crs) == "EPSG:4326"
        assert ds.width == 3 and ds.height == 3

    # Reprojected geometry clip via --reproject-geometry
    transformer = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:32643", always_xy=True)
    utm_bounds = transformer.transform_bounds(77.2, 11.2, 77.8, 11.8)
    out_reproj_geom = tmp_path / "cli_clipped_utm_geom.tif"
    rc_rg = main([
        "preprocess", "clip", str(source),
        "--minx", str(utm_bounds[0]), "--miny", str(utm_bounds[1]),
        "--maxx", str(utm_bounds[2]), "--maxy", str(utm_bounds[3]),
        "--geometry-crs", "EPSG:32643",
        "--reproject-geometry",
        "--output", str(out_reproj_geom),
    ])
    assert rc_rg == 0
    assert out_reproj_geom.exists()
    assert _sha256(source) == before


@requires_gis
def test_cli_preprocess_resample_real(tmp_path: Path, capsys) -> None:
    """CLI ``preprocess resample`` coarsens a real GeoTIFF with exact averages."""
    import numpy as np
    import rasterio

    from damsafe.cli import main

    data = np.arange(1.0, 17.0, dtype=np.float32).reshape(4, 4)
    source = tmp_path / "cli_rs_src.tif"
    out_path = tmp_path / "cli_rs_out.tif"
    _write_synthetic_raster(source, data, bounds=(0.0, 0.0, 4.0, 4.0), nodata=-9999.0)
    before = _sha256(source)

    rc = main([
        "preprocess", "resample", str(source),
        "--resolution-x", "2.0",
        "--resolution-y", "2.0",
        "--method", "average",
        "--output", str(out_path),
    ])
    assert rc == 0
    assert out_path.exists()
    assert _sha256(source) == before
    with rasterio.open(out_path) as ds:
        assert ds.width == 2 and ds.height == 2
        expected = np.array([[3.5, 5.5], [11.5, 13.5]], dtype=np.float32)
        np.testing.assert_allclose(ds.read(1), expected, rtol=1e-5, atol=1e-5)
