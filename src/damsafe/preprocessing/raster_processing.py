"""Raster reprojection for DamSafe GIS preprocessing.

Reprojects rasters between horizontal coordinate reference systems using
Rasterio and PyProj as optional dependencies.  Source raster files are
never modified; outputs are written only to ``data/processed/``.

Only horizontal CRS reprojection is performed.  Vertical datum conversion
is explicitly out of scope — horizontal reprojection must not be described
as vertical datum reconciliation.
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
    crs_identifier,
    estimate_band_bytes,
    now_iso,
    sha256_file,
    software_versions,
)

logger = get_logger(__name__)


class RasterProcessingUnavailableError(RuntimeError):
    """Raised when Rasterio/PyProj are required but not installed."""


@dataclass(frozen=True)
class ReprojectionResult:
    """Result of a raster reprojection operation.

    Attributes:
        output_path: Path to the reprojected raster in ``data/processed/``.
        source_crs: Source CRS identifier.
        target_crs: Target CRS identifier.
        transformation_method: Method used (e.g. "rasterio.warp.reproject").
        input_file: Path to the source raster.
        output_width: Output raster width in pixels.
        output_height: Output raster height in pixels.
        output_resolution_x: Output pixel width in target CRS units.
        output_resolution_y: Output pixel height in target CRS units.
        nodata_value: NoData value preserved from source.
        processing_timestamp: ISO 8601 timestamp of the operation.
        source_checksum: SHA-256 checksum of the source file.
        output_checksum: SHA-256 checksum of the output file.
        record: ReprojectionRecord for the preprocessing log.
        operation: Name of the operation.
        resampling: Resampling method used.
        requested_resolution_x: Requested output pixel width, if any.
        requested_resolution_y: Requested output pixel height, if any.
        output_transform: Output affine transform coefficients.
        software_versions: Versions of software used.
        vertical_datum_transformation: Explicit statement that no
            vertical datum conversion was performed.
    """

    output_path: Path
    source_crs: str
    target_crs: str
    transformation_method: str
    input_file: Path
    output_width: int
    output_height: int
    output_resolution_x: float
    output_resolution_y: float
    nodata_value: float | None
    processing_timestamp: str
    source_checksum: str
    output_checksum: str
    record: Any  # ReprojectionRecord from crs module
    operation: str = "reproject"
    resampling: str = "bilinear"
    requested_resolution_x: float | None = None
    requested_resolution_y: float | None = None
    output_transform: tuple[float, ...] | None = None
    software_versions: dict[str, str] = field(default_factory=dict)
    vertical_datum_transformation: str = (
        "none (horizontal CRS reprojection only)"
    )


def _require_rasterio() -> Any:
    """Import Rasterio or raise :class:`RasterProcessingUnavailableError`."""
    try:
        return importlib.import_module("rasterio")
    except ImportError:
        raise RasterProcessingUnavailableError(
            "rasterio is not installed.  Install damsafe[gis] to enable "
            "raster reprojection.  No raster processing will be performed."
        )


def _require_pyproj() -> Any:
    """Import PyProj or raise :class:`RasterProcessingUnavailableError`."""
    try:
        return importlib.import_module("pyproj")
    except ImportError:
        raise RasterProcessingUnavailableError(
            "pyproj is not installed.  Install damsafe[gis] to enable "
            "CRS transformation.  No raster reprojection will be performed."
        )


def _now_iso() -> str:
    """Return current UTC timestamp in ISO 8601 format."""
    return now_iso()


def _sha256(file_path: Path) -> str:
    """Calculate SHA-256 checksum of a file in 8 KiB chunks."""
    return sha256_file(file_path)


def reproject_raster(
    source_path: Path,
    target_crs: str | int,
    output_path: Path | None = None,
    resolution_x: float | None = None,
    resolution_y: float | None = None,
    resampling: str = "bilinear",
    block_size: int = 512,
) -> ReprojectionResult:
    """Reproject a raster to a target horizontal CRS.

    Uses Rasterio's GDAL-backed ``warp.reproject``, operating band by
    band.  This implementation does not run an explicit window/block
    loop over the raster; GDAL/Rasterio handles the warp internally.
    Only horizontal CRS reprojection is performed — no vertical datum
    conversion is claimed or attempted.  The source raster is never
    modified.  Output is written to ``data/processed/`` unless an
    alternative output path is supplied.

    Args:
        source_path: Path to the source raster file.
        target_crs: Target CRS identifier (EPSG code or WKT string).
            Required — no default CRS is assumed.
        output_path: Path for the reprojected output.  If None, a default
            path under ``data/processed/`` is generated.
        resolution_x: Target pixel width in target CRS units.  If None,
            the source resolution is preserved where possible.
        resolution_y: Target pixel height in target CRS units.  If None,
            the source resolution is preserved where possible.
        resampling: Resampling method — "nearest", "bilinear", "cubic",
            or "average".  Defaults to "bilinear".
        block_size: Reserved for a future explicit windowed-processing
            implementation; currently unused.

    Returns:
        A :class:`ReprojectionResult` with full processing provenance.

    Raises:
        FileNotFoundError: If the source file does not exist.
        RasterProcessingUnavailableError: If Rasterio or PyProj are not
            installed.
        ValueError: If the target CRS is invalid, resampling method is
            unsupported, or source CRS is missing.
    """
    if block_size <= 0:
        raise ValueError(f"block_size must be positive: got {block_size}")

    # Validate arguments before requiring heavy dependencies, so that
    # argument errors are clear even when rasterio/pyproj are missing.
    valid_resampling = {"nearest", "bilinear", "cubic", "average"}
    if resampling not in valid_resampling:
        raise ValueError(
            f"Unsupported resampling method '{resampling}'. "
            f"Must be one of: {sorted(valid_resampling)}"
        )

    # Lightweight target CRS format check before requiring pyproj.
    # A valid CRS identifier is typically "EPSG:NNNN" or a WKT string.
    if not isinstance(target_crs, (str, int)):
        raise ValueError(f"Target CRS must be a string or int, got {type(target_crs)}")
    if isinstance(target_crs, str) and not target_crs.strip():
        raise ValueError("Target CRS cannot be an empty string")

    rasterio = _require_rasterio()
    pyproj = _require_pyproj()

    from rasterio.enums import Resampling  # type: ignore[import-not-found]
    from rasterio.warp import calculate_default_transform, reproject  # type: ignore[import-not-found]

    if not source_path.exists():
        raise FileNotFoundError(f"Source raster not found: {source_path}")

    # Validate target CRS — must be explicitly supplied, never assumed.
    try:
        target_crs_obj = pyproj.CRS.from_user_input(target_crs)
    except Exception as exc:
        raise ValueError(f"Invalid target CRS '{target_crs}': {exc}") from exc
    # CRS.from_user_input raises on invalid input, so reaching here means valid

    # Validate resampling method.
    resampling_method = {
        "nearest": Resampling.nearest,
        "bilinear": Resampling.bilinear,
        "cubic": Resampling.cubic,
        "average": Resampling.average,
    }[resampling]

    # Open source and read its CRS — never assume one.
    with rasterio.open(source_path) as src:
        source_crs_obj = src.crs
        if source_crs_obj is None:
            raise ValueError(
                f"Source raster '{source_path.name}' has no CRS defined. "
                "A source CRS must be identified before reprojection."
            )

        source_crs_str = str(source_crs_obj)
        source_nodata = src.nodata
        source_width = src.width
        source_height = src.height
        source_transform = src.transform

        # Calculate default transform for the target CRS.
        transform, width, height = calculate_default_transform(
            source_crs_obj,
            target_crs_obj,
            source_width,
            source_height,
            *src.bounds,
            resolution=(resolution_x, resolution_y)
            if (resolution_x is not None and resolution_y is not None)
            else None,
        )

        # Determine output path.
        if output_path is None:
            output_path = (
                DATA_PROCESSED_DIR
                / f"{source_path.stem}_reprojected{source_path.suffix}"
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
            crs=target_crs_obj,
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
                "Reprojected output band estimate is %.1f MiB (%dx%d); "
                "using GDAL warp_mem_limit=%d MiB to bound working memory.",
                est_bytes / (1024 * 1024),
                width,
                height,
                DEFAULT_WARP_MEM_LIMIT_MB,
            )

        # Reproject band by band through Rasterio's GDAL-backed warper.
        with rasterio.open(output_path, "w", **profile) as dst:
            for band in range(1, src.count + 1):
                reproject(
                    source=rasterio.band(src, band),
                    destination=rasterio.band(dst, band),
                    src_transform=source_transform,
                    src_crs=source_crs_obj,
                    dst_transform=transform,
                    dst_crs=target_crs_obj,
                    resampling=resampling_method,
                    src_nodata=source_nodata,
                    dst_nodata=source_nodata,
                    warp_mem_limit=DEFAULT_WARP_MEM_LIMIT_MB,
                )

    # Compute output checksum.
    output_checksum = _sha256(output_path)
    source_checksum = _sha256(source_path)

    processing_timestamp = _now_iso()
    versions = software_versions(rasterio_module=rasterio, pyproj_module=pyproj)
    output_transform = affine_to_tuple(transform)
    output_resolution_x = abs(float(transform.a))
    output_resolution_y = abs(float(transform.e))
    nodata_value = float(source_nodata) if source_nodata is not None else None
    vertical_note = "none (horizontal CRS reprojection only)"

    # Build reprojection record for the preprocessing log.
    from damsafe.preprocessing.crs import make_reprojection_record

    target_crs_str = crs_identifier(target_crs_obj)
    record = make_reprojection_record(
        source_crs=source_crs_str,
        target_crs=target_crs_str,
        transformation_method="rasterio.warp.reproject",
        input_file=str(source_path),
        output_file=str(output_path),
        operation="reproject",
        input_checksum=source_checksum,
        output_checksum=output_checksum,
        resampling=resampling,
        output_resolution_x=output_resolution_x,
        output_resolution_y=output_resolution_y,
        output_transform=output_transform,
        nodata_value=nodata_value,
        processing_timestamp=processing_timestamp,
        software_versions=versions,
        vertical_datum_transformation=vertical_note,
    )

    result = ReprojectionResult(
        output_path=output_path,
        source_crs=source_crs_str,
        target_crs=target_crs_str,
        transformation_method="rasterio.warp.reproject",
        input_file=source_path,
        output_width=width,
        output_height=height,
        output_resolution_x=output_resolution_x,
        output_resolution_y=output_resolution_y,
        nodata_value=nodata_value,
        processing_timestamp=processing_timestamp,
        source_checksum=source_checksum,
        output_checksum=output_checksum,
        record=record,
        operation="reproject",
        resampling=resampling,
        requested_resolution_x=resolution_x,
        requested_resolution_y=resolution_y,
        output_transform=output_transform,
        software_versions=versions,
        vertical_datum_transformation=vertical_note,
    )

    logger.info(
        "Reprojected %s from %s to %s -> %s",
        source_path.name,
        source_crs_str,
        target_crs_obj,
        output_path,
    )
    return result


__all__ = [
    "ReprojectionResult",
    "RasterProcessingUnavailableError",
    "reproject_raster",
]
