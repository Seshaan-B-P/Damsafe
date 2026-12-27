"""Data ingestion types and validation helpers.

This module defines the data structures used when importing datasets and
validating their format, CRS, and provenance.  It does not perform any
GIS I/O itself — that is delegated to optional GIS dependencies (rasterio,
GDAL, GeoPandas) when available.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from damsafe.core.constants import (
    PROVENANCE_ESTIMATED,
    PROVENANCE_INTERPOLATED,
    PROVENANCE_SURVEYED,
    is_valid_provenance,
)

VALID_EXTENSIONS: frozenset[str] = frozenset({".tif", ".tiff", ".asc", ".shp", ".kml", ".kmz", ".json", ".nc", ".h5"})


@dataclass(frozen=True)
class DatasetRef:
    """A reference to an input dataset.

    Attributes:
        path: Path to the dataset file (in ``data/raw/``).
        data_type: One of ``"dem"``, ``"bathymetry"``, ``"cross_section"``,
            ``"dam_geometry"``, ``"land_use"``, ``"satellite"``.
        provenance: One of ``"surveyed"``, ``"estimated"``,
            ``"interpolated"``.
        horizontal_crs: EPSG code or CRS name (optional until verified).
        vertical_datum: Datum name or ellipsoid (optional until verified).
        source: Publisher / agency / website (optional until verified).
    """

    path: Path
    data_type: str
    provenance: str
    horizontal_crs: str | None = None
    vertical_datum: str | None = None
    source: str | None = None

    def __post_init__(self) -> None:
        if not is_valid_provenance(self.provenance):
            raise ValueError(
                f"Invalid provenance '{self.provenance}'. "
                f"Must be one of: {sorted({PROVENANCE_SURVEYED, PROVENANCE_ESTIMATED, PROVENANCE_INTERPOLATED})}"
            )
        if not self.path.exists():
            raise FileNotFoundError(f"Dataset not found: {self.path}")


def validate_dataset_ref(ref: DatasetRef) -> list[str]:
    """Validate a :class:`DatasetRef` and return a list of issues.

    Args:
        ref: The dataset reference to validate.

    Returns:
        A list of human-readable issue descriptions.  An empty list means
        the reference is valid.
    """
    issues: list[str] = []

    if not ref.path.exists():
        issues.append(f"File does not exist: {ref.path}")
        return issues

    if ref.path.suffix.lower() not in VALID_EXTENSIONS:
        issues.append(
            f"Unsupported extension '{ref.path.suffix}' for {ref.path.name}. "
            f"Supported: {sorted(VALID_EXTENSIONS)}"
        )

    if ref.horizontal_crs is None:
        issues.append(f"Horizontal CRS not verified for {ref.path.name}")

    if ref.vertical_datum is None:
        issues.append(f"Vertical datum not verified for {ref.path.name}")

    if ref.source is None:
        issues.append(f"Source not recorded for {ref.path.name}")

    return issues


def is_dataset_verified(ref: DatasetRef) -> bool:
    """Return ``True`` if the dataset has complete metadata.

    A dataset is considered verified when it exists, has a supported
    extension, and has horizontal CRS, vertical datum, and source recorded.

    Args:
        ref: The dataset reference to check.

    Returns:
        ``True`` if verified, ``False`` otherwise.
    """
    return (
        ref.path.exists()
        and ref.path.suffix.lower() in VALID_EXTENSIONS
        and ref.horizontal_crs is not None
        and ref.vertical_datum is not None
        and ref.source is not None
    )
