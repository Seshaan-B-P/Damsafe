"""Pre-processing / GIS module.

Reprojects data to a common horizontal CRS, records vertical datum
metadata, resamples DEMs, clips to watershed boundaries, derives flow
direction and slope, and generates SPH particle setup and Delft3D FM
flexible meshes.  Exports vector layers to SHP and KML.

All GIS operations (CRS handling, raster reprojection, clipping,
resampling) require optional dependencies (rasterio, pyproj).  When these
are not installed, clear errors are raised rather than fabricating
geospatial results.

Public API:

* CRS handling:
  * :class:`damsafe.preprocessing.crs.CRSInfo`
  * :class:`damsafe.preprocessing.crs.CRSComparisonResult`
  * :class:`damsafe.preprocessing.crs.CRSUnavailableError`
  * :class:`damsafe.preprocessing.crs.ReprojectionRecord`
  * :func:`damsafe.preprocessing.crs.compare_crs`
  * :func:`damsafe.preprocessing.crs.default_crs`
  * :func:`damsafe.preprocessing.crs.detect_missing_crs`
  * :func:`damsafe.preprocessing.crs.get_coordinate_units`
  * :func:`damsafe.preprocessing.crs.identify_crs`
  * :func:`damsafe.preprocessing.crs.is_geographic_crs`
  * :func:`damsafe.preprocessing.crs.make_reprojection_record`
  * :func:`damsafe.preprocessing.crs.validate_crs`

* Raster reprojection:
  * :class:`damsafe.preprocessing.raster_processing.ReprojectionResult`
  * :class:`damsafe.preprocessing.raster_processing.RasterProcessingUnavailableError`
  * :func:`damsafe.preprocessing.raster_processing.reproject_raster`

* DEM clipping:
  * :class:`damsafe.preprocessing.dem_clipping.ClippingResult`
  * :class:`damsafe.preprocessing.dem_clipping.ClippingUnavailableError`
  * :class:`damsafe.preprocessing.dem_clipping.GeometrySpec`
  * :func:`damsafe.preprocessing.dem_clipping.clip_raster`
  * :func:`damsafe.preprocessing.dem_clipping.validate_geometry`

* DEM resampling:
  * :class:`damsafe.preprocessing.dem_resampling.ResamplingResult`
  * :class:`damsafe.preprocessing.dem_resampling.ResamplingUnavailableError`
  * :data:`damsafe.preprocessing.dem_resampling.RESAMPLING_METHOD_INFO`
  * :data:`damsafe.preprocessing.dem_resampling.VALID_RESAMPLING_METHODS`
  * :func:`damsafe.preprocessing.dem_resampling.get_resampling_method_info`
  * :func:`damsafe.preprocessing.dem_resampling.resample_raster`
"""

from __future__ import annotations

from damsafe.preprocessing.crs import (
    CRSComparisonResult,
    CRSInfo,
    CRSUnavailableError,
    ReprojectionRecord,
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
    ClippingResult,
    ClippingUnavailableError,
    GeometrySpec,
    clip_raster,
    validate_geometry,
)
from damsafe.preprocessing.dem_resampling import (
    RESAMPLING_METHOD_INFO,
    VALID_RESAMPLING_METHODS,
    ResamplingResult,
    ResamplingUnavailableError,
    get_resampling_method_info,
    resample_raster,
)
from damsafe.preprocessing.raster_processing import (
    RasterProcessingUnavailableError,
    ReprojectionResult,
    reproject_raster,
)

__all__ = [
    # CRS
    "CRSComparisonResult",
    "CRSInfo",
    "CRSUnavailableError",
    "ReprojectionRecord",
    "compare_crs",
    "default_crs",
    "detect_missing_crs",
    "get_coordinate_units",
    "identify_crs",
    "is_geographic_crs",
    "make_reprojection_record",
    "validate_crs",
    # Raster reprojection
    "ReprojectionResult",
    "RasterProcessingUnavailableError",
    "reproject_raster",
    # DEM clipping
    "ClippingResult",
    "ClippingUnavailableError",
    "GeometrySpec",
    "clip_raster",
    "validate_geometry",
    # DEM resampling
    "RESAMPLING_METHOD_INFO",
    "VALID_RESAMPLING_METHODS",
    "ResamplingResult",
    "ResamplingUnavailableError",
    "get_resampling_method_info",
    "resample_raster",
]
