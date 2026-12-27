"""Coordinate reference system handling.

Provides CRS identification, validation, and reprojection record
management.  All pyproj-dependent operations are optional — when pyproj
is not installed, clear errors are raised rather than fabricating CRS
information.

Never silently assigns a CRS to a dataset that has none.  Distinguishes
assigning a CRS from transforming coordinates.
"""

from __future__ import annotations

import importlib
from dataclasses import dataclass, field
from typing import Any


class CRSUnavailableError(RuntimeError):
    """Raised when pyproj is required but not installed."""


@dataclass(frozen=True)
class CRSInfo:
    """Information about a coordinate reference system.

    Attributes:
        epsg_code: EPSG code if identifiable, otherwise None.
        crs_wkt: WKT representation of the CRS.
        is_geographic: True if the CRS uses angular units (degrees),
            False if projected (linear units), None if unknown.
        coordinate_units: Unit name (e.g. "degree", "metre"), or None.
        is_valid: True if the CRS definition is valid.
    """

    epsg_code: int | None
    crs_wkt: str | None
    is_geographic: bool | None
    coordinate_units: str | None
    is_valid: bool


@dataclass(frozen=True)
class ReprojectionRecord:
    """A record of a single reprojection step.

    Attributes:
        source_crs: Source CRS (EPSG code or name).
        target_crs: Target CRS (EPSG code or name).
        transformation_method: Method used (e.g. ``"pyproj"``, ``"gdalwarp"``).
        input_file: Path to the input file.
        output_file: Path to the preprocessed output file.
        operation: Name of the processing operation.
        input_checksum: SHA-256 checksum of the input file.
        output_checksum: SHA-256 checksum of the output file.
        resampling: Resampling method used, if applicable.
        output_resolution_x: Output pixel width in target CRS units.
        output_resolution_y: Output pixel height in target CRS units.
        output_transform: Affine transform coefficients
            ``(a, b, c, d, e, f)`` of the output raster.
        nodata_value: NoData value in the output raster.
        processing_timestamp: ISO 8601 timestamp of the operation.
        software_versions: Versions of software used for the operation.
        vertical_datum_transformation: Explicit statement that no
            vertical datum conversion was performed.
    """

    source_crs: str
    target_crs: str
    transformation_method: str
    input_file: str
    output_file: str
    operation: str = "reproject"
    input_checksum: str | None = None
    output_checksum: str | None = None
    resampling: str | None = None
    output_resolution_x: float | None = None
    output_resolution_y: float | None = None
    output_transform: tuple[float, ...] | None = None
    nodata_value: float | None = None
    processing_timestamp: str | None = None
    software_versions: dict[str, str] = field(default_factory=dict)
    vertical_datum_transformation: str = (
        "none (horizontal CRS reprojection only)"
    )


@dataclass(frozen=True)
class CRSComparisonResult:
    """Result of comparing two CRS definitions.

    Attributes:
        crs_a: First CRS identifier.
        crs_b: Second CRS identifier.
        are_equivalent: True if both CRS definitions refer to the same
            coordinate system.
        same_datum: True if both CRS use the same datum.
        notes: Human-readable comparison notes.
    """

    crs_a: str
    crs_b: str
    are_equivalent: bool
    same_datum: bool
    notes: str


def default_crs() -> int:
    """Return the default horizontal CRS candidate.

    Returns:
        EPSG:32643 (UTM zone 43N) — the default candidate for Tamil Nadu.
        Note: Mettur Dam at ~77.7°E lies at the edge of zone 43N; the
        correct zone must be verified per dataset (AGENTS.md §6).
    """
    return 32643


def _require_pyproj() -> Any:
    """Import pyproj or raise :class:`CRSUnavailableError`."""
    try:
        return importlib.import_module("pyproj")
    except ImportError:
        raise CRSUnavailableError(
            "pyproj is not installed.  Install damsafe[gis] to enable "
            "CRS operations.  No CRS information will be fabricated."
        )


def identify_crs(crs_identifier: str | int) -> CRSInfo:
    """Identify and describe a CRS from an EPSG code or WKT string.

    Args:
        crs_identifier: An EPSG code (int or string like "EPSG:4326")
            or a WKT CRS string.

    Returns:
        A :class:`CRSInfo` instance describing the CRS.

    Raises:
        CRSUnavailableError: If pyproj is not installed.
        ValueError: If the CRS identifier is invalid or cannot be parsed.
    """
    pyproj = _require_pyproj()

    try:
        crs = pyproj.CRS.from_user_input(crs_identifier)
    except Exception as exc:  # pyproj raises various exception types
        raise ValueError(f"Invalid CRS identifier '{crs_identifier}': {exc}") from exc

    epsg_code = crs.to_epsg()
    crs_wkt = crs.to_wkt()

    # Determine if geographic (angular units) or projected (linear units).
    is_geographic: bool | None = None
    coordinate_units: str | None = None

    try:
        is_geographic = crs.is_geographic
        # Access unit name via axis_info (pyproj 3.x API)
        axis_info = crs.axis_info
        if axis_info:
            coordinate_units = axis_info[0].unit_name
    except Exception:
        is_geographic = None
        coordinate_units = None

    return CRSInfo(
        epsg_code=epsg_code,
        crs_wkt=crs_wkt,
        is_geographic=is_geographic,
        coordinate_units=coordinate_units,
        is_valid=True,
    )


def validate_crs(crs_identifier: str | int) -> bool:
    """Validate that a CRS identifier is recognized and well-formed.

    Args:
        crs_identifier: An EPSG code or WKT CRS string.

    Returns:
        True if the CRS is valid, False otherwise.

    Raises:
        CRSUnavailableError: If pyproj is not installed.
    """
    pyproj = _require_pyproj()

    try:
        pyproj.CRS.from_user_input(crs_identifier)
    except Exception:
        return False
    return True


def is_geographic_crs(crs_identifier: str | int) -> bool:
    """Return True if the CRS uses angular coordinate units (degrees).

    Args:
        crs_identifier: An EPSG code or WKT CRS string.

    Returns:
        True if the CRS is geographic, False if projected.

    Raises:
        CRSUnavailableError: If pyproj is not installed.
        ValueError: If the CRS identifier is invalid.
    """
    info = identify_crs(crs_identifier)
    if info.is_geographic is None:
        raise ValueError(
            f"Cannot determine geographic/projected status for CRS '{crs_identifier}'"
        )
    return info.is_geographic


def get_coordinate_units(crs_identifier: str | int) -> str | None:
    """Return the coordinate unit name for a CRS.

    Args:
        crs_identifier: An EPSG code or WKT CRS string.

    Returns:
        Unit name (e.g. "degree", "metre"), or None if unknown.

    Raises:
        CRSUnavailableError: If pyproj is not installed.
        ValueError: If the CRS identifier is invalid.
    """
    info = identify_crs(crs_identifier)
    return info.coordinate_units


def detect_missing_crs(crs_wkt: str | None, epsg_code: int | None) -> bool:
    """Return True if a dataset has no identifiable CRS.

    A dataset is considered to have a missing CRS when both the WKT
    representation and the EPSG code are absent or None.  This never
    invents a CRS — it only reports absence.

    Args:
        crs_wkt: WKT CRS string, or None.
        epsg_code: EPSG code, or None.

    Returns:
        True if no CRS information is available.
    """
    return crs_wkt is None and epsg_code is None


def compare_crs(crs_a: str | int, crs_b: str | int) -> CRSComparisonResult:
    """Compare two CRS definitions for equivalence.

    Args:
        crs_a: First CRS identifier.
        crs_b: Second CRS identifier.

    Returns:
        A :class:`CRSComparisonResult` describing the comparison.

    Raises:
        CRSUnavailableError: If pyproj is not installed.
        ValueError: If either CRS identifier is invalid.
    """
    pyproj = _require_pyproj()

    try:
        crs_a_obj = pyproj.CRS.from_user_input(crs_a)
        crs_b_obj = pyproj.CRS.from_user_input(crs_b)
    except Exception as exc:
        raise ValueError(f"Invalid CRS identifier in comparison: {exc}") from exc

    are_equivalent = crs_a_obj.equals(crs_b_obj)

    # Compare datums by examining the datum name / authority.
    same_datum = False
    notes_parts: list[str] = []

    try:
        datum_a = crs_a_obj.datum.name if crs_a_obj.datum else None
        datum_b = crs_b_obj.datum.name if crs_b_obj.datum else None
        if datum_a and datum_b:
            same_datum = datum_a == datum_b
            notes_parts.append(f"Datum A: {datum_a}, Datum B: {datum_b}")
        else:
            notes_parts.append("One or both CRS lack datum information")
    except Exception:
        notes_parts.append("Could not extract datum information")

    if are_equivalent:
        notes_parts.append("CRS definitions are equivalent")
    else:
        notes_parts.append("CRS definitions differ")

    return CRSComparisonResult(
        crs_a=str(crs_a),
        crs_b=str(crs_b),
        are_equivalent=are_equivalent,
        same_datum=same_datum,
        notes="; ".join(notes_parts),
    )


def make_reprojection_record(
    source_crs: str,
    target_crs: str,
    transformation_method: str,
    input_file: str,
    output_file: str,
    *,
    operation: str = "reproject",
    input_checksum: str | None = None,
    output_checksum: str | None = None,
    resampling: str | None = None,
    output_resolution_x: float | None = None,
    output_resolution_y: float | None = None,
    output_transform: tuple[float, ...] | None = None,
    nodata_value: float | None = None,
    processing_timestamp: str | None = None,
    software_versions: dict[str, str] | None = None,
    vertical_datum_transformation: str = (
        "none (horizontal CRS reprojection only)"
    ),
) -> ReprojectionRecord:
    """Create a reprojection metadata record.

    This record documents a reprojection step for the preprocessing log
    (AGENTS.md §6, docs/04-data-management/README.md §6.1).

    Args:
        source_crs: Source CRS identifier.
        target_crs: Target CRS identifier.
        transformation_method: Method used (e.g. "pyproj", "rasterio").
        input_file: Path to the input file.
        output_file: Path to the output file.
        operation: Name of the processing operation.
        input_checksum: SHA-256 checksum of the input file.
        output_checksum: SHA-256 checksum of the output file.
        resampling: Resampling method used, if applicable.
        output_resolution_x: Output pixel width in target CRS units.
        output_resolution_y: Output pixel height in target CRS units.
        output_transform: Output affine transform coefficients.
        nodata_value: NoData value in the output raster.
        processing_timestamp: ISO 8601 timestamp of the operation.
        software_versions: Versions of software used.
        vertical_datum_transformation: Explicit statement that no
            vertical datum conversion was performed.

    Returns:
        A :class:`ReprojectionRecord` instance.
    """
    return ReprojectionRecord(
        source_crs=source_crs,
        target_crs=target_crs,
        transformation_method=transformation_method,
        input_file=input_file,
        output_file=output_file,
        operation=operation,
        input_checksum=input_checksum,
        output_checksum=output_checksum,
        resampling=resampling,
        output_resolution_x=output_resolution_x,
        output_resolution_y=output_resolution_y,
        output_transform=output_transform,
        nodata_value=nodata_value,
        processing_timestamp=processing_timestamp,
        software_versions=dict(software_versions) if software_versions else {},
        vertical_datum_transformation=vertical_datum_transformation,
    )


__all__ = [
    "CRSInfo",
    "CRSComparisonResult",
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
]
