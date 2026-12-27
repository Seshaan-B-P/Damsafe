"""DEM / GeoTIFF inspection for DamSafe data ingestion.

Provides optional GeoTIFF metadata inspection through Rasterio.
If Rasterio is not installed, inspection functions raise a clear
error rather than fabricating metadata.

Windowed / block-based processing is used for elevation statistics
to avoid loading large rasters entirely into RAM.
"""

from __future__ import annotations

import importlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from damsafe.core.logging import get_logger

logger = get_logger(__name__)


class RasterioUnavailableError(RuntimeError):
    """Raised when Rasterio is required but not installed."""

    def __init__(self) -> None:
        super().__init__(
            "Rasterio is not installed.  Install damsafe[gis] to enable "
            "GeoTIFF inspection.  No metadata will be fabricated."
        )


@dataclass(frozen=True)
class GeoTIFFMetadata:
    """Metadata extracted from a GeoTIFF file.

    All fields are optional; None means the information was not
    available in the file or Rasterio was not installed.
    """

    width: int | None = None
    height: int | None = None
    band_count: int | None = None
    crs: str | None = None
    transform: list[float] | None = None
    pixel_resolution_x: float | None = None
    pixel_resolution_y: float | None = None
    bounds_minx: float | None = None
    bounds_miny: float | None = None
    bounds_maxx: float | None = None
    bounds_maxy: float | None = None
    nodata_value: float | None = None
    data_type: str | None = None
    compression: str | None = None
    elevation_min: float | None = None
    elevation_max: float | None = None
    elevation_mean: float | None = None
    elevation_count: int | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-compatible dict."""
        bounds: dict[str, float] | None = None
        if any(
            v is not None
            for v in (self.bounds_minx, self.bounds_miny, self.bounds_maxx, self.bounds_maxy)
        ):
            bounds = {
                "minx": self.bounds_minx,
                "miny": self.bounds_miny,
                "maxx": self.bounds_maxx,
                "maxy": self.bounds_maxy,
            }
        return {
            "width": self.width,
            "height": self.height,
            "band_count": self.band_count,
            "crs": self.crs,
            "transform": self.transform,
            "pixel_resolution_x": self.pixel_resolution_x,
            "pixel_resolution_y": self.pixel_resolution_y,
            "bounds": bounds,
            "nodata_value": self.nodata_value,
            "data_type": self.data_type,
            "compression": self.compression,
            "elevation_statistics": {
                "min": self.elevation_min,
                "max": self.elevation_max,
                "mean": self.elevation_mean,
                "count": self.elevation_count,
            },
        }


def _require_rasterio() -> Any:
    """Import Rasterio or raise :class:`RasterioUnavailableError`."""
    try:
        return importlib.import_module("rasterio")
    except ImportError:
        raise RasterioUnavailableError()


def inspect_geotiff(file_path: Path) -> GeoTIFFMetadata:
    """Inspect a GeoTIFF file and return its metadata.

    Uses Rasterio if available.  Raises
    :class:`RasterioUnavailableError` if Rasterio is not installed.

    Args:
        file_path: Path to the GeoTIFF file.

    Returns:
        A :class:`GeoTIFFMetadata` instance.

    Raises:
        FileNotFoundError: If the file does not exist.
        RasterioUnavailableError: If Rasterio is not installed.
    """
    if not file_path.exists():
        raise FileNotFoundError(f"GeoTIFF file not found: {file_path}")

    rasterio = _require_rasterio()

    with rasterio.open(file_path) as src:
        transform = src.transform
        bounds = src.bounds
        nodata = src.nodata

        return GeoTIFFMetadata(
            width=src.width,
            height=src.height,
            band_count=src.count,
            crs=str(src.crs) if src.crs else None,
            transform=list(transform) if transform else None,
            pixel_resolution_x=src.res[0] if src.res else None,
            pixel_resolution_y=src.res[1] if src.res else None,
            bounds_minx=bounds.left,
            bounds_miny=bounds.bottom,
            bounds_maxx=bounds.right,
            bounds_maxy=bounds.top,
            nodata_value=float(nodata) if nodata is not None else None,
            data_type=str(src.dtypes[0]) if src.dtypes else None,
            compression=str(src.compression),
        )


def compute_elevation_statistics(
    file_path: Path,
    block_size: int = 512,
) -> dict[str, Any]:
    """Compute elevation statistics using windowed block-based processing.

    Reads the raster in blocks to avoid loading the entire file into RAM
    and computes exact single-pass variance using Chan's parallel Welford
    update.  Non-finite values (NaN/Inf) are always excluded alongside the
    declared NoData value so statistics are never poisoned.

    Requires Rasterio (and NumPy, which is a Rasterio dependency).

    Args:
        file_path: Path to the GeoTIFF file.
        block_size: Block size in pixels for windowed reading (must be > 0).

    Returns:
        A dict with ``min``, ``max``, ``mean``, ``std``, ``count``,
        ``nodata_count``, ``total_pixels``, and ``valid_fraction``.

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If *block_size* is not positive.
        RasterioUnavailableError: If Rasterio is not installed.
    """
    if block_size <= 0:
        raise ValueError(f"block_size must be positive: got {block_size}")
    if not file_path.exists():
        raise FileNotFoundError(f"GeoTIFF file not found: {file_path}")

    rasterio = _require_rasterio()
    import numpy as np  # type: ignore[import-not-found]
    from rasterio.windows import Window  # type: ignore[import-not-found]

    total_count = 0
    total_nodata = 0
    mean_acc = 0.0
    m2_acc = 0.0
    min_val: float | None = None
    max_val: float | None = None

    with rasterio.open(file_path) as src:
        band_index = 1
        nodata = src.nodata
        total_pixels = int(src.width) * int(src.height)

        for row in range(0, src.height, block_size):
            for col in range(0, src.width, block_size):
                window = Window(
                    col,
                    row,
                    min(block_size, src.width - col),
                    min(block_size, src.height - row),
                )
                data = src.read(band_index, window=window)
                data_f64 = data.astype(np.float64, copy=False)

                valid_mask = np.isfinite(data_f64)
                if nodata is not None and np.isfinite(float(nodata)):
                    valid_mask &= data_f64 != float(nodata)

                block_total = int(data_f64.size)
                valid_vals = data_f64[valid_mask]
                block_count = int(valid_vals.size)
                total_nodata += block_total - block_count

                if block_count > 0:
                    block_min = float(valid_vals.min())
                    block_max = float(valid_vals.max())
                    if min_val is None or block_min < min_val:
                        min_val = block_min
                    if max_val is None or block_max > max_val:
                        max_val = block_max

                    block_mean = float(valid_vals.mean())
                    block_m2 = float(np.sum((valid_vals - block_mean) ** 2))

                    # Chan's parallel Welford merge for single-pass stability.
                    if total_count == 0:
                        total_count = block_count
                        mean_acc = block_mean
                        m2_acc = block_m2
                    else:
                        new_count = total_count + block_count
                        delta = block_mean - mean_acc
                        mean_acc += delta * (block_count / new_count)
                        m2_acc += (
                            block_m2
                            + (delta * delta) * (total_count * block_count / new_count)
                        )
                        total_count = new_count

    mean_val = mean_acc if total_count > 0 else None
    std_val = float(np.sqrt(max(0.0, m2_acc / total_count))) if total_count > 0 else None
    valid_fraction = (total_count / total_pixels) if total_pixels > 0 else None

    return {
        "min": min_val,
        "max": max_val,
        "mean": mean_val,
        "std": std_val,
        "count": total_count,
        "nodata_count": total_nodata,
        "total_pixels": total_pixels,
        "valid_fraction": valid_fraction,
    }


def inspect_dem(file_path: Path, compute_stats: bool = False) -> dict[str, Any]:
    """Inspect a DEM file and return a combined metadata dict.

    Args:
        file_path: Path to the DEM file.
        compute_stats: Whether to compute elevation statistics
            (requires Rasterio; uses windowed processing).

    Returns:
        A dict with GeoTIFF metadata and optionally elevation statistics.
    """
    tiff_meta = inspect_geotiff(file_path)
    result: dict[str, Any] = tiff_meta.to_dict()

    if compute_stats:
        try:
            result["elevation_statistics"] = compute_elevation_statistics(file_path)
        except RasterioUnavailableError:
            result["elevation_statistics"] = {
                "error": "Rasterio not installed; elevation statistics unavailable",
            }

    return result
