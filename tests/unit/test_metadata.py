"""Tests for dataset metadata models, provenance classification,
SHA-256 calculation, JSON manifest creation and reading."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from damsafe.core.constants import (
    PROVENANCE_ESTIMATED,
    PROVENANCE_INTERPOLATED,
    PROVENANCE_SURVEYED,
)
from damsafe.data.metadata import (
    METADATA_SCHEMA,
    DatasetMetadata,
    calculate_sha256,
    validate_metadata_against_schema,
)


def test_metadata_creation_minimal() -> None:
    """A DatasetMetadata can be created with required fields only."""
    meta = DatasetMetadata(
        dataset_id="test-id-001",
        dataset_name="Test DEM",
        data_category="dem",
        original_filename="test_dem.tif",
    )
    assert meta.dataset_id == "test-id-001"
    assert meta.dataset_name == "Test DEM"
    assert meta.data_category == "dem"
    assert meta.original_filename == "test_dem.tif"
    assert meta.provenance == PROVENANCE_ESTIMATED
    assert meta.verification_status == "unverified"
    assert meta.sha256_checksum == ""
    assert meta.horizontal_crs is None
    assert meta.vertical_datum is None


def test_metadata_to_dict_and_from_dict() -> None:
    """Round-trip serialization through dict works."""
    meta = DatasetMetadata(
        dataset_id="abc-123",
        dataset_name="Sample DEM",
        data_category="dem",
        original_filename="sample.tif",
        provenance=PROVENANCE_SURVEYED,
        horizontal_crs="EPSG:32643",
        verification_status="partially_verified",
    )
    d = meta.to_dict()
    assert d["dataset_id"] == "abc-123"
    assert d["provenance"] == "surveyed"
    assert d["horizontal_crs"] == "EPSG:32643"

    restored = DatasetMetadata.from_dict(d)
    assert restored.dataset_id == meta.dataset_id
    assert restored.dataset_name == meta.dataset_name
    assert restored.provenance == meta.provenance


def test_metadata_to_json_and_from_json() -> None:
    """Round-trip serialization through JSON works."""
    meta = DatasetMetadata(
        dataset_id="json-test",
        dataset_name="JSON Test",
        data_category="satellite",
        original_filename="sat.img",
        provenance=PROVENANCE_INTERPOLATED,
    )
    text = meta.to_json()
    parsed = json.loads(text)
    assert parsed["dataset_id"] == "json-test"
    assert parsed["provenance"] == "interpolated"

    restored = DatasetMetadata.from_json(text)
    assert restored.dataset_id == meta.dataset_id
    assert restored.provenance == meta.provenance


def test_invalid_provenance_rejected() -> None:
    """Invalid provenance classifications are rejected."""
    with pytest.raises(ValueError, match="Invalid provenance"):
        DatasetMetadata(
            dataset_id="x",
            dataset_name="x",
            data_category="dem",
            original_filename="x.tif",
            provenance="fabricated",
        )


def test_invalid_data_category_rejected() -> None:
    """Invalid data categories are rejected."""
    with pytest.raises(ValueError, match="Invalid data category"):
        DatasetMetadata(
            dataset_id="x",
            dataset_name="x",
            data_category="not_a_category",
            original_filename="x.tif",
        )


def test_invalid_verification_status_rejected() -> None:
    """Invalid verification statuses are rejected."""
    with pytest.raises(ValueError, match="Invalid verification status"):
        DatasetMetadata(
            dataset_id="x",
            dataset_name="x",
            data_category="dem",
            original_filename="x.tif",
            verification_status="fabricated",
        )


def test_invalid_sha256_rejected() -> None:
    """Invalid SHA-256 checksums are rejected."""
    with pytest.raises(ValueError, match="Invalid SHA-256 checksum"):
        DatasetMetadata(
            dataset_id="x",
            dataset_name="x",
            data_category="dem",
            original_filename="x.tif",
            sha256_checksum="not-a-valid-checksum",
        )


def test_valid_provenance_tags() -> None:
    """All three provenance tags are accepted."""
    for tag in ("surveyed", "estimated", "interpolated"):
        meta = DatasetMetadata(
            dataset_id="x",
            dataset_name="x",
            data_category="dem",
            original_filename="x.tif",
            provenance=tag,
        )
        assert meta.provenance == tag


def test_calculate_sha256(tmp_path: Path) -> None:
    """SHA-256 checksum is calculated correctly for a known file."""
    test_file = tmp_path / "test.txt"
    test_file.write_text("hello world")
    expected = hashlib.sha256(b"hello world").hexdigest()
    assert calculate_sha256(test_file) == expected


def test_calculate_sha256_chunked_reading(tmp_path: Path) -> None:
    """SHA-256 handles files larger than the 8 KiB chunk size."""
    test_file = tmp_path / "large.bin"
    # Write 20 KiB to force multiple chunk reads
    content = b"x" * 20 * 1024
    test_file.write_bytes(content)
    expected = hashlib.sha256(content).hexdigest()
    assert calculate_sha256(test_file) == expected


def test_calculate_sha256_missing_file(tmp_path: Path) -> None:
    """SHA-256 raises FileNotFoundError for missing files."""
    missing = tmp_path / "does_not_exist.bin"
    with pytest.raises(FileNotFoundError):
        calculate_sha256(missing)


def test_validate_metadata_against_schema_valid() -> None:
    """Valid metadata passes schema validation with no issues."""
    meta = DatasetMetadata(
        dataset_id="valid-id",
        dataset_name="Valid Dataset",
        data_category="dem",
        original_filename="valid.tif",
        file_format=".tif",
        original_source="Test Agency",
        source_url="https://example.com/data",
        acquisition_date="2026-01-15",
        horizontal_crs="EPSG:32643",
        vertical_datum="EGM96",
        verification_status="verified",
        sha256_checksum="a" * 64,
    )
    issues = validate_metadata_against_schema(meta)
    assert issues == []


def test_validate_metadata_against_schema_missing_required() -> None:
    """Missing required fields are reported as issues."""
    meta = DatasetMetadata(
        dataset_id="",
        dataset_name="",
        data_category="dem",
        original_filename="",
        sha256_checksum="",
    )
    issues = validate_metadata_against_schema(meta)
    assert len(issues) > 0
    assert any("Required field" in i for i in issues)


def test_validate_metadata_against_schema_invalid_provenance() -> None:
    """Invalid provenance is rejected at metadata creation."""
    with pytest.raises(ValueError, match="Invalid provenance"):
        DatasetMetadata(
            dataset_id="x",
            dataset_name="x",
            data_category="dem",
            original_filename="x.tif",
            provenance="fake",
        )


def test_metadata_schema_has_required_fields() -> None:
    """METADATA_SCHEMA documents required fields."""
    required = METADATA_SCHEMA["required"]
    assert "dataset_id" in required
    assert "data_category" in required
    assert "provenance" in required
    assert "sha256_checksum" in required
    assert "verification_status" in required


def test_metadata_schema_enum_values() -> None:
    """METADATA_SCHEMA documents enum values for provenance."""
    provenance_prop = METADATA_SCHEMA["properties"]["provenance"]
    assert provenance_prop["enum"] == ["estimated", "interpolated", "surveyed"]
