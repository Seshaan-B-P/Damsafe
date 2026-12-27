"""Dataset metadata models for DamSafe data ingestion.

Defines structured data models for dataset registration metadata,
including provenance classification, verification status, and
manifest serialization.  All fields are explicitly typed; no values
are assumed or fabricated.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from damsafe.core.constants import (
    PROVENANCE_ESTIMATED,
    is_valid_provenance,
)

VALID_DATA_CATEGORIES: frozenset[str] = frozenset({
    "dem",
    "bathymetry",
    "cross_section",
    "dam_geometry",
    "land_use",
    "satellite",
})

VALID_VERIFICATION_STATUSES: frozenset[str] = frozenset({
    "unverified",
    "partially_verified",
    "verified",
})

# JSON Schema for dataset metadata manifests (draft-07 compatible).
# This schema documents the structure of metadata manifests stored in
# data/metadata/.  Validation is performed manually by
# validate_metadata_against_schema() to avoid requiring the jsonschema
# package.
METADATA_SCHEMA: dict[str, Any] = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "DamSafe Dataset Metadata",
    "type": "object",
    "required": [
        "dataset_id",
        "dataset_name",
        "data_category",
        "original_filename",
        "registration_timestamp",
        "file_format",
        "file_size_bytes",
        "sha256_checksum",
        "provenance",
        "verification_status",
    ],
    "properties": {
        "dataset_id": {"type": "string"},
        "dataset_name": {"type": "string"},
        "data_category": {
            "type": "string",
            "enum": sorted(VALID_DATA_CATEGORIES),
        },
        "original_filename": {"type": "string"},
        "original_source": {"type": ["string", "null"]},
        "source_url": {"type": ["string", "null"]},
        "acquisition_date": {"type": ["string", "null"]},
        "registration_timestamp": {"type": "string"},
        "file_format": {"type": "string"},
        "file_size_bytes": {"type": "integer", "minimum": 0},
        "sha256_checksum": {
            "type": "string",
            "pattern": "^[a-f0-9]{64}$",
        },
        "horizontal_crs": {"type": ["string", "null"]},
        "vertical_datum": {"type": ["string", "null"]},
        "spatial_resolution_m": {
            "type": ["number", "null"],
            "minimum": 0,
        },
        "spatial_bounds": {"type": ["object", "null"]},
        "measurement_units": {"type": ["string", "null"]},
        "provenance": {
            "type": "string",
            "enum": sorted(["surveyed", "estimated", "interpolated"]),
        },
        "verification_status": {
            "type": "string",
            "enum": ["unverified", "partially_verified", "verified"],
        },
        "processing_history": {"type": "array"},
    },
    "additionalProperties": False,
}

_SHA256_RE = re.compile(r"^[a-f0-9]{64}$")


def _now_iso() -> str:
    """Return current UTC timestamp in ISO 8601 format."""
    return datetime.datetime.now(datetime.UTC).isoformat()


def _is_valid_sha256(checksum: str) -> bool:
    """Return True if *checksum* is a valid 64-character hex SHA-256 digest."""
    return bool(_SHA256_RE.match(checksum))


def calculate_sha256(file_path: Path) -> str:
    """Calculate the SHA-256 checksum of a file.

    Reads the file in 8 KiB chunks to avoid loading large files
    entirely into memory.

    Args:
        file_path: Path to the file.

    Returns:
        SHA-256 hex digest.

    Raises:
        FileNotFoundError: If the file does not exist.
    """
    if not file_path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


@dataclass(frozen=True)
class DatasetMetadata:
    """Complete metadata record for a registered dataset.

    Attributes:
        dataset_id: Unique identifier (UUID4).
        dataset_name: Human-readable name for the dataset.
        data_category: One of dem, bathymetry, cross_section,
            dam_geometry, land_use, satellite.
        original_filename: Original file name at registration time.
        original_source: Publisher / agency / website (if known).
        source_url: URL or reference to the source (if known).
        acquisition_date: ISO 8601 date when data was acquired (if known).
        registration_timestamp: ISO 8601 timestamp when registered.
        file_format: File format extension (e.g. ".tif", ".asc").
        file_size_bytes: Size of the file in bytes.
        sha256_checksum: SHA-256 hex digest of the file contents.
        horizontal_crs: Horizontal CRS (EPSG code or name, if known).
        vertical_datum: Vertical datum name or ellipsoid (if known).
        spatial_resolution_m: Spatial resolution in metres (if known).
        spatial_bounds: Spatial bounds as {"minx":, "miny":, "maxx":, "maxy":}.
        measurement_units: Units of measurement (e.g. "metres", "feet").
        provenance: One of "surveyed", "estimated", "interpolated".
        verification_status: One of "unverified", "partially_verified", "verified".
        processing_history: List of processing steps applied.
    """

    dataset_id: str
    dataset_name: str
    data_category: str
    original_filename: str
    original_source: str | None = None
    source_url: str | None = None
    acquisition_date: str | None = None
    registration_timestamp: str = field(default_factory=_now_iso)
    file_format: str = ""
    file_size_bytes: int = 0
    sha256_checksum: str = ""
    horizontal_crs: str | None = None
    vertical_datum: str | None = None
    spatial_resolution_m: float | None = None
    spatial_bounds: dict[str, float] | None = None
    measurement_units: str | None = None
    provenance: str = PROVENANCE_ESTIMATED
    verification_status: str = "unverified"
    processing_history: list[dict[str, Any]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not is_valid_provenance(self.provenance):
            raise ValueError(
                f"Invalid provenance '{self.provenance}'. "
                "Must be one of: surveyed, estimated, interpolated"
            )
        if self.data_category not in VALID_DATA_CATEGORIES:
            raise ValueError(
                f"Invalid data category '{self.data_category}'. "
                f"Must be one of: {sorted(VALID_DATA_CATEGORIES)}"
            )
        if self.verification_status not in VALID_VERIFICATION_STATUSES:
            raise ValueError(
                f"Invalid verification status '{self.verification_status}'. "
                f"Must be one of: {sorted(VALID_VERIFICATION_STATUSES)}"
            )
        if self.sha256_checksum and not _is_valid_sha256(self.sha256_checksum):
            raise ValueError(f"Invalid SHA-256 checksum: {self.sha256_checksum}")

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a JSON-compatible dict."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DatasetMetadata:
        """Deserialize from a JSON-compatible dict."""
        return cls(**data)

    def to_json(self, indent: int = 2) -> str:
        """Serialize to a JSON string."""
        return json.dumps(self.to_dict(), indent=indent)

    @classmethod
    def from_json(cls, text: str) -> DatasetMetadata:
        """Deserialize from a JSON string."""
        return cls.from_dict(json.loads(text))


def validate_metadata_against_schema(metadata: DatasetMetadata) -> list[str]:
    """Validate a DatasetMetadata instance against METADATA_SCHEMA.

    Performs manual validation without requiring the jsonschema package.

    Args:
        metadata: The metadata instance to validate.

    Returns:
        A list of human-readable issue descriptions.  Empty means valid.
    """
    issues: list[str] = []
    data = metadata.to_dict()

    # Check required fields are present, non-null, and non-empty.
    for field_name in METADATA_SCHEMA["required"]:
        value = data.get(field_name)
        if value is None or value == "":
            issues.append(f"Required field missing or empty: {field_name}")

    # Check enum fields.
    if data.get("provenance") not in ("surveyed", "estimated", "interpolated"):
        issues.append(f"Invalid provenance: {data.get('provenance')}")
    if data.get("verification_status") not in (
        "unverified",
        "partially_verified",
        "verified",
    ):
        issues.append(f"Invalid verification status: {data.get('verification_status')}")
    if data.get("data_category") not in sorted(VALID_DATA_CATEGORIES):
        issues.append(f"Invalid data category: {data.get('data_category')}")

    # Check SHA-256 format.
    checksum = data.get("sha256_checksum", "")
    if checksum and not _is_valid_sha256(checksum):
        issues.append(f"Invalid SHA-256 checksum format: {checksum}")

    # Check spatial_bounds structure if present.
    bounds = data.get("spatial_bounds")
    if bounds is not None:
        for key in ("minx", "miny", "maxx", "maxy"):
            if key not in bounds:
                issues.append(f"spatial_bounds missing key: {key}")

    return issues
