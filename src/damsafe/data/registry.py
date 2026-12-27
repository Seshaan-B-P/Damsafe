"""Dataset registry for DamSafe data ingestion.

Provides :class:`DatasetRegistry` for registering, listing, and looking up
dataset metadata.  Raw source files are never modified; metadata manifests
are stored in ``data/metadata/`` (AGENTS.md §2.1, §6; docs/04-data-management
§5).
"""

from __future__ import annotations

import datetime
import json
import uuid
from pathlib import Path
from typing import Any

from damsafe.core.logging import get_logger
from damsafe.core.paths import DATA_METADATA_DIR
from damsafe.data.metadata import (
    DatasetMetadata,
    calculate_sha256,
    validate_metadata_against_schema,
)

logger = get_logger(__name__)

MANIFEST_FILE_NAME = "dataset_index.json"


class DatasetRegistry:
    """Registry of dataset metadata manifests.

    Stores one JSON manifest per dataset in ``data/metadata/``, plus a
    consolidated index file.  Raw files in ``data/raw/`` are never
    modified.

    Attributes:
        metadata_dir: Directory for metadata manifests.
    """

    def __init__(self, metadata_dir: Path | None = None) -> None:
        self.metadata_dir = metadata_dir or DATA_METADATA_DIR
        self.metadata_dir.mkdir(parents=True, exist_ok=True)
        self._index: dict[str, DatasetMetadata] = {}
        self._load_existing()

    def _index_path(self) -> Path:
        return self.metadata_dir / MANIFEST_FILE_NAME

    def _manifest_path(self, dataset_id: str) -> Path:
        return self.metadata_dir / f"{dataset_id}.json"

    def _load_existing(self) -> None:
        """Load all existing manifests from the metadata directory."""
        if not self.metadata_dir.exists():
            return
        for manifest_file in self.metadata_dir.glob("*.json"):
            if manifest_file.name == MANIFEST_FILE_NAME:
                continue
            try:
                metadata = DatasetMetadata.from_json(manifest_file.read_text())
                self._index[metadata.dataset_id] = metadata
            except (json.JSONDecodeError, TypeError, ValueError) as exc:
                logger.warning("Skipping invalid manifest %s: %s", manifest_file, exc)

    def _save_manifest(self, metadata: DatasetMetadata) -> None:
        """Write a single dataset manifest to disk."""
        path = self._manifest_path(metadata.dataset_id)
        path.write_text(metadata.to_json(indent=2))
        logger.info("Saved manifest: %s", path)

    def _save_index(self) -> None:
        """Write the consolidated index file."""
        index: dict[str, dict[str, Any]] = {
            did: meta.to_dict() for did, meta in self._index.items()
        }
        self._index_path().write_text(json.dumps(index, indent=2))

    def register(
        self,
        file_path: Path,
        data_category: str,
        provenance: str,
        dataset_name: str | None = None,
        original_source: str | None = None,
        source_url: str | None = None,
        acquisition_date: str | None = None,
        horizontal_crs: str | None = None,
        vertical_datum: str | None = None,
        spatial_resolution_m: float | None = None,
        spatial_bounds: dict[str, float] | None = None,
        measurement_units: str | None = None,
        verification_status: str = "unverified",
    ) -> DatasetMetadata:
        """Register an existing dataset from ``data/raw/``.

        Validates file existence and readability, calculates SHA-256,
        generates a unique dataset ID, and stores metadata in
        ``data/metadata/``.  The original raw file is never modified.

        Duplicate files (same SHA-256 checksum) are detected and the
        existing registration is returned instead of creating a new one.

        Args:
            file_path: Path to the dataset file.
            data_category: One of dem, bathymetry, cross_section,
                dam_geometry, land_use, satellite.
            provenance: One of surveyed, estimated, interpolated.
            dataset_name: Human-readable name (defaults to file name).
            original_source: Publisher / agency / website.
            source_url: URL or reference to the source.
            acquisition_date: ISO 8601 acquisition date.
            horizontal_crs: Horizontal CRS (EPSG code or name).
            vertical_datum: Vertical datum name or ellipsoid.
            spatial_resolution_m: Spatial resolution in metres.
            spatial_bounds: Spatial bounds dict.
            measurement_units: Units of measurement.
            verification_status: Verification status.

        Returns:
            The registered :class:`DatasetMetadata`.

        Raises:
            FileNotFoundError: If the file does not exist.
            ValueError: If provenance or data category is invalid, or
                if metadata validation fails.
        """
        if not file_path.exists():
            raise FileNotFoundError(f"Dataset file not found: {file_path}")
        if not file_path.is_file():
            raise ValueError(f"Not a regular file: {file_path}")

        # Calculate checksum and check for duplicates.
        checksum = calculate_sha256(file_path)
        existing = self.find_by_checksum(checksum)
        if existing is not None:
            logger.info(
                "Duplicate dataset detected (checksum %s): already registered as %s",
                checksum,
                existing.dataset_id,
            )
            return existing

        # Validate provenance.
        from damsafe.core.constants import is_valid_provenance

        if not is_valid_provenance(provenance):
            raise ValueError(
                f"Invalid provenance '{provenance}'. "
                "Must be one of: surveyed, estimated, interpolated"
            )

        dataset_id = str(uuid.uuid4())
        dataset_name = dataset_name or file_path.name
        file_size = file_path.stat().st_size
        file_format = file_path.suffix.lower()
        registration_timestamp = datetime.datetime.now(datetime.UTC).isoformat()

        metadata = DatasetMetadata(
            dataset_id=dataset_id,
            dataset_name=dataset_name,
            data_category=data_category,
            original_filename=file_path.name,
            original_source=original_source,
            source_url=source_url,
            acquisition_date=acquisition_date,
            file_format=file_format,
            file_size_bytes=file_size,
            sha256_checksum=checksum,
            horizontal_crs=horizontal_crs,
            vertical_datum=vertical_datum,
            spatial_resolution_m=spatial_resolution_m,
            spatial_bounds=spatial_bounds,
            measurement_units=measurement_units,
            provenance=provenance,
            verification_status=verification_status,
            processing_history=[
                {
                    "step": "registration",
                    "timestamp": registration_timestamp,
                    "tool": "damsafe data register",
                    "description": f"Registered {file_path.name} from {file_path}",
                }
            ],
        )

        # Validate against schema.
        issues = validate_metadata_against_schema(metadata)
        if issues:
            raise ValueError(f"Metadata validation failed: {'; '.join(issues)}")

        self._index[dataset_id] = metadata
        self._save_manifest(metadata)
        self._save_index()

        logger.info(
            "Registered dataset %s (%s): %s",
            dataset_id,
            data_category,
            file_path,
        )
        return metadata

    def list_datasets(self) -> list[DatasetMetadata]:
        """Return all registered datasets, sorted by registration timestamp."""
        return sorted(
            self._index.values(),
            key=lambda m: m.registration_timestamp,
        )

    def get_dataset(self, dataset_id: str) -> DatasetMetadata | None:
        """Return the metadata for a dataset ID, or None if not found."""
        return self._index.get(dataset_id)

    def find_by_checksum(self, checksum: str) -> DatasetMetadata | None:
        """Return the first dataset with a matching SHA-256 checksum."""
        for metadata in self._index.values():
            if metadata.sha256_checksum == checksum:
                return metadata
        return None

    def find_by_filename(self, filename: str) -> list[DatasetMetadata]:
        """Return all datasets with a matching original filename."""
        return [
            m for m in self._index.values() if m.original_filename == filename
        ]

    def remove_dataset(self, dataset_id: str) -> bool:
        """Remove a dataset registration and its manifest file.

        The raw data file is never deleted.

        Returns:
            True if the dataset was removed, False if not found.
        """
        if dataset_id not in self._index:
            return False
        manifest_path = self._manifest_path(dataset_id)
        if manifest_path.exists():
            manifest_path.unlink()
        del self._index[dataset_id]
        self._save_index()
        logger.info("Removed dataset registration: %s", dataset_id)
        return True
