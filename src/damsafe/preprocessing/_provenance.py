"""Shared provenance helpers for GIS preprocessing operations.

These helpers record accurate timestamps, file checksums, and software
versions.  They never claim vertical datum conversion or fabricate
processing details.
"""

from __future__ import annotations

import datetime
import hashlib
import logging
import platform
from pathlib import Path
from typing import Any

logger = logging.getLogger("damsafe." + __name__)


def now_iso() -> str:
    """Return current UTC timestamp in ISO 8601 format."""
    return datetime.datetime.now(datetime.UTC).isoformat()


def sha256_file(file_path: Path) -> str:
    """Calculate SHA-256 checksum of a file in 8 KiB chunks."""
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def software_versions(
    rasterio_module: Any | None = None,
    pyproj_module: Any | None = None,
) -> dict[str, str]:
    """Return versions of software relevant to a preprocessing operation.

    Args:
        rasterio_module: Imported Rasterio module, if used.
        pyproj_module: Imported PyProj module, if used.

    Returns:
        Mapping of software names to version strings.
    """
    from damsafe import __version__

    versions: dict[str, str] = {
        "damsafe": __version__,
        "python": platform.python_version(),
    }

    try:
        import numpy as np

        versions["numpy"] = np.__version__
    except ImportError:
        pass

    if rasterio_module is not None:
        versions["rasterio"] = str(
            getattr(rasterio_module, "__version__", "unknown")
        )
        try:
            versions["gdal"] = str(rasterio_module.__gdal_version__)
        except (AttributeError, TypeError, ValueError) as exc:
            logger.debug("Could not read GDAL version from rasterio: %s", exc)

    if pyproj_module is not None:
        versions["pyproj"] = str(
            getattr(pyproj_module, "__version__", "unknown")
        )
        try:
            versions["proj"] = str(pyproj_module.proj_version_str)
        except (AttributeError, TypeError, ValueError) as exc:
            logger.debug("Could not read PROJ version from pyproj: %s", exc)

    return versions


def affine_to_tuple(transform: Any) -> tuple[float, ...]:
    """Return the six affine coefficients as a JSON-friendly tuple."""
    return (
        float(transform.a),
        float(transform.b),
        float(transform.c),
        float(transform.d),
        float(transform.e),
        float(transform.f),
    )


#: Default GDAL warp working memory limit in MiB for CPU-only 8 GB RAM laptops.
DEFAULT_WARP_MEM_LIMIT_MB: int = 64

#: Threshold above which a single-band in-memory raster allocation emits a warning (256 MiB).
WARN_ARRAY_BYTES: int = 256 * 1024 * 1024


def estimate_band_bytes(width: int, height: int, dtype_itemsize: int) -> int:
    """Estimate memory in bytes for one uncompressed raster band."""
    return max(0, int(width)) * max(0, int(height)) * max(0, int(dtype_itemsize))


def crs_identifier(crs_obj: Any) -> str:
    """Return a concise canonical identifier for a PyProj CRS object."""
    try:
        epsg = crs_obj.to_epsg()
        if epsg is not None:
            return f"EPSG:{epsg}"
    except (AttributeError, TypeError, ValueError) as exc:
        logger.debug("Could not extract EPSG code from CRS: %s", exc)
    try:
        return str(crs_obj.to_wkt())
    except Exception:
        return str(crs_obj)
