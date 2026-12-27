"""Data ingestion module.

Imports DEM, river cross-section, dam geometry, and land-use data; tags
every input with provenance (:data:`damsafe.core.constants.PROVENANCE_SURVEYED`,
:data:`damsafe.core.constants.PROVENANCE_ESTIMATED`,
:data:`damsafe.core.constants.PROVENANCE_INTERPOLATED`); validates file
formats and CRS.  Never modifies raw files; writes preprocessed copies to
``data/processed/`` (AGENTS.md §2.1).

Public API:

* :class:`damsafe.data.metadata.DatasetMetadata` — dataset metadata record
* :class:`damsafe.data.metadata.METADATA_SCHEMA` — JSON schema for manifests
* :func:`damsafe.data.metadata.calculate_sha256` — SHA-256 checksum
* :func:`damsafe.data.metadata.validate_metadata_against_schema` — schema validation
* :class:`damsafe.data.registry.DatasetRegistry` — dataset registry
* :class:`damsafe.data.dem_inspection.GeoTIFFMetadata` — GeoTIFF metadata
* :func:`damsafe.data.dem_inspection.inspect_geotiff` — GeoTIFF inspection
* :func:`damsafe.data.dem_inspection.compute_elevation_statistics` — windowed elevation stats
* :func:`damsafe.data.dem_inspection.inspect_dem` — combined DEM inspection
* :class:`damsafe.data.dem_inspection.RasterioUnavailableError` — missing rasterio
* :class:`damsafe.data.ingestion.DatasetRef` — dataset reference (legacy)
* :func:`damsafe.data.ingestion.validate_dataset_ref` — validate dataset ref
* :func:`damsafe.data.ingestion.is_dataset_verified` — check verification
"""

from __future__ import annotations

from damsafe.data.bhuvan import (
    BHUVAN_DAILY_DOWNLOAD_LIMIT,
    BHUVAN_PORTAL_URL,
    BHUVAN_PRODUCT,
    INITIAL_METTUR_AOI,
    AOIManifest,
    BhuvanImportItem,
    BhuvanImportSummary,
    BoundingBox,
    DownloadQuotaTracker,
    assess_imported_bhuvan_dems,
    generate_aoi_manifest,
    get_bhuvan_status,
    import_bhuvan_incoming,
    open_bhuvan_portal,
    save_aoi_manifest,
)
from damsafe.data.dem_inspection import (
    GeoTIFFMetadata,
    RasterioUnavailableError,
    compute_elevation_statistics,
    inspect_dem,
    inspect_geotiff,
)
from damsafe.data.ingestion import (
    DatasetRef,
    is_dataset_verified,
    validate_dataset_ref,
)
from damsafe.data.metadata import (
    METADATA_SCHEMA,
    DatasetMetadata,
    calculate_sha256,
    validate_metadata_against_schema,
)
from damsafe.data.registry import DatasetRegistry
from damsafe.data.terrain_quality import (
    TERRAIN_TYPE_BATHYMETRY,
    TERRAIN_TYPE_LAND_DEM,
    VERTICAL_DATUM_UNVERIFIED,
    TerrainQualityReport,
    assess_terrain_dem,
)

__all__ = [
    "DatasetMetadata",
    "METADATA_SCHEMA",
    "calculate_sha256",
    "validate_metadata_against_schema",
    "DatasetRegistry",
    "GeoTIFFMetadata",
    "RasterioUnavailableError",
    "compute_elevation_statistics",
    "inspect_dem",
    "inspect_geotiff",
    "DatasetRef",
    "is_dataset_verified",
    "validate_dataset_ref",
    "TERRAIN_TYPE_BATHYMETRY",
    "TERRAIN_TYPE_LAND_DEM",
    "VERTICAL_DATUM_UNVERIFIED",
    "TerrainQualityReport",
    "assess_terrain_dem",
    "BHUVAN_DAILY_DOWNLOAD_LIMIT",
    "BHUVAN_PORTAL_URL",
    "BHUVAN_PRODUCT",
    "INITIAL_METTUR_AOI",
    "AOIManifest",
    "BhuvanImportItem",
    "BhuvanImportSummary",
    "BoundingBox",
    "DownloadQuotaTracker",
    "assess_imported_bhuvan_dems",
    "generate_aoi_manifest",
    "get_bhuvan_status",
    "import_bhuvan_incoming",
    "open_bhuvan_portal",
    "save_aoi_manifest",
]
