"""Scientific terrain-data ingestion and quality assessment for DamSafe.

Validates DEM GeoTIFF files read-only, inspects CRS and NoData metadata,
computes windowed elevation statistics (min, max, mean, std, valid fraction),
records SHA-256 checksum and explicit provenance/vertical-datum status, and
produces a structured JSON-serializable :class:`TerrainQualityReport`.

Scientific safeguards:
- Never modifies raw source files.
- Never assumes a horizontal CRS (e.g. EPSG:32643) or vertical datum (e.g. EGM96).
- Explicitly distinguishes land surface DEM elevation from submerged channel
  bathymetry and flags coarse (~30 m) DEMs as unsuitable for riverbed bathymetry.
- Uses windowed block-based reads to stay within the 8 GB RAM CPU-only budget.
"""

from __future__ import annotations

import datetime
import importlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from damsafe.core.constants import is_valid_provenance
from damsafe.core.logging import get_logger
from damsafe.data.dem_inspection import (
    _require_rasterio,
    compute_elevation_statistics,
)
from damsafe.data.metadata import calculate_sha256
from damsafe.preprocessing._provenance import software_versions

logger = get_logger(__name__)

#: Default window size in pixels for block-based elevation statistics.
DEFAULT_BLOCK_SIZE: int = 512

#: Conservative physical elevation sanity bounds in metres (flag-only, never clipped).
DEFAULT_MIN_PLAUSIBLE_ELEVATION_M: float = -500.0
DEFAULT_MAX_PLAUSIBLE_ELEVATION_M: float = 9000.0

#: Threshold in metres above which a DEM is flagged as coarse for channel bathymetry.
COARSE_RESOLUTION_THRESHOLD_M: float = 30.0

#: Approximate geographic degree equivalent of ~30 m near the equator/tropics.
COARSE_RESOLUTION_THRESHOLD_DEG: float = 0.00027

#: Explicit terrain surface type constants.
TERRAIN_TYPE_LAND_DEM: str = "land_surface_dem"
TERRAIN_TYPE_BATHYMETRY: str = "submerged_bathymetry"
VALID_TERRAIN_TYPES: frozenset[str] = frozenset(
    {TERRAIN_TYPE_LAND_DEM, TERRAIN_TYPE_BATHYMETRY}
)

#: Vertical datum verification status values.
VERTICAL_DATUM_UNVERIFIED: str = "unverified"
VERTICAL_DATUM_DECLARED_UNVERIFIED: str = "declared_unverified"

#: Standard note distinguishing land surface DEMs from submerged bathymetry.
BATHYMETRY_LIMITATION_NOTE: str = (
    "Land surface DEM elevation does not represent submerged riverbed "
    "bathymetry. A ~30 m spaceborne DEM (e.g. SRTM/ASTER) cannot be relied "
    "upon for in-channel bed geometry without surveyed or clearly labelled "
    "interpolated bathymetry/cross-section data."
)


def _now_iso() -> str:
    """Return current UTC timestamp in ISO 8601 format."""
    return datetime.datetime.now(datetime.UTC).isoformat()


def _try_import_pyproj() -> Any | None:
    """Return imported ``pyproj`` module if installed, otherwise ``None``."""
    try:
        return importlib.import_module("pyproj")
    except ImportError:
        return None


@dataclass(frozen=True)
class TerrainQualityReport:
    """Structured terrain quality-assessment report for a DEM GeoTIFF.

    All unknown or unverified metadata remain explicitly marked as ``None``
    or ``"unverified"`` — no CRS, vertical datum, or elevation value is
    ever assumed or fabricated.
    """

    file_path: str
    file_size_bytes: int
    sha256_checksum: str
    assessment_timestamp: str
    is_valid_geotiff: bool
    terrain_type: str = TERRAIN_TYPE_LAND_DEM
    provenance: str = "unverified"
    width: int | None = None
    height: int | None = None
    band_count: int | None = None
    data_type: str | None = None
    compression: str | None = None
    crs: str | None = None
    crs_status: str = "missing"
    crs_epsg: int | None = None
    crs_is_geographic: bool | None = None
    crs_units: str | None = None
    pixel_resolution_x: float | None = None
    pixel_resolution_y: float | None = None
    bounds: dict[str, float] | None = None
    nodata_value: float | None = None
    nodata_defined: bool = False
    vertical_datum: str | None = None
    vertical_datum_status: str = VERTICAL_DATUM_UNVERIFIED
    elevation_min: float | None = None
    elevation_max: float | None = None
    elevation_mean: float | None = None
    elevation_std: float | None = None
    valid_pixel_count: int | None = None
    nodata_pixel_count: int | None = None
    total_pixel_count: int | None = None
    valid_fraction: float | None = None
    block_size: int = DEFAULT_BLOCK_SIZE
    bathymetry_limitation_note: str = BATHYMETRY_LIMITATION_NOTE
    issues: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    software_versions: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Serialize the report to a JSON-compatible dictionary."""
        return asdict(self)

    def to_json(self, indent: int = 2) -> str:
        """Serialize the report to a formatted JSON string."""
        return json.dumps(self.to_dict(), indent=indent)


def _is_coarse_resolution(
    res_x: float | None,
    res_y: float | None,
    is_geographic: bool | None,
    units: str | None,
) -> bool:
    """Return True if pixel resolution is >= ~30 m (coarse for channel bed)."""
    if res_x is None or res_y is None:
        return False
    worst_res = max(abs(res_x), abs(res_y))
    if is_geographic is True:
        return worst_res >= COARSE_RESOLUTION_THRESHOLD_DEG
    if units is not None and units.lower() in ("metre", "meter", "m"):
        return worst_res >= COARSE_RESOLUTION_THRESHOLD_M
    return False


def assess_terrain_dem(
    file_path: Path,
    *,
    provenance: str | None = None,
    vertical_datum: str | None = None,
    terrain_type: str = TERRAIN_TYPE_LAND_DEM,
    block_size: int = DEFAULT_BLOCK_SIZE,
    min_plausible_elevation: float = DEFAULT_MIN_PLAUSIBLE_ELEVATION_M,
    max_plausible_elevation: float = DEFAULT_MAX_PLAUSIBLE_ELEVATION_M,
) -> TerrainQualityReport:
    """Validate and assess a terrain DEM GeoTIFF without modifying it.

    Reads raster metadata and computes single-pass windowed elevation
    statistics (min, max, mean, std, valid fraction).  If the file is not
    a readable GeoTIFF, returns a report with ``is_valid_geotiff=False``
    and a descriptive entry in ``issues`` rather than fabricating data.

    Args:
        file_path: Path to the DEM GeoTIFF file.
        provenance: Optional provenance tag (``surveyed``, ``estimated``,
            or ``interpolated``).  If ``None``, recorded as ``"unverified"``.
        vertical_datum: Optional explicitly declared vertical datum.  Never
            assumed; defaults to ``None`` with status ``"unverified"``.
        terrain_type: One of ``"land_surface_dem"`` (default) or
            ``"submerged_bathymetry"``.
        block_size: Window size in pixels for block-based reading (> 0).
        min_plausible_elevation: Lower bound for warning on unusual values.
        max_plausible_elevation: Upper bound for warning on unusual values.

    Returns:
        A structured :class:`TerrainQualityReport`.

    Raises:
        FileNotFoundError: If *file_path* does not exist.
        ValueError: If *file_path* is not a file, *block_size* <= 0,
            *provenance* is invalid, or *terrain_type* is invalid.
        RasterioUnavailableError: If Rasterio is not installed.
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"DEM file not found: {path}")
    if not path.is_file():
        raise ValueError(f"Not a regular file: {path}")
    if block_size <= 0:
        raise ValueError(f"block_size must be positive: got {block_size}")
    if terrain_type not in VALID_TERRAIN_TYPES:
        raise ValueError(
            f"Invalid terrain_type '{terrain_type}'. "
            f"Must be one of: {sorted(VALID_TERRAIN_TYPES)}"
        )
    if provenance is not None and not is_valid_provenance(provenance):
        raise ValueError(
            f"Invalid provenance '{provenance}'. "
            "Must be one of: surveyed, estimated, interpolated"
        )
    if min_plausible_elevation >= max_plausible_elevation:
        raise ValueError(
            "min_plausible_elevation must be less than max_plausible_elevation"
        )

    rasterio = _require_rasterio()
    pyproj = _try_import_pyproj()

    file_size = path.stat().st_size
    checksum = calculate_sha256(path)
    timestamp = _now_iso()
    versions = software_versions(rasterio_module=rasterio, pyproj_module=pyproj)

    recorded_provenance = provenance if provenance is not None else "unverified"
    vertical_datum_status = (
        VERTICAL_DATUM_DECLARED_UNVERIFIED
        if vertical_datum is not None
        else VERTICAL_DATUM_UNVERIFIED
    )

    issues: list[str] = []
    warnings: list[str] = []

    if vertical_datum is None:
        warnings.append(
            "Vertical datum is unverified and not specified; no datum "
            "(e.g. EGM96) is assumed."
        )
    else:
        warnings.append(
            f"Vertical datum '{vertical_datum}' is declared but unverified; "
            "confirm against authoritative source documentation."
        )

    if recorded_provenance == "unverified":
        warnings.append(
            "Dataset provenance is not specified; recorded as 'unverified'."
        )

    # Validate readability as a GeoTIFF without altering the file.
    try:
        with rasterio.open(path) as src:
            width = int(src.width)
            height = int(src.height)
            band_count = int(src.count)
            data_type = str(src.dtypes[0]) if src.dtypes else None
            compression = str(src.compression) if src.compression else None
            res_x = float(src.res[0]) if src.res else None
            res_y = float(src.res[1]) if src.res else None
            bounds = {
                "minx": float(src.bounds.left),
                "miny": float(src.bounds.bottom),
                "maxx": float(src.bounds.right),
                "maxy": float(src.bounds.top),
            }
            nodata_defined = src.nodata is not None
            nodata_value = float(src.nodata) if nodata_defined else None
            src_crs = src.crs
            crs_str = str(src_crs) if src_crs is not None else None
    except Exception as exc:
        logger.warning("Failed to open DEM '%s' as a valid raster: %s", path, exc)
        issues.append(f"Invalid or unreadable raster file: {exc}")
        return TerrainQualityReport(
            file_path=str(path),
            file_size_bytes=file_size,
            sha256_checksum=checksum,
            assessment_timestamp=timestamp,
            is_valid_geotiff=False,
            terrain_type=terrain_type,
            provenance=recorded_provenance,
            vertical_datum=vertical_datum,
            vertical_datum_status=vertical_datum_status,
            block_size=block_size,
            issues=issues,
            warnings=warnings,
            software_versions=versions,
        )

    # Validate CRS explicitly without assuming a zone or datum.
    crs_status = "missing"
    crs_epsg: int | None = None
    crs_is_geographic: bool | None = None
    crs_units: str | None = None

    if crs_str is None:
        issues.append(
            "Horizontal CRS is missing; no CRS (e.g. EPSG:32643) is assumed."
        )
    elif pyproj is not None:
        try:
            crs_obj = pyproj.CRS.from_user_input(crs_str)
            crs_status = "present_unverified"
            crs_epsg = crs_obj.to_epsg()
            crs_is_geographic = bool(crs_obj.is_geographic)
            if crs_obj.axis_info:
                crs_units = crs_obj.axis_info[0].unit_name
        except Exception as exc:
            crs_status = "invalid"
            issues.append(f"Horizontal CRS definition could not be parsed: {exc}")
    else:
        crs_status = "present_unverified"
        warnings.append(
            "pyproj is not installed; CRS validity and units could not be verified."
        )

    if not nodata_defined:
        warnings.append(
            "NoData value is not defined in raster metadata; non-finite "
            "values (NaN/Inf) are still excluded from elevation statistics."
        )

    if terrain_type == TERRAIN_TYPE_LAND_DEM and _is_coarse_resolution(
        res_x, res_y, crs_is_geographic, crs_units
    ):
        warnings.append(
            f"Coarse DEM resolution ({res_x} x {res_y} {crs_units or 'units'}): "
            "does not provide reliable submerged riverbed bathymetry."
        )

    # Compute memory-bounded windowed elevation statistics.
    stats = compute_elevation_statistics(path, block_size=block_size)
    elev_min = stats["min"]
    elev_max = stats["max"]
    elev_mean = stats["mean"]
    elev_std = stats["std"]
    valid_count = stats["count"]
    nodata_count = stats["nodata_count"]
    total_pixels = stats["total_pixels"]
    valid_fraction = stats["valid_fraction"]

    if valid_count == 0:
        issues.append("Raster contains zero valid elevation pixels.")
    else:
        if elev_min is not None and elev_min < min_plausible_elevation:
            warnings.append(
                f"Unusually low minimum elevation ({elev_min:.3f}); "
                f"below plausibility threshold ({min_plausible_elevation:.1f})."
            )
        if elev_max is not None and elev_max > max_plausible_elevation:
            warnings.append(
                f"Unusually high maximum elevation ({elev_max:.3f}); "
                f"above plausibility threshold ({max_plausible_elevation:.1f})."
            )

    return TerrainQualityReport(
        file_path=str(path),
        file_size_bytes=file_size,
        sha256_checksum=checksum,
        assessment_timestamp=timestamp,
        is_valid_geotiff=True,
        terrain_type=terrain_type,
        provenance=recorded_provenance,
        width=width,
        height=height,
        band_count=band_count,
        data_type=data_type,
        compression=compression,
        crs=crs_str,
        crs_status=crs_status,
        crs_epsg=crs_epsg,
        crs_is_geographic=crs_is_geographic,
        crs_units=crs_units,
        pixel_resolution_x=res_x,
        pixel_resolution_y=res_y,
        bounds=bounds,
        nodata_value=nodata_value,
        nodata_defined=nodata_defined,
        vertical_datum=vertical_datum,
        vertical_datum_status=vertical_datum_status,
        elevation_min=elev_min,
        elevation_max=elev_max,
        elevation_mean=elev_mean,
        elevation_std=elev_std,
        valid_pixel_count=valid_count,
        nodata_pixel_count=nodata_count,
        total_pixel_count=total_pixels,
        valid_fraction=valid_fraction,
        block_size=block_size,
        issues=issues,
        warnings=warnings,
        software_versions=versions,
    )


__all__ = [
    "BATHYMETRY_LIMITATION_NOTE",
    "COARSE_RESOLUTION_THRESHOLD_DEG",
    "COARSE_RESOLUTION_THRESHOLD_M",
    "DEFAULT_BLOCK_SIZE",
    "DEFAULT_MAX_PLAUSIBLE_ELEVATION_M",
    "DEFAULT_MIN_PLAUSIBLE_ELEVATION_M",
    "TERRAIN_TYPE_BATHYMETRY",
    "TERRAIN_TYPE_LAND_DEM",
    "VALID_TERRAIN_TYPES",
    "VERTICAL_DATUM_DECLARED_UNVERIFIED",
    "VERTICAL_DATUM_UNVERIFIED",
    "TerrainQualityReport",
    "assess_terrain_dem",
]
