"""Regression tests for scientific evidence states and source-filtered discovery."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

from damsafe.research.catalogue import ResearchCatalogue
from damsafe.research.http_client import SafeHTTPClient
from damsafe.research.models import (
    ACCESS_LOCAL_EXISTING,
    ACCESS_PUBLIC_OPEN,
    PROVENANCE_DIRECTLY_OBSERVED,
    PROVENANCE_REMOTELY_SENSED,
    PROVENANCE_SURVEYED,
    RECORD_KIND_DATASET,
    RECORD_KIND_MEASUREMENT_RECORD,
    DiscoveredRecord,
    ResearchConfig,
)
from damsafe.research.readiness import assess_scientific_readiness, identify_unresolved_gaps
from damsafe.research.validation import validate_discovered_record
from damsafe.research.workflow import run_discover


class _MockResponse:
    def __init__(self, body: bytes, status: int = 200) -> None:
        self._buf = io.BytesIO(body)
        self.status = status
        self.headers: dict[str, str] = {}

    def read(self, size: int = -1) -> bytes:
        return self._buf.read(size)

    def getcode(self) -> int:
        return self.status

    def __enter__(self) -> _MockResponse:
        return self

    def __exit__(self, *args: object) -> bool:
        return False


def _bhuvan_dsm() -> DiscoveredRecord:
    return DiscoveredRecord(
        record_id="bhuvan_local_9dc8a447d676",
        source_id="nrsc_bhuvan",
        title="Bhuvan CartoDEM - cdnc43f",
        data_category="dem_dtm",
        provenance_class=PROVENANCE_REMOTELY_SENSED,
        publisher="NRSC Bhuvan",
        source_url="https://bhuvan-app3.nrsc.gov.in/data/download/",
        access_status=ACCESS_LOCAL_EXISTING,
        horizontal_crs="EPSG:4326",
        vertical_datum=None,
        resolution="32.0 m",
        record_kind=RECORD_KIND_DATASET,
        source_supports_category=True,
        contains_actual_measurements=False,
        is_downloaded=True,
        is_locally_available=True,
    )


def _undated_mettur_snapshot() -> DiscoveredRecord:
    obs = {
        "observation_date": None,
        "level_ft": 61.91,
        "storage_mcft": 26131.0,
        "inflow_cusecs": 228.0,
        "outflow_cusecs": 1003.0,
        "full_depth_ft": 120.0,
        "full_capacity_mcft": 93470.0,
    }
    return DiscoveredRecord(
        record_id="mettur_res_undated",
        source_id="tn_agrisnet",
        title="Mettur Reservoir Undated Snapshot",
        data_category="historical_reservoir_levels",
        provenance_class=PROVENANCE_DIRECTLY_OBSERVED,
        publisher="Department of Agriculture / WRD, Government of Tamil Nadu",
        source_url="https://tnagriculture.in/ARS/home/reservoir/",
        publication_date=None,
        temporal_coverage=None,
        units="feet, MCft, cusecs",
        access_status=ACCESS_PUBLIC_OPEN,
        record_kind=RECORD_KIND_MEASUREMENT_RECORD,
        source_supports_category=True,
        contains_actual_measurements=True,
        is_downloaded=True,
        is_locally_available=True,
        measurement_validation_status="parsed_undated_snapshot",
        raw_metadata={
            "observation": obs,
            "date_status": "retrieval_date_only",
            "parsing_status": "parsed_undated_snapshot",
        },
    )


def test_partial_evidence_states_and_simulation_blocked() -> None:
    """DSM and undated Mettur snapshot register as partial, never sufficient or sim-ready."""
    records = [_bhuvan_dsm(), _undated_mettur_snapshot()]
    quality = [validate_discovered_record(r) for r in records]
    gaps = identify_unresolved_gaps(records)
    readiness = assess_scientific_readiness(records, quality, gaps)

    partial = readiness["partial_evidence_categories"]
    missing = readiness["missing_data_categories"]

    assert readiness["simulation_ready"] is False
    assert readiness["gate3_status"] == "blocked_missing_evidence"
    assert "dem_dtm" in partial
    assert partial["dem_dtm"]["evidence_state"] == "partial"
    assert "historical_reservoir_levels" in partial
    assert partial["historical_reservoir_levels"]["temporal_validity"] == "retrieval_date_only_undated"
    assert "inflow_outflow" in partial
    assert "reservoir_elevation_storage" in partial
    assert "river_bathymetry" in missing
    assert "river_cross_sections" in missing
    assert "dam_engineering_breach" in missing
    assert "flood_observations" in missing
    assert readiness["sufficient_evidence_categories"] == []
    assert readiness["discovered_record_count"] == len(records)


def test_sufficient_evidence_only_when_requirements_met() -> None:
    """Surveyed DEM with verified datum and multi-date series qualify as sufficient."""
    dem = DiscoveredRecord(
        record_id="dem_surveyed",
        source_id="survey_of_india",
        title="Surveyed Bare-Earth DTM",
        data_category="dem_dtm",
        provenance_class=PROVENANCE_SURVEYED,
        publisher="Survey of India",
        source_url="https://onlinemaps.surveyofindia.gov.in/",
        horizontal_crs="EPSG:32643",
        vertical_datum="MSL",
        access_status=ACCESS_LOCAL_EXISTING,
        is_locally_available=True,
    )
    d1 = DiscoveredRecord(
        record_id="res_d1",
        source_id="cwc",
        title="Mettur 2024-01-01",
        data_category="historical_reservoir_levels",
        provenance_class=PROVENANCE_DIRECTLY_OBSERVED,
        publisher="CWC",
        source_url="https://cwc.gov.in/",
        publication_date="2024-01-01",
        temporal_coverage={"start": "2024-01-01", "end": "2024-01-01"},
        units="feet",
        is_locally_available=True,
        contains_actual_measurements=True,
        record_kind=RECORD_KIND_MEASUREMENT_RECORD,
    )
    d2 = DiscoveredRecord(
        record_id="res_d2",
        source_id="cwc",
        title="Mettur 2024-01-02",
        data_category="historical_reservoir_levels",
        provenance_class=PROVENANCE_DIRECTLY_OBSERVED,
        publisher="CWC",
        source_url="https://cwc.gov.in/",
        publication_date="2024-01-02",
        temporal_coverage={"start": "2024-01-02", "end": "2024-01-02"},
        units="feet",
        is_locally_available=True,
        contains_actual_measurements=True,
        record_kind=RECORD_KIND_MEASUREMENT_RECORD,
    )
    records = [dem, d1, d2]
    readiness = assess_scientific_readiness(records, [], identify_unresolved_gaps(records))
    assert "dem_dtm" in readiness["sufficient_evidence_categories"]
    assert "historical_reservoir_levels" in readiness["sufficient_evidence_categories"]
    assert readiness["simulation_ready"] is False  # bathymetry/breach/flood obs still missing


def test_source_filtered_refresh_preserves_unrelated_records(tmp_path: Path) -> None:
    """Running discover --source tn_agrisnet --refresh must NOT erase Bhuvan records."""
    config = ResearchConfig(
        project_name="Test",
        study_area_name="Mettur Dam - Cauvery River",
        river_basin="Cauvery",
        bbox_epsg4326={"west": 77.7, "south": 11.7, "east": 77.95, "north": 11.9},
        search_queries=[],
        enabled_sources=["nrsc_bhuvan", "tn_agrisnet"],
        catalogue_dir=tmp_path / "catalogue",
        raw_base_dir=tmp_path / "raw",
    )
    cat = ResearchCatalogue(catalogue_dir=config.catalogue_dir)
    cat.save_catalogue(
        [_bhuvan_dsm()],
        study_area_name=config.study_area_name,
        river_basin=config.river_basin,
        bbox_epsg4326=config.bbox_epsg4326,
    )

    html = """
    <table>
      <tr><th>Reservoirs</th><th>Full Depth (Feet)</th><th>Full Capacity (M.Cft.)</th>
          <th>Current Year Level (Feet)</th><th>Current Year Storage (M.Cft.)</th>
          <th>Current Year Inflow (CuSecs)</th><th>Current Year Outflow (CuSecs)</th></tr>
      <tr><td>METTUR</td><td>120</td><td>93470</td><td>61.91</td><td>26131</td><td>228</td><td>1003</td></tr>
    </table>
    """

    def opener(req: Any, timeout: float = 10.0) -> _MockResponse:
        return _MockResponse(html.encode("utf-8"), status=200)

    client = SafeHTTPClient(opener=opener, sleep_fn=lambda _: None)
    summary = run_discover(
        config,
        sources=["tn_agrisnet"],
        refresh=True,
        http_client=client,
    )
    assert summary["record_count"] == 2
    reloaded = cat.load_records()
    source_ids = {r.source_id for r in reloaded}
    assert source_ids == {"nrsc_bhuvan", "tn_agrisnet"}
