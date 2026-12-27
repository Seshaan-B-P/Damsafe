"""Data models, constants, and configuration for scientific data research.

Distinguishes seven scientific provenance classes and routes acquired
artifacts into dedicated ``data/raw/`` subdirectories without ever
overwriting original files.
"""

from __future__ import annotations

import datetime
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from damsafe.core.constants import (
    PROVENANCE_ESTIMATED,
    PROVENANCE_INTERPOLATED,
    PROVENANCE_SURVEYED,
)
from damsafe.core.paths import DATA_METADATA_DIR, DATA_RAW_DIR

#: Scientific provenance categories (strictly enforced).
PROVENANCE_DIRECTLY_OBSERVED: str = "directly_observed"
PROVENANCE_PUBLISHED_SECONDARY: str = "published_secondary"
PROVENANCE_REMOTELY_SENSED: str = "remotely_sensed"
PROVENANCE_HYPOTHETICAL: str = "hypothetical"
PROVENANCE_UNVERIFIED_REFERENCE: str = "unverified_reference"

SCIENTIFIC_PROVENANCE_CLASSES: frozenset[str] = frozenset(
    {
        PROVENANCE_DIRECTLY_OBSERVED,
        PROVENANCE_SURVEYED,
        PROVENANCE_PUBLISHED_SECONDARY,
        PROVENANCE_REMOTELY_SENSED,
        PROVENANCE_ESTIMATED,
        PROVENANCE_INTERPOLATED,
        PROVENANCE_HYPOTHETICAL,
        PROVENANCE_UNVERIFIED_REFERENCE,
    }
)

#: Provenance classes considered empirical/measured evidence.
EMPIRICAL_PROVENANCE_CLASSES: frozenset[str] = frozenset(
    {PROVENANCE_DIRECTLY_OBSERVED, PROVENANCE_SURVEYED}
)

#: Required scientific data domains for Mettur Dam–Cauvery River modelling.
REQUIRED_DATA_CATEGORIES: tuple[str, ...] = (
    "dem_dtm",
    "river_bathymetry",
    "river_cross_sections",
    "channel_geometry",
    "reservoir_elevation_storage",
    "historical_reservoir_levels",
    "inflow_outflow",
    "gauge_discharge",
    "rainfall_catchment",
    "land_cover_roughness",
    "dam_engineering_breach",
    "flood_observations",
    "scientific_publication",
)

#: Mapping from scientific data category to raw storage subdirectory name.
CATEGORY_STORAGE_SUBDIR: dict[str, str] = {
    "dem_dtm": "scientific",
    "land_cover_roughness": "scientific",
    "dam_engineering_breach": "scientific",
    "scientific_publication": "scientific",
    "reservoir_elevation_storage": "hydrology",
    "historical_reservoir_levels": "hydrology",
    "inflow_outflow": "hydrology",
    "rainfall_catchment": "hydrology",
    "river_bathymetry": "bathymetry",
    "river_cross_sections": "bathymetry",
    "channel_geometry": "bathymetry",
    "gauge_discharge": "observations",
    "flood_observations": "observations",
}

#: Default catalogue and raw acquisition directories.
DEFAULT_RESEARCH_CATALOGUE_DIR: Path = DATA_METADATA_DIR / "scientific_research"
RAW_SCIENTIFIC_DIR: Path = DATA_RAW_DIR / "scientific"
RAW_HYDROLOGY_DIR: Path = DATA_RAW_DIR / "hydrology"
RAW_BATHYMETRY_DIR: Path = DATA_RAW_DIR / "bathymetry"
RAW_OBSERVATIONS_DIR: Path = DATA_RAW_DIR / "observations"

#: Access status constants for connectors and discovered records.
ACCESS_PUBLIC_OPEN: str = "public_open"
ACCESS_AUTH_REQUIRED: str = "auth_required"
ACCESS_CAPTCHA_BLOCKED: str = "captcha_blocked"
ACCESS_MANUAL_APPROVAL: str = "manual_approval"
ACCESS_RESTRICTED: str = "restricted"
ACCESS_UNREACHABLE: str = "unreachable"
ACCESS_LOCAL_EXISTING: str = "local_existing"

VALID_ACCESS_STATUSES: frozenset[str] = frozenset(
    {
        ACCESS_PUBLIC_OPEN,
        ACCESS_AUTH_REQUIRED,
        ACCESS_CAPTCHA_BLOCKED,
        ACCESS_MANUAL_APPROVAL,
        ACCESS_RESTRICTED,
        ACCESS_UNREACHABLE,
        ACCESS_LOCAL_EXISTING,
    }
)

#: Standard filenames under ``data/metadata/scientific_research/``.
CATALOGUE_FILENAME: str = "research_catalogue.json"
SOURCE_REGISTRY_FILENAME: str = "source_registry.json"
ACQUISITION_LOG_FILENAME: str = "acquisition_log.json"
DATA_QUALITY_FILENAME: str = "data_quality_report.json"
UNRESOLVED_GAPS_FILENAME: str = "unresolved_data_gaps.json"
READINESS_REPORT_FILENAME: str = "research_readiness_report.json"
RESEARCH_SUMMARY_FILENAME: str = "research_summary.md"

#: Eight-class scientific publication relevance taxonomy.
RELEVANCE_DIRECT_HYDRAULIC: str = "direct_hydraulic_modelling_input"
RELEVANCE_HYDROLOGICAL_OBS: str = "hydrological_observations"
RELEVANCE_RIVER_MORPHOLOGY: str = "river_morphology_bathymetry"
RELEVANCE_FLOOD_HISTORY: str = "flood_history_inundation_observations"
RELEVANCE_RESERVOIR_ENGINEERING: str = "reservoir_and_dam_engineering"
RELEVANCE_CATCHMENT_LANDCOVER: str = "catchment_rainfall_land_cover"
RELEVANCE_ECOLOGICAL_CONTEXT: str = "ecological_environmental_context"
RELEVANCE_UNRELATED_NONLOCAL: str = "unrelated_nonlocal"

VALID_RELEVANCE_CATEGORIES: frozenset[str] = frozenset(
    {
        RELEVANCE_DIRECT_HYDRAULIC,
        RELEVANCE_HYDROLOGICAL_OBS,
        RELEVANCE_RIVER_MORPHOLOGY,
        RELEVANCE_FLOOD_HISTORY,
        RELEVANCE_RESERVOIR_ENGINEERING,
        RELEVANCE_CATCHMENT_LANDCOVER,
        RELEVANCE_ECOLOGICAL_CONTEXT,
        RELEVANCE_UNRELATED_NONLOCAL,
    }
)

#: Valid record kinds to prevent conflating portal URLs with real datasets.
RECORD_KIND_PORTAL_REFERENCE: str = "portal_reference"
RECORD_KIND_CATALOGUE_ENTRY: str = "catalogue_entry"
RECORD_KIND_DATASET: str = "dataset"
RECORD_KIND_PUBLICATION_REFERENCE: str = "publication_reference"
RECORD_KIND_MEASUREMENT_RECORD: str = "measurement_record"

VALID_RECORD_KINDS: frozenset[str] = frozenset(
    {
        RECORD_KIND_PORTAL_REFERENCE,
        RECORD_KIND_CATALOGUE_ENTRY,
        RECORD_KIND_DATASET,
        RECORD_KIND_PUBLICATION_REFERENCE,
        RECORD_KIND_MEASUREMENT_RECORD,
    }
)

#: Default licences automatically allowed for programmatic download.
DEFAULT_ALLOWED_LICENCES: frozenset[str] = frozenset(
    {
        "cc0",
        "cc0-1.0",
        "cc-by",
        "cc-by-4.0",
        "cc-by-3.0",
        "cc-by-sa",
        "cc-by-sa-4.0",
        "public domain",
        "public-domain",
        "open data",
        "copernicus open",
        "open government license",
        "godl-india",
        "unknown-public-metadata",
    }
)


def now_iso() -> str:
    """Return current UTC timestamp in ISO 8601 format."""
    return datetime.datetime.now(datetime.UTC).isoformat()


def is_valid_scientific_provenance(provenance: str) -> bool:
    """Return ``True`` if *provenance* is one of the 7 valid scientific classes."""
    return provenance in SCIENTIFIC_PROVENANCE_CLASSES


def map_to_registry_provenance(scientific_provenance: str) -> str:
    """Map a 7-class scientific provenance tag to legacy 3-tag registry taxonomy."""
    if scientific_provenance in (PROVENANCE_DIRECTLY_OBSERVED, PROVENANCE_SURVEYED):
        return PROVENANCE_SURVEYED
    if scientific_provenance == PROVENANCE_INTERPOLATED:
        return PROVENANCE_INTERPOLATED
    return PROVENANCE_ESTIMATED


def storage_dir_for_category(
    data_category: str,
    raw_base_dir: Path | None = None,
) -> Path:
    """Return the target raw storage directory for *data_category*."""
    base = raw_base_dir if raw_base_dir is not None else DATA_RAW_DIR
    subdir = CATEGORY_STORAGE_SUBDIR.get(data_category, "scientific")
    return base / subdir


@dataclass(frozen=True)
class SourceDefinition:
    """Descriptor for an official agency, portal, API, or scientific repository."""

    source_id: str
    name: str
    publisher: str
    source_type: str
    portal_url: str
    api_endpoint: str | None
    access_method: str
    access_status: str
    requires_auth: bool
    requires_captcha: bool
    licence: str
    usage_restrictions: str
    supported_categories: tuple[str, ...]
    blocker_reason: str | None = None
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Serialize source definition to a JSON-compatible dict."""
        data = asdict(self)
        data["supported_categories"] = list(self.supported_categories)
        return data


@dataclass(frozen=True)
class PublicationExtraction:
    """Structured scientific facts extracted from a publication record."""

    doi: str | None = None
    title: str = ""
    authors: list[str] = field(default_factory=list)
    publication_year: int | None = None
    venue: str | None = None
    citation: str | None = None
    study_location: str | None = None
    river_basin: str | None = None
    is_local_basin: bool = False
    basin_flag: str = "unverified_basin"
    methodology: list[str] = field(default_factory=list)
    measurements: list[dict[str, Any]] = field(default_factory=list)
    uncertainty_mentions: list[str] = field(default_factory=list)
    extracted_tables: list[dict[str, Any]] = field(default_factory=list)
    original_url: str | None = None
    data_availability: str | None = None
    licence: str | None = None
    relevance_category: str = RELEVANCE_UNRELATED_NONLOCAL
    hydraulic_relevance_score: float = 0.0
    recommended_usage: str = (
        "Reference only; do not use as hydraulic modelling or validation input."
    )

    def to_dict(self) -> dict[str, Any]:
        """Serialize extraction payload to a JSON-compatible dict."""
        return asdict(self)


@dataclass(frozen=True)
class DiscoveredRecord:
    """A dataset or publication discovered from a research source."""

    record_id: str
    source_id: str
    title: str
    data_category: str
    provenance_class: str
    publisher: str
    source_url: str
    download_url: str | None = None
    publication_date: str | None = None
    discovery_date: str = field(default_factory=now_iso)
    licence: str | None = None
    usage_restrictions: str | None = None
    access_status: str = ACCESS_PUBLIC_OPEN
    blocker_reason: str | None = None
    file_format: str | None = None
    spatial_coverage: dict[str, Any] | None = None
    temporal_coverage: dict[str, str | None] | None = None
    units: str | None = None
    horizontal_crs: str | None = None
    vertical_datum: str | None = None
    resolution: str | None = None
    is_submerged_bathymetry_derived_from_dsm: bool = False
    bathymetry_method: str | None = None
    contains_unverified_breach_params: bool = False
    is_local_basin: bool = True
    abstract: str | None = None
    doi: str | None = None
    extraction: PublicationExtraction | None = None
    record_kind: str = RECORD_KIND_DATASET
    source_supports_category: bool = False
    contains_actual_measurements: bool = False
    is_downloaded: bool = False
    is_locally_available: bool = False
    measurement_validation_status: str = "not_applicable"
    raw_metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not is_valid_scientific_provenance(self.provenance_class):
            raise ValueError(
                f"Invalid scientific provenance '{self.provenance_class}'. "
                f"Must be one of: {sorted(SCIENTIFIC_PROVENANCE_CLASSES)}"
            )
        if self.access_status not in VALID_ACCESS_STATUSES:
            raise ValueError(
                f"Invalid access_status '{self.access_status}'. "
                f"Must be one of: {sorted(VALID_ACCESS_STATUSES)}"
            )
        if self.record_kind not in VALID_RECORD_KINDS:
            raise ValueError(
                f"Invalid record_kind '{self.record_kind}'. "
                f"Must be one of: {sorted(VALID_RECORD_KINDS)}"
            )

    def to_dict(self) -> dict[str, Any]:
        """Serialize record to a JSON-compatible dict."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DiscoveredRecord:
        """Deserialize a record from a JSON-compatible dict."""
        payload = dict(data)
        extraction_data = payload.get("extraction")
        if isinstance(extraction_data, dict):
            payload["extraction"] = PublicationExtraction(**extraction_data)
        return cls(**payload)


@dataclass(frozen=True)
class AcquisitionRecord:
    """Audit record for a single attempted or completed dataset acquisition."""

    record_id: str
    source_id: str
    data_category: str
    status: str  # acquired | duplicate | skipped_licence | skipped_dry_run | blocked | failed
    source_url: str
    local_path: str | None = None
    sha256_checksum: str | None = None
    file_size_bytes: int | None = None
    acquisition_date: str = field(default_factory=now_iso)
    publisher: str | None = None
    publication_date: str | None = None
    licence: str | None = None
    usage_restrictions: str | None = None
    resumed_from_bytes: int = 0
    attempts: int = 1
    reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize acquisition audit record to a JSON-compatible dict."""
        return asdict(self)


@dataclass(frozen=True)
class DataQualityEntry:
    """Scientific validation result for one discovered or acquired record."""

    record_id: str
    source_id: str
    data_category: str
    provenance_class: str
    validation_status: str  # PASS | WARNING | FAIL
    is_empirical_measurement: bool
    source_supports_category: bool = False
    contains_actual_measurements: bool = False
    is_downloaded: bool = False
    is_locally_available: bool = False
    measurement_validation_status: str = "not_applicable"
    relevance_category: str | None = None
    hydraulic_relevance_score: float | None = None
    checks: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Serialize validation entry to a JSON-compatible dict."""
        return asdict(self)


@dataclass(frozen=True)
class UnresolvedDataGap:
    """Documented scientific or access gap that remains unresolved."""

    gap_id: str
    data_category: str
    severity: str  # critical | high | medium | low
    status: str  # missing | blocked | partial | unverified
    description: str
    affected_sources: list[str] = field(default_factory=list)
    blocker_reason: str | None = None
    impact: str = ""
    recommended_next_step: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Serialize gap record to a JSON-compatible dict."""
        return asdict(self)


@dataclass(frozen=True)
class ResearchConfig:
    """Configuration for a DamSafe scientific research & acquisition run."""

    project_name: str
    study_area_name: str
    river_basin: str
    bbox_epsg4326: dict[str, float]
    search_queries: list[str]
    enabled_sources: list[str]
    allowed_licences: list[str] = field(
        default_factory=lambda: sorted(DEFAULT_ALLOWED_LICENCES)
    )
    max_results_per_source: int = 10
    max_downloads_per_run: int = 10
    request_timeout_s: float = 20.0
    max_retries: int = 3
    backoff_base_s: float = 0.5
    user_agent: str = "DamSafe-Research/0.1.0 (SIH26161 scientific research)"
    catalogue_dir: Path = DEFAULT_RESEARCH_CATALOGUE_DIR
    raw_base_dir: Path = DATA_RAW_DIR
    require_licence_check: bool = True

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ResearchConfig:
        """Build a validated :class:`ResearchConfig` from a JSON dict."""
        bbox = data.get("bbox_epsg4326")
        if not isinstance(bbox, dict):
            raise ValueError("Research config must define 'bbox_epsg4326' object.")
        for key in ("west", "south", "east", "north"):
            if key not in bbox:
                raise ValueError(f"bbox_epsg4326 missing required key: '{key}'")
        if float(bbox["west"]) >= float(bbox["east"]):
            raise ValueError("bbox_epsg4326 'west' must be less than 'east'.")
        if float(bbox["south"]) >= float(bbox["north"]):
            raise ValueError("bbox_epsg4326 'south' must be less than 'north'.")

        catalogue_dir = (
            Path(data["catalogue_dir"])
            if data.get("catalogue_dir")
            else DEFAULT_RESEARCH_CATALOGUE_DIR
        )
        raw_base_dir = (
            Path(data["raw_base_dir"]) if data.get("raw_base_dir") else DATA_RAW_DIR
        )
        return cls(
            project_name=str(data.get("project_name", "DamSafe Mettur Research")),
            study_area_name=str(
                data.get("study_area_name", "Mettur Dam - Cauvery River")
            ),
            river_basin=str(data.get("river_basin", "Cauvery")),
            bbox_epsg4326={
                "west": float(bbox["west"]),
                "south": float(bbox["south"]),
                "east": float(bbox["east"]),
                "north": float(bbox["north"]),
            },
            search_queries=list(data.get("search_queries", [])),
            enabled_sources=list(data.get("enabled_sources", [])),
            allowed_licences=list(
                data.get("allowed_licences", sorted(DEFAULT_ALLOWED_LICENCES))
            ),
            max_results_per_source=int(data.get("max_results_per_source", 10)),
            max_downloads_per_run=int(data.get("max_downloads_per_run", 10)),
            request_timeout_s=float(data.get("request_timeout_s", 20.0)),
            max_retries=int(data.get("max_retries", 3)),
            backoff_base_s=float(data.get("backoff_base_s", 0.5)),
            user_agent=str(
                data.get(
                    "user_agent",
                    "DamSafe-Research/0.1.0 (SIH26161 scientific research)",
                )
            ),
            catalogue_dir=catalogue_dir,
            raw_base_dir=raw_base_dir,
            require_licence_check=bool(data.get("require_licence_check", True)),
        )

    @classmethod
    def from_json_file(cls, path: Path) -> ResearchConfig:
        """Load a :class:`ResearchConfig` from a JSON file."""
        if not path.exists():
            raise FileNotFoundError(f"Research config not found: {path}")
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError(f"Research config must be a JSON object: {path}")
        return cls.from_dict(payload)

    def to_dict(self) -> dict[str, Any]:
        """Serialize config to a JSON-compatible dict."""
        data = asdict(self)
        data["catalogue_dir"] = str(self.catalogue_dir)
        data["raw_base_dir"] = str(self.raw_base_dir)
        return data
