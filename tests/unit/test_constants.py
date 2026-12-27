"""Tests for scientific constants."""

from __future__ import annotations

from damsafe.core.constants import (
    DEFAULT_CRS_EPSG,
    GRAVITY,
    PROVENANCE_ESTIMATED,
    PROVENANCE_INTERPOLATED,
    PROVENANCE_SURVEYED,
    VALID_PROVENANCE_TAGS,
    WATER_DENSITY,
    is_valid_provenance,
)


def test_gravity_value() -> None:
    """Standard gravity is 9.80665 m/s^2."""
    assert GRAVITY == 9.80665


def test_water_density() -> None:
    """Water density is 1000 kg/m^3."""
    assert WATER_DENSITY == 1000.0


def test_default_crs_epsg() -> None:
    """Default CRS candidate is UTM zone 43N (EPSG:32643)."""
    assert DEFAULT_CRS_EPSG == 32643


def test_provenance_tags() -> None:
    """Valid provenance tags are surveyed, estimated, interpolated."""
    assert PROVENANCE_SURVEYED == "surveyed"
    assert PROVENANCE_ESTIMATED == "estimated"
    assert PROVENANCE_INTERPOLATED == "interpolated"
    assert VALID_PROVENANCE_TAGS == {"surveyed", "estimated", "interpolated"}


def test_is_valid_provenance() -> None:
    """is_valid_provenance accepts valid tags and rejects invalid ones."""
    assert is_valid_provenance("surveyed") is True
    assert is_valid_provenance("estimated") is True
    assert is_valid_provenance("interpolated") is True
    assert is_valid_provenance("fabricated") is False
    assert is_valid_provenance("") is False
