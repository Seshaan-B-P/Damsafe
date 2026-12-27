"""DEM clipping for DamSafe GIS preprocessing.

Clips rasters using an explicitly supplied polygon or bounding geometry.
Source raster files are never modified; outputs are written only to
``data/processed/``.

Geometry validation, CRS verification, and optional reprojection are
performed using PyProj (and Shapely when available).  Invalid geometry
is rejected — never silently corrected.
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


class ClippingUnavailableError(RuntimeError):
    """Raised when Rasterio/PyProj are required but not installed."""


@dataclass(frozen=True)
class ClippingResult:
    """Result of a raster clipping operation.

    Attributes:
        output_path: Path to the clipped raster in ``data/processed/``.
        source_crs: Source CRS identifier.
        geometry_crs: Declared CRS of the clipping geometry.
        target_crs: CRS of the output raster.
        input_file: Path to the source raster.
        output_width: Output raster width in pixels.
        output_height: Output raster height in pixels.
        clip_bounds: Clipping bounds as (minx, miny, maxx, maxy) in the
            source raster CRS.
        nodata_value: NoData value preserved from source.
        processing_timestamp: ISO 8601 timestamp of the operation.
        source_checksum: SHA-256 checksum of the source file.
        output_checksum: SHA-256 checksum of the output file.
        operation: Name of the operation.
        requested_bounds: Bounds as supplied by the caller.
        clip_bounds_crs: CRS in which ``clip_bounds`` are expressed.
        geometry_reprojected: True if geometry bounds were transformed
            horizontally to the source raster CRS.
        reproject_geometry_requested: Value of the caller's
            ``reproject_geometry`` flag.
        resampling: Resampling method used when output target CRS differs
            from source CRS, otherwise None.
        output_transform: Output affine transform coefficients.
        software_versions: Versions of software used.
        vertical_datum_transformation: Explicit statement that no
            vertical datum conversion was performed.
    """

    output_path: Path
    source_crs: str
    geometry_crs: str | None
    target_crs: str
    input_file: Path
    output_width: int
    output_height: int
    clip_bounds: tuple[float, float, float, float]
    nodata_value: float | None
    processing_timestamp: str
    source_checksum: str
    output_checksum: str
    operation: str = "clip"
    requested_bounds: tuple[float, float, float, float] | None = None
    clip_bounds_crs: str | None = None
    geometry_reprojected: bool = False
    reproject_geometry_requested: bool = False
    resampling: str | None = None
    output_transform: tuple[float, ...] | None = None
    software_versions: dict[str, str] = field(default_factory=dict)
    vertical_datum_transformation: str = "none (clipping horizontal CRS only)"


@dataclass(frozen=True)
class GeometrySpec:
    """Specification of a clipping geometry.

    Attributes:
        bounds: Bounding box as (minx, miny, maxx, maxy).
        crs: CRS identifier for the geometry, or None if unknown.
        is_valid: True if the geometry is structurally valid.
        notes: Human-readable validation notes.
    """

    bounds: tuple[float, float, float, float]
    crs: str | None
    is_valid: bool
    notes: str


def _require_rasterio() -> Any:
    """Import Rasterio or raise :class:`ClippingUnavailableError`."""
    try:
        return importlib.import_module("rasterio")
    except ImportError:
        raise ClippingUnavailableError(
            "rasterio is not installed.  Install damsafe[gis] to enable "
            "raster clipping.  No clipping will be performed."
        )


def _require_pyproj() -> Any:
    """Import PyProj or raise :class:`ClippingUnavailableError`."""
    try:
        return importlib.import_module("pyproj")
    except ImportError:
        raise ClippingUnavailableError(
            "pyproj is not installed.  Install damsafe[gis] to enable "
            "CRS transformation for clipping geometry."
        )


def _now_iso() -> str:
    """Return current UTC timestamp in ISO 8601 format."""
    return now_iso()


def _sha256(file_path: Path) -> str:
    """Calculate SHA-256 checksum of a file in 8 KiB chunks."""
    return sha256_file(file_path)


def validate_geometry(
    bounds: tuple[float, float, float, float],
    crs: str | None = None,
) -> GeometrySpec:
    """Validate a clipping geometry specification.

    Checks that the bounding box is structurally valid (min < max in both
    dimensions) and optionally validates the CRS identifier.

    Args:
        bounds: Bounding box as (minx, miny, maxx, maxy).
        crs: CRS identifier for the geometry, or None.

    Returns:
        A :class:`GeometrySpec` with validation results.

    Raises:
        ClippingUnavailableError: If pyproj is needed for CRS validation
            but not installed.
    """
    minx, miny, maxx, maxy = bounds

    notes: list[str] = []
    is_valid = True

    if not (minx < maxx):
        is_valid = False
        notes.append(f"minx ({minx}) must be less than maxx ({maxx})")
    if not (miny < maxy):
        is_valid = False
        notes.append(f"miny ({miny}) must be less than maxy ({maxy})")

    if crs is not None:
        try:
            from damsafe.preprocessing.crs import validate_crs

            if not validate_crs(crs):
                is_valid = False
                notes.append(f"CRS '{crs}' is not valid")
        except Exception as exc:  # pyproj not installed
            notes.append(f"Could not validate CRS '{crs}': {exc}")
    else:
        notes.append("No CRS specified for clipping geometry")

    return GeometrySpec(
        bounds=bounds,
        crs=crs,
        is_valid=is_valid,
        notes="; ".join(notes) if notes else "Geometry is valid",
    )


def clip_raster(
    source_path: Path,
    bounds: tuple[float, float, float, float],
    geometry_crs: str | None = None,
    output_path: Path | None = None,
    target_crs: str | int | None = None,
    reproject_geometry: bool = False,
) -> ClippingResult:
    """Clip a raster to the specified bounding geometry.

    Validates the geometry and its declared CRS, checks CRS equivalence,
    and optionally transforms the geometry bounds horizontally to the
    source raster CRS using PyProj.  A geometry CRS is required — no CRS
    is ever assumed for supplied bounds.  If ``target_crs`` differs from
    the source CRS, the clipped window is reprojected horizontally to
    ``target_crs`` (bilinear resampling).  The source raster is never
    modified.  Output is written to ``data/processed/`` unless another
    output path is supplied.

    Args:
        source_path: Path to the source raster file.
        bounds: Clipping bounds as (minx, miny, maxx, maxy) in the
            geometry's declared CRS.
        geometry_crs: Declared CRS identifier for the clipping geometry.
            Required — no CRS is assumed.
        output_path: Path for the clipped output.  If None, a default
            path under ``data/processed/`` is generated.
        target_crs: Target CRS for the output.  If None, the source
            raster's CRS is used.
        reproject_geometry: If True and geometry CRS differs from the
            source raster CRS, transform the geometry bounds using PyProj.

    Returns:
        A :class:`ClippingResult` with full processing provenance.

    Raises:
        FileNotFoundError: If the source file does not exist.
        ClippingUnavailableError: If Rasterio or PyProj are not installed.
        ValueError: If geometry is invalid, geometry CRS is missing,
            CRS mismatch cannot be resolved, geometry does not overlap
            the raster, output would overwrite source, or target CRS is
            invalid.
    """
    # Validate geometry before requiring heavy dependencies, so argument
    # errors are clear even when the dependency is missing.
    geometry = validate_geometry(bounds, geometry_crs)
    if not geometry.is_valid:
        raise ValueError(f"Invalid clipping geometry: {geometry.notes}")
    if geometry_crs is None:
        raise ValueError(
            "geometry_crs is required: clipping bounds must declare their "
            "CRS; no CRS is assumed."
        )

    rasterio = _require_rasterio()
    pyproj = _require_pyproj()

    if not source_path.exists():
        raise FileNotFoundError(f"Source raster not found: {source_path}")

    # Open source raster.
    with rasterio.open(source_path) as src:
        if src.crs is None:
            raise ValueError(
                f"Source raster '{source_path.name}' has no CRS defined. "
                "Clipping requires a known source CRS; no CRS is assumed."
            )
        source_crs_str = str(src.crs)
        try:
            source_crs_obj = pyproj.CRS.from_user_input(src.crs.to_wkt())
        except Exception as exc:
            raise ValueError(
                f"Could not parse source raster CRS '{source_crs_str}': {exc}"
            ) from exc

        source_nodata = src.nodata
        source_transform = src.transform
        source_width = src.width
        source_height = src.height

        # Determine output target CRS (canonical identifier).
        if target_crs is not None:
            try:
                target_crs_obj = pyproj.CRS.from_user_input(target_crs)
            except Exception as exc:
                raise ValueError(
                    f"Target CRS '{target_crs}' is not valid: {exc}"
                ) from exc
        else:
            target_crs_obj = source_crs_obj
        target_crs_str = crs_identifier(target_crs_obj)

        # Parse and compare the declared geometry CRS.
        try:
            geometry_crs_obj = pyproj.CRS.from_user_input(geometry_crs)
        except Exception as exc:
            raise ValueError(
                f"Geometry CRS '{geometry_crs}' is not valid: {exc}"
            ) from exc
        geometry_crs_str = crs_identifier(geometry_crs_obj)

        geometry_reprojected = False
        if geometry_crs_obj.equals(source_crs_obj):
            clip_bounds = (float(bounds[0]), float(bounds[1]),
                           float(bounds[2]), float(bounds[3]))
        elif reproject_geometry:
            try:
                transformer = pyproj.Transformer.from_crs(
                    geometry_crs_obj, source_crs_obj, always_xy=True
                )
                transformed = transformer.transform_bounds(
                    bounds[0], bounds[1], bounds[2], bounds[3],
                    densify_pts=21,
                )
                if not all(
                    value == value and abs(value) != float("inf")
                    for value in transformed
                ):
                    raise ValueError("non-finite transformed bounds")
                clip_bounds = tuple(float(v) for v in transformed)
                if not (clip_bounds[0] < clip_bounds[2]
                        and clip_bounds[1] < clip_bounds[3]):
                    raise ValueError("transformed bounds are not ordered")
                geometry_reprojected = True
            except Exception as exc:
                raise ValueError(
                    f"Failed to reproject geometry from {geometry_crs_str} "
                    f"to {source_crs_str}: {exc}"
                ) from exc
        else:
            raise ValueError(
                f"Geometry CRS ({geometry_crs_str}) does not match "
                f"raster CRS ({source_crs_str}). "
                "Set reproject_geometry=True to transform the geometry, "
                "or supply bounds in the raster's CRS."
            )

        # Use rasterio's windowed read for clipping, intersect with the
        # raster extent, and reject non-overlapping geometry.
        from rasterio.windows import (  # type: ignore[import-not-found]
            Window,
            from_bounds,
        )
        from rasterio.windows import (  # type: ignore[import-not-found]
            bounds as window_bounds,
        )

        window = from_bounds(
            clip_bounds[0],
            clip_bounds[1],
            clip_bounds[2],
            clip_bounds[3],
            transform=source_transform,
        )
        window_int = window.round_offsets().round_lengths()

        raw_left = int(round(window_int.col_off))
        raw_top = int(round(window_int.row_off))
        raw_right = raw_left + int(round(window_int.width))
        raw_bottom = raw_top + int(round(window_int.height))
        left = max(0, raw_left)
        top = max(0, raw_top)
        right = min(source_width, raw_right)
        bottom = min(source_height, raw_bottom)
        if right <= left or bottom <= top:
            raise ValueError(
                "Clipping geometry does not overlap the source raster "
                f"extent (computed bounds: {clip_bounds})."
            )
        window_int = Window(left, top, right - left, bottom - top)

        # Compute window transform/bounds without reading all bands at once.
        out_transform = src.window_transform(window_int)
        out_bounds = window_bounds(window_int, source_transform)

        # If target CRS differs from source CRS, compute output grid before
        # processing band by band.  No vertical datum conversion is done.
        resampling_used: str | None = None
        if target_crs_obj.equals(source_crs_obj):
            final_transform = out_transform
            final_width = int(window_int.width)
            final_height = int(window_int.height)
        else:
            import numpy as np  # type: ignore[import-not-found]
            from rasterio.enums import Resampling  # type: ignore[import-not-found]
            from rasterio.warp import (  # type: ignore[import-not-found]
                calculate_default_transform,
                reproject,
            )

            final_transform, final_width, final_height = calculate_default_transform(
                source_crs_obj,
                target_crs_obj,
                int(window_int.width),
                int(window_int.height),
                *out_bounds,
            )
            resampling_used = "bilinear"

        # Determine output path before allocating band arrays or writing.
        if output_path is None:
            output_path = (
                DATA_PROCESSED_DIR
                / f"{source_path.stem}_clipped{source_path.suffix}"
            )
        output_path = Path(output_path)
        if output_path.resolve() == source_path.resolve():
            raise ValueError(
                "Output path must not overwrite the source raster: "
                f"{source_path}"
            )
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # Warn if a single band buffer would be large on an 8 GB RAM host.
        itemsize = 4
        try:
            import numpy as np  # type: ignore[import-not-found]

            itemsize = np.dtype(src.dtypes[0]).itemsize
        except (ImportError, TypeError, ValueError) as exc:
            logger.debug("Could not determine dtype itemsize for memory check: %s", exc)
        est_bytes = max(
            estimate_band_bytes(int(window_int.width), int(window_int.height), itemsize),
            estimate_band_bytes(final_width, final_height, itemsize),
        )
        if est_bytes >= WARN_ARRAY_BYTES:
            logger.warning(
                "Clipped single-band buffer estimate is %.1f MiB (%dx%d -> %dx%d); "
                "processing band by band with warp_mem_limit=%d MiB.",
                est_bytes / (1024 * 1024),
                int(window_int.width),
                int(window_int.height),
                final_width,
                final_height,
                DEFAULT_WARP_MEM_LIMIT_MB,
            )

        # Build output profile and write clipped raster band by band to avoid
        # holding all bands simultaneously in RAM.
        profile = src.profile.copy()
        profile.update(
            crs=target_crs_obj,
            transform=final_transform,
            width=final_width,
            height=final_height,
            nodata=source_nodata,
        )
        with rasterio.open(output_path, "w", **profile) as dst:
            if resampling_used is None:
                for band_index in range(1, src.count + 1):
                    dst.write(src.read(band_index, window=window_int), band_index)
            else:
                for band_index in range(1, src.count + 1):
                    src_band = src.read(band_index, window=window_int)
                    dst_band = np.empty(
                        (final_height, final_width), dtype=src_band.dtype
                    )
                    reproject(
                        source=src_band,
                        destination=dst_band,
                        src_transform=out_transform,
                        src_crs=source_crs_obj,
                        dst_transform=final_transform,
                        dst_crs=target_crs_obj,
                        src_nodata=source_nodata,
                        dst_nodata=source_nodata,
                        resampling=Resampling.bilinear,
                        warp_mem_limit=DEFAULT_WARP_MEM_LIMIT_MB,
                    )
                    dst.write(dst_band, band_index)

    # Compute checksums.
    output_checksum = _sha256(output_path)
    source_checksum = _sha256(source_path)

    processing_timestamp = _now_iso()
    versions = software_versions(rasterio_module=rasterio, pyproj_module=pyproj)
    nodata_value = float(source_nodata) if source_nodata is not None else None
    vertical_note = "none (clipping horizontal CRS only)"

    result = ClippingResult(
        output_path=output_path,
        source_crs=source_crs_str,
        geometry_crs=geometry_crs_str,
        target_crs=target_crs_str,
        input_file=source_path,
        output_width=int(final_width),
        output_height=int(final_height),
        clip_bounds=clip_bounds,
        nodata_value=nodata_value,
        processing_timestamp=processing_timestamp,
        source_checksum=source_checksum,
        output_checksum=output_checksum,
        operation="clip",
        requested_bounds=(float(bounds[0]), float(bounds[1]),
                          float(bounds[2]), float(bounds[3])),
        clip_bounds_crs=source_crs_str,
        geometry_reprojected=geometry_reprojected,
        reproject_geometry_requested=bool(reproject_geometry),
        resampling=resampling_used,
        output_transform=affine_to_tuple(final_transform),
        software_versions=versions,
        vertical_datum_transformation=vertical_note,
    )

    logger.info(
        "Clipped %s to bounds %s -> %s",
        source_path.name,
        clip_bounds,
        output_path,
    )
    return result


__all__ = [
    "ClippingResult",
    "ClippingUnavailableError",
    "GeometrySpec",
    "clip_raster",
    "validate_geometry",
]
