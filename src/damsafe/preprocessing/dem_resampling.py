"""DEM resampling for DamSafe GIS preprocessing.

Resamples rasters to a target resolution using Rasterio as an optional
dependency.  Supports nearest neighbour, bilinear, cubic, and average
resampling methods.

Source raster files are never modified; outputs are written only to
``data/processed/``.  Resampling does not create new terrain information
or improve the source's true spatial accuracy — it only changes the
pixel grid.
"""

from __future__ import annotations

import importlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from damsafe.core.logging import get_logger
from damsafe.core.paths import DATA_PROCESSED_DIR
from damsafe.preprocessing._provenance import (
    DEFAULT_WARP_MEM_LIMIT_MB,
    WARN_ARRAY_BYTES,
    affine_to_tuple,
    estimate_band_bytes,
    now_iso,
    sha256_file,
    software_versions,
)

logger = get_logger(__name__)


class ResamplingUnavailableError(RuntimeError):
    """Raised when Rasterio is required but not installed."""


@dataclass(frozen=True)
class ResamplingResult:
    """Result of a raster resampling operation.

    Attributes:
        output_path: Path to the resampled raster in ``data/processed/``.
        source_crs: Source CRS identifier.
        input_file: Path to the source raster.
        output_width: Output raster width in pixels.
        output_height: Output raster height in pixels.
        output_resolution_x: Output pixel width in CRS units.
        output_resolution_y: Output pixel height in CRS units.
        method: Resampling method used.
        nodata_value: NoData value preserved from source.
        processing_timestamp: ISO 8601 timestamp of the operation.
        source_checksum: SHA-256 checksum of the source file.
        output_checksum: SHA-256 checksum of the output file.
        operation: Name of the operation.
        requested_resolution_x: Requested output pixel width.
        requested_resolution_y: Requested output pixel height.
        output_transform: Output affine transform coefficients.
        software_versions: Versions of software used.
        vertical_datum_transformation: Explicit statement that no
            vertical datum conversion was performed.
    """

    output_path: Path
    source_crs: str
    input_file: Path
    output_width: int
    output_height: int
    output_resolution_x: float
    output_resolution_y: float
    method: str
    nodata_value: float | None
    processing_timestamp: str
    source_checksum: str
    output_checksum: str
    operation: str = "resample"
    requested_resolution_x: float | None = None
    requested_resolution_y: float | None = None
    output_transform: tuple[float, ...] | None = None
    software_versions: dict[str, str] = field(default_factory=dict)
    vertical_datum_transformation: str = "none (resampling only)"


def _require_rasterio() -> Any:
    """Import Rasterio or raise :class:`ResamplingUnavailableError`."""
    try:
        return importlib.import_module("rasterio")
    except ImportError:
        raise ResamplingUnavailableError(
            "rasterio is not installed.  Install damsafe[gis] to enable "
            "raster resampling.  No resampling will be performed."
        )


def _now_iso() -> str:
    """Return current UTC timestamp in ISO 8601 format."""
    return now_iso()


def _sha256(file_path: Path) -> str:
    """Calculate SHA-256 checksum of a file in 8 KiB chunks."""
    return sha256_file(file_path)


#: Resampling methods and their appropriate use cases.
RESAMPLING_METHOD_INFO: dict[str, str] = {
    "nearest": (
        "Nearest neighbour. Preserves original cell values without "
        "interpolation. Appropriate for categorical data (e.g. land use "
        "classes) or when introducing interpolated values must be avoided."
    ),
    "bilinear": (
        "Bilinear interpolation. Smooth continuous surfaces by averaging "
        "the four nearest cells. Appropriate for elevation DEMs where "
        "smooth transitions are desired, but does not add new terrain "
        "information."
    ),
    "cubic": (
        "Cubic convolution. Smoother than bilinear using 16 nearest "
        "cells. Appropriate for continuous surfaces where smoother "
        "output is needed, but may overshoot or undershoot extreme "
        "values."
    ),
    "average": (
        "Average (mean) of cells in the output window. Appropriate when "
        "coarsening resolution and preserving area-integrated values "
        "is more important than preserving peaks. Can smooth out sharp "
        "features."
    ),
}

VALID_RESAMPLING_METHODS: frozenset[str] = frozenset(
    {"nearest", "bilinear", "cubic", "average"}
)


def get_resampling_method_info(method: str) -> str:
    """Return a human-readable description of when to use a resampling method.

    Args:
        method: Resampling method name.

    Returns:
        Description of appropriate use cases.

    Raises:
        ValueError: If the method is not recognized.
    """
    if method not in VALID_RESAMPLING_METHODS:
        raise ValueError(
            f"Unknown resampling method '{method}'. "
            f"Valid methods: {sorted(VALID_RESAMPLING_METHODS)}"
        )
    return RESAMPLING_METHOD_INFO[method]


def _require_resampling_method(method: str) -> Any:
    """Return the Rasterio Resampling enum for a method name."""
    _require_rasterio()
    from rasterio.enums import Resampling  # type: ignore[import-not-found]

    method_map = {
        "nearest": Resampling.nearest,
        "bilinear": Resampling.bilinear,
        "cubic": Resampling.cubic,
        "average": Resampling.average,
    }
    return method_map[method]


def resample_raster(
    source_path: Path,
    resolution_x: float,
    resolution_y: float,
    output_path: Path | None = None,
    method: str = "bilinear",
) -> ResamplingResult:
    """Resample a raster to a target resolution.

    Uses Rasterio's GDAL-backed warp.reproject band by band to resample
    the raster.  Resampling changes the pixel grid only and does not
    create new terrain information.  The source raster is never modified.
    Output is written to ``data/processed/``.

    Resolution must be supplied explicitly — no default resolution is
    assumed.

    Args:
        source_path: Path to the source raster file.
        resolution_x: Target pixel width in source CRS units.
        resolution_y: Target pixel height in source CRS units.
        output_path: Path for the resampled output.  If None, a default
            path under ``data/processed/`` is generated.
        method: Resampling method — "nearest", "bilinear", "cubic",
            or "average".  Defaults to "bilinear".

    Returns:
        A :class:`ResamplingResult` with full processing provenance.

    Raises:
        FileNotFoundError: If the source file does not exist.
        ResamplingUnavailableError: If Rasterio is not installed.
        ValueError: If resolution values are invalid, method is
            unsupported, or source CRS is missing.
    """
    # Validate arguments before requiring rasterio, so argument errors
    # are clear even when the dependency is missing.
    if resolution_x <= 0 or resolution_y <= 0:
        raise ValueError(
            f"Resolution must be positive: got x={resolution_x}, y={resolution_y}"
        )

    if method not in VALID_RESAMPLING_METHODS:
        raise ValueError(
            f"Unsupported resampling method '{method}'. "
            f"Valid methods: {sorted(VALID_RESAMPLING_METHODS)}"
        )

    rasterio = _require_rasterio()

    from rasterio.warp import calculate_default_transform, reproject  # type: ignore[import-not-found]

    if not source_path.exists():
        raise FileNotFoundError(f"Source raster not found: {source_path}")

    resampling_method = _require_resampling_method(method)

    with rasterio.open(source_path) as src:
        source_crs_obj = src.crs
        if source_crs_obj is None:
            raise ValueError(
                f"Source raster '{source_path.name}' has no CRS defined. "
                "A source CRS is required for resampling."
            )

        source_crs_str = str(source_crs_obj)
        source_nodata = src.nodata
        source_width = src.width
        source_height = src.height
        source_transform = src.transform

        # Calculate default transform for the target resolution.
        transform, width, height = calculate_default_transform(
            source_crs_obj,
            source_crs_obj,
            source_width,
            source_height,
            *src.bounds,
            resolution=(resolution_x, resolution_y),
        )

        # Determine output path.
        if output_path is None:
            output_path = (
                DATA_PROCESSED_DIR
                / f"{source_path.stem}_resampled{source_path.suffix}"
            )
        output_path = Path(output_path)
        if output_path.resolve() == source_path.resolve():
            raise ValueError(
                "Output path must not overwrite the source raster: "
                f"{source_path}"
            )
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # Build output profile.
        profile = src.profile.copy()
        profile.update(
            crs=source_crs_obj,
            transform=transform,
            width=width,
            height=height,
            nodata=source_nodata,
        )

        # Warn if a single output band would be large on an 8 GB RAM host.
        itemsize = 4
        try:
            import numpy as np  # type: ignore[import-not-found]

            itemsize = np.dtype(src.dtypes[0]).itemsize
        except (ImportError, TypeError, ValueError) as exc:
            logger.debug("Could not determine dtype itemsize for memory check: %s", exc)
        est_bytes = estimate_band_bytes(width, height, itemsize)
        if est_bytes >= WARN_ARRAY_BYTES:
            logger.warning(
                "Resampled output band estimate is %.1f MiB (%dx%d); "
                "using GDAL warp_mem_limit=%d MiB to bound working memory.",
                est_bytes / (1024 * 1024),
                width,
                height,
                DEFAULT_WARP_MEM_LIMIT_MB,
            )

        # Write resampled raster band by band.
        with rasterio.open(output_path, "w", **profile) as dst:
            for band in range(1, src.count + 1):
                reproject(
                    source=rasterio.band(src, band),
                    destination=rasterio.band(dst, band),
                    src_transform=source_transform,
                    src_crs=source_crs_obj,
                    dst_transform=transform,
                    dst_crs=source_crs_obj,
                    resampling=resampling_method,
                    src_nodata=source_nodata,
                    dst_nodata=source_nodata,
                    warp_mem_limit=DEFAULT_WARP_MEM_LIMIT_MB,
                )

    # Compute checksums.
    output_checksum = _sha256(output_path)
    source_checksum = _sha256(source_path)

    processing_timestamp = _now_iso()
    versions = software_versions(rasterio_module=rasterio)
    output_transform = affine_to_tuple(transform)
    nodata_value = float(source_nodata) if source_nodata is not None else None

    result = ResamplingResult(
        output_path=output_path,
        source_crs=source_crs_str,
        input_file=source_path,
        output_width=width,
        output_height=height,
        output_resolution_x=abs(float(transform.a)),
        output_resolution_y=abs(float(transform.e)),
        method=method,
        nodata_value=nodata_value,
        processing_timestamp=processing_timestamp,
        source_checksum=source_checksum,
        output_checksum=output_checksum,
        operation="resample",
        requested_resolution_x=resolution_x,
        requested_resolution_y=resolution_y,
        output_transform=output_transform,
        software_versions=versions,
        vertical_datum_transformation="none (resampling only)",
    )

    logger.info(
        "Resampled %s from %dx%d to %dx%d using %s -> %s",
        source_path.name,
        source_width,
        source_height,
        width,
        height,
        method,
        output_path,
    )
    return result


__all__ = [
    "RESAMPLING_METHOD_INFO",
    "VALID_RESAMPLING_METHODS",
    "ResamplingResult",
    "ResamplingUnavailableError",
    "get_resampling_method_info",
    "resample_raster",
]
