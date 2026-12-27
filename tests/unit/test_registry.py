"""Tests for the DatasetRegistry: registration, listing, lookup,
duplicate detection, missing-file handling, and manifest I/O."""

from __future__ import annotations

from pathlib import Path

import pytest

from damsafe.core.constants import (
    PROVENANCE_ESTIMATED,
    PROVENANCE_INTERPOLATED,
    PROVENANCE_SURVEYED,
)
from damsafe.data.metadata import DatasetMetadata
from damsafe.data.registry import DatasetRegistry


@pytest.fixture
def tmp_registry(tmp_path: Path) -> DatasetRegistry:
    """Return a DatasetRegistry using a temporary metadata directory."""
    return DatasetRegistry(metadata_dir=tmp_path / "metadata")


@pytest.fixture
def sample_file(tmp_path: Path) -> Path:
    """Create a sample dataset file in a temporary raw directory."""
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    f = raw_dir / "sample_dem.tif"
    f.write_bytes(b"synthetic dem content for testing")
    return f


def test_register_creates_metadata(tmp_registry: DatasetRegistry, sample_file: Path) -> None:
    """Registering a file creates a DatasetMetadata record."""
    meta = tmp_registry.register(
        file_path=sample_file,
        data_category="dem",
        provenance=PROVENANCE_ESTIMATED,
    )
    assert meta.dataset_id != ""
    assert meta.dataset_name == sample_file.name
    assert meta.data_category == "dem"
    assert meta.provenance == PROVENANCE_ESTIMATED
    assert meta.sha256_checksum != ""
    assert meta.file_size_bytes > 0
    assert meta.original_filename == sample_file.name


def test_register_preserves_raw_file(tmp_registry: DatasetRegistry, sample_file: Path) -> None:
    """Registration does not modify the raw source file."""
    original_bytes = sample_file.read_bytes()
    tmp_registry.register(
        file_path=sample_file,
        data_category="dem",
        provenance=PROVENANCE_ESTIMATED,
    )
    assert sample_file.read_bytes() == original_bytes


def test_register_duplicate_checksum_returns_existing(
    tmp_registry: DatasetRegistry, sample_file: Path
) -> None:
    """Duplicate files (same checksum) return the existing registration."""
    meta1 = tmp_registry.register(
        file_path=sample_file,
        data_category="dem",
        provenance=PROVENANCE_ESTIMATED,
    )
    meta2 = tmp_registry.register(
        file_path=sample_file,
        data_category="dem",
        provenance=PROVENANCE_ESTIMATED,
    )
    assert meta1.dataset_id == meta2.dataset_id


def test_register_missing_file_raises(tmp_registry: DatasetRegistry) -> None:
    """Registering a missing file raises FileNotFoundError."""
    missing = tmp_registry.metadata_dir / "nonexistent.tif"
    with pytest.raises(FileNotFoundError):
        tmp_registry.register(
            file_path=missing,
            data_category="dem",
            provenance=PROVENANCE_ESTIMATED,
        )


def test_register_invalid_provenance_raises(
    tmp_registry: DatasetRegistry, sample_file: Path
) -> None:
    """Invalid provenance raises ValueError."""
    with pytest.raises(ValueError, match="Invalid provenance"):
        tmp_registry.register(
            file_path=sample_file,
            data_category="dem",
            provenance="fabricated",
        )


def test_register_invalid_data_category_raises(
    tmp_registry: DatasetRegistry, sample_file: Path
) -> None:
    """Invalid data category raises ValueError."""
    with pytest.raises(ValueError, match="Invalid data category"):
        tmp_registry.register(
            file_path=sample_file,
            data_category="not_a_category",
            provenance=PROVENANCE_ESTIMATED,
        )


def test_list_datasets_empty(tmp_registry: DatasetRegistry) -> None:
    """Listing datasets on an empty registry returns an empty list."""
    assert tmp_registry.list_datasets() == []


def test_list_datasets_sorted_by_timestamp(
    tmp_registry: DatasetRegistry, sample_file: Path
) -> None:
    """List datasets returns them sorted by registration timestamp."""
    tmp_registry.register(
        file_path=sample_file,
        data_category="dem",
        provenance=PROVENANCE_ESTIMATED,
    )
    # Create a second file
    file2 = sample_file.parent / "sample2.tif"
    file2.write_bytes(b"second synthetic file")
    tmp_registry.register(
        file_path=file2,
        data_category="satellite",
        provenance=PROVENANCE_INTERPOLATED,
    )
    datasets = tmp_registry.list_datasets()
    assert len(datasets) == 2
    assert datasets[0].registration_timestamp <= datasets[1].registration_timestamp


def test_get_dataset_found(tmp_registry: DatasetRegistry, sample_file: Path) -> None:
    """get_dataset returns the metadata for a known ID."""
    meta = tmp_registry.register(
        file_path=sample_file,
        data_category="dem",
        provenance=PROVENANCE_ESTIMATED,
    )
    found = tmp_registry.get_dataset(meta.dataset_id)
    assert found is not None
    assert found.dataset_id == meta.dataset_id


def test_get_dataset_not_found(tmp_registry: DatasetRegistry) -> None:
    """get_dataset returns None for unknown IDs."""
    assert tmp_registry.get_dataset("unknown-id") is None


def test_find_by_checksum(tmp_registry: DatasetRegistry, sample_file: Path) -> None:
    """find_by_checksum locates a dataset by its SHA-256."""
    meta = tmp_registry.register(
        file_path=sample_file,
        data_category="dem",
        provenance=PROVENANCE_ESTIMATED,
    )
    found = tmp_registry.find_by_checksum(meta.sha256_checksum)
    assert found is not None
    assert found.dataset_id == meta.dataset_id


def test_find_by_checksum_not_found(tmp_registry: DatasetRegistry) -> None:
    """find_by_checksum returns None for unknown checksums."""
    assert tmp_registry.find_by_checksum("a" * 64) is None


def test_remove_dataset(tmp_registry: DatasetRegistry, sample_file: Path) -> None:
    """remove_dataset removes the registration and manifest file."""
    meta = tmp_registry.register(
        file_path=sample_file,
        data_category="dem",
        provenance=PROVENANCE_ESTIMATED,
    )
    assert tmp_registry.remove_dataset(meta.dataset_id) is True
    assert tmp_registry.get_dataset(meta.dataset_id) is None
    assert tmp_registry.remove_dataset(meta.dataset_id) is False


def test_manifest_json_roundtrip(tmp_registry: DatasetRegistry, sample_file: Path) -> None:
    """Registered metadata can be read back from JSON manifest."""
    meta = tmp_registry.register(
        file_path=sample_file,
        data_category="dem",
        provenance=PROVENANCE_SURVEYED,
        original_source="Test Agency",
        horizontal_crs="EPSG:32643",
    )
    # Read the manifest file directly
    manifest_path = tmp_registry.metadata_dir / f"{meta.dataset_id}.json"
    assert manifest_path.exists()
    restored = DatasetMetadata.from_json(manifest_path.read_text())
    assert restored.dataset_id == meta.dataset_id
    assert restored.provenance == PROVENANCE_SURVEYED
    assert restored.horizontal_crs == "EPSG:32643"


def test_registry_loads_existing_manifests(
    tmp_path: Path, sample_file: Path
) -> None:
    """A new registry loads manifests created by a previous registry."""
    metadata_dir = tmp_path / "metadata"
    reg1 = DatasetRegistry(metadata_dir=metadata_dir)
    meta = reg1.register(
        file_path=sample_file,
        data_category="dem",
        provenance=PROVENANCE_ESTIMATED,
    )

    reg2 = DatasetRegistry(metadata_dir=metadata_dir)
    found = reg2.get_dataset(meta.dataset_id)
    assert found is not None
    assert found.dataset_id == meta.dataset_id


def test_all_provenance_tags_registerable(
    tmp_registry: DatasetRegistry, sample_file: Path
) -> None:
    """All three provenance tags can be registered."""
    file2 = sample_file.parent / "file2.tif"
    file2.write_bytes(b"second file content")
    file3 = sample_file.parent / "file3.tif"
    file3.write_bytes(b"third file content")

    tmp_registry.register(file_path=sample_file, data_category="dem", provenance=PROVENANCE_SURVEYED)
    tmp_registry.register(file_path=file2, data_category="bathymetry", provenance=PROVENANCE_ESTIMATED)
    tmp_registry.register(file_path=file3, data_category="cross_section", provenance=PROVENANCE_INTERPOLATED)

    datasets = tmp_registry.list_datasets()
    provenances = {d.provenance for d in datasets}
    assert provenances == {PROVENANCE_SURVEYED, PROVENANCE_ESTIMATED, PROVENANCE_INTERPOLATED}


def test_tmp_registry_does_not_modify_project_registry(
    tmp_registry: DatasetRegistry, sample_file: Path
) -> None:
    """Registering in a temporary registry never modifies data/metadata/."""
    from damsafe.core.paths import DATA_METADATA_DIR
    from damsafe.data.registry import MANIFEST_FILE_NAME

    project_index = DATA_METADATA_DIR / MANIFEST_FILE_NAME
    before_bytes = project_index.read_bytes() if project_index.exists() else None

    tmp_registry.register(
        file_path=sample_file,
        data_category="dem",
        provenance=PROVENANCE_ESTIMATED,
    )

    after_bytes = project_index.read_bytes() if project_index.exists() else None
    assert after_bytes == before_bytes
    assert tmp_registry.metadata_dir.resolve() != DATA_METADATA_DIR.resolve()


def test_cli_data_register_uses_isolated_registry(
    tmp_path: Path, sample_file: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    """CLI data register writes only to the configured metadata directory."""
    from damsafe import cli
    from damsafe.core.paths import DATA_METADATA_DIR
    from damsafe.data.registry import MANIFEST_FILE_NAME

    isolated_meta = tmp_path / "isolated_metadata"
    project_index = DATA_METADATA_DIR / MANIFEST_FILE_NAME
    before_bytes = project_index.read_bytes() if project_index.exists() else None

    def _isolated_registry() -> DatasetRegistry:
        return DatasetRegistry(metadata_dir=isolated_meta)

    monkeypatch.setattr(cli, "DatasetRegistry", _isolated_registry)

    exit_code = cli.main(
        [
            "data",
            "register",
            str(sample_file),
            "--data-type",
            "dem",
            "--provenance",
            "estimated",
            "--name",
            "Isolated CLI Test DEM",
        ]
    )
    assert exit_code == 0
    captured = capsys.readouterr()
    assert "Isolated CLI Test DEM" in captured.out
    assert (isolated_meta / MANIFEST_FILE_NAME).exists()

    after_bytes = project_index.read_bytes() if project_index.exists() else None
    assert after_bytes == before_bytes
