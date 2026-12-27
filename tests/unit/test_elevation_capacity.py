"""Offline unit tests for Mettur elevation-area-capacity discovery and parsing.

Uses synthetic fixtures only — never fabricates real Mettur E-A-C observations
or makes live network requests.
"""

from __future__ import annotations

import io
import urllib.error
from pathlib import Path
from typing import Any

import pytest

from damsafe.research.elevation_capacity import (
    HA_TO_KM2,
    MIN_CURVE_POINTS,
    TMC_TO_MCM,
    ElevationCapacityConnector,
    parse_elevation_capacity_csv,
    parse_elevation_capacity_html,
    save_elevation_capacity_dataset,
)
from damsafe.research.http_client import SafeHTTPClient
from damsafe.research.mettur_reservoir import FEET_TO_METRES, MCFT_TO_MCM
from damsafe.research.models import (
    ACCESS_AUTH_REQUIRED,
    RECORD_KIND_PORTAL_REFERENCE,
    ResearchConfig,
)
from damsafe.research.readiness import assess_scientific_readiness, identify_unresolved_gaps
from damsafe.research.sources import get_source_map
from damsafe.research.validation import validate_discovered_record

_SYNTHETIC_HTML = """
<html><body>
  <h2>Synthetic E-A-C Table Fixture (MSL)</h2>
  <table>
    <tr>
      <th>Elevation (Feet)</th>
      <th>Water Spread Area (ha)</th>
      <th>Capacity (MCft)</th>
    </tr>
    <tr><td>40</td><td>1500</td><td>12,000</td></tr>
    <tr><td>80</td><td>4500</td><td>40,000</td></tr>
    <tr><td>120</td><td>15000</td><td>93,470</td></tr>
  </table>
</body></html>
"""


class _MockResponse:
    def __init__(self, body: bytes, status: int = 200, headers: dict[str, str] | None = None) -> None:
        self._buf = io.BytesIO(body)
        self.status = status
        self.headers = headers or {}

    def read(self, size: int = -1) -> bytes:
        return self._buf.read(size)

    def getcode(self) -> int:
        return self.status

    def __enter__(self) -> _MockResponse:
        return self

    def __exit__(self, *args: object) -> bool:
        return False


def _config(tmp_path: Path) -> ResearchConfig:
    return ResearchConfig(
        project_name="Test EAC",
        study_area_name="Mettur Dam - Cauvery River",
        river_basin="Cauvery",
        bbox_epsg4326={"west": 77.7, "south": 11.7, "east": 77.95, "north": 11.9},
        search_queries=[],
        enabled_sources=["cwc"],
        catalogue_dir=tmp_path / "catalogue",
        raw_base_dir=tmp_path / "raw",
    )


def test_parse_valid_eac_html_and_unit_conversions() -> None:
    """Parses multi-point HTML table, converts ft/ha/MCft to m/km2/MCM, preserves datum."""
    table, status = parse_elevation_capacity_html(
        _SYNTHETIC_HTML,
        source_id="cwc",
        source_url="https://cwc.gov.in/",
        publisher="CWC",
        licence="Open Data",
    )
    assert table is not None
    assert status == "parsed_curve"
    assert table.is_complete_curve is True
    assert table.vertical_datum == "MSL"
    assert table.observation_date is None
    assert table.survey_date is None
    assert len(table.points) == 3
    p2 = table.points[2]
    assert p2.elevation_m == pytest.approx(round(120.0 * FEET_TO_METRES, 6))
    assert p2.area_km2 == pytest.approx(round(15000.0 * HA_TO_KM2, 6))
    assert p2.storage_mcm == pytest.approx(round(93470.0 * MCFT_TO_MCM, 6))


def test_parse_csv_with_tmc_units() -> None:
    """Parses structured CSV table and converts TMC to MCM."""
    csv_text = (
        "Elevation (m),Area (km2),Storage (TMC)\n"
        "10,2.5,5.0\n"
        "20,6.0,15.0\n"
        "30,12.0,30.0\n"
    )
    table, status = parse_elevation_capacity_csv(
        csv_text,
        source_id="cwc",
        source_url="https://cwc.gov.in/eac.csv",
        publisher="CWC",
        licence="Open Data",
    )
    assert table is not None
    assert status == "parsed_curve"
    assert table.vertical_datum is None  # never assumed
    assert table.points[2].storage_mcm == pytest.approx(round(30.0 * TMC_TO_MCM, 6))


def test_refuses_single_point_or_frl_pair_curve() -> None:
    """Refuses to build an E-A-C curve from 1 or 2 points (< MIN_CURVE_POINTS)."""
    two_pt_csv = "Elevation (ft),Capacity (MCft)\n0,0\n120,93470\n"
    table, reason = parse_elevation_capacity_csv(
        two_pt_csv,
        source_id="tn_wrd",
        source_url="https://www.wrd.tn.gov.in/",
        publisher="TNWRD",
        licence="Public Record",
    )
    assert table is None
    assert str(MIN_CURVE_POINTS) in reason


def test_non_monotonic_elevations_flagged_not_silently_reordered() -> None:
    """Non-monotonic elevation rows emit warning status and are not silently marked complete."""
    csv_text = "Elevation (m),Storage (MCM)\n30,30\n10,5\n20,15\n"
    table, status = parse_elevation_capacity_csv(
        csv_text,
        source_id="cwc",
        source_url="https://cwc.gov.in/bad.csv",
        publisher="CWC",
        licence="Open Data",
    )
    assert table is not None
    assert status == "parsed_non_monotonic_warning"
    assert table.is_complete_curve is False


def test_malformed_and_empty_inputs_rejected() -> None:
    """Empty/malformed HTML and CSV inputs return None with precise reason."""
    assert parse_elevation_capacity_html(
        "", source_id="cwc", source_url="https://cwc.gov.in/", publisher="CWC", licence="Open"
    )[0] is None
    assert parse_elevation_capacity_html(
        "<table><tr><td>broken</td></tr></table>",
        source_id="cwc",
        source_url="https://cwc.gov.in/",
        publisher="CWC",
        licence="Open",
    )[0] is None
    assert parse_elevation_capacity_csv(
        "", source_id="cwc", source_url="https://cwc.gov.in/", publisher="CWC", licence="Open"
    )[0] is None


def test_save_deduplicates_and_preserves_raw_file(tmp_path: Path) -> None:
    """Duplicate E-A-C raw bytes are detected and never overwrite originals."""
    table, _ = parse_elevation_capacity_html(
        _SYNTHETIC_HTML,
        source_id="cwc",
        source_url="https://cwc.gov.in/",
        publisher="CWC",
        licence="Open Data",
    )
    assert table is not None
    raw = _SYNTHETIC_HTML.encode("utf-8")
    jp1, rp1, d1 = save_elevation_capacity_dataset(table, raw_bytes=raw, output_dir=tmp_path)
    assert d1 is False
    jp2, rp2, d2 = save_elevation_capacity_dataset(table, raw_bytes=b"OVERWRITE", output_dir=tmp_path)
    assert d2 is True
    assert jp1 == jp2
    assert rp1 == rp2
    assert rp1.read_bytes() == raw


def test_inaccessible_official_source_reports_blocker_and_keeps_gate3_blocked(
    tmp_path: Path,
) -> None:
    """HTTP 403 official source returns portal reference, never empirical or simulation-ready."""
    cfg = _config(tmp_path)
    src = get_source_map()["india_wris"]

    def opener(req: Any, timeout: float = 10.0) -> _MockResponse:
        raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, None)

    client = SafeHTTPClient(opener=opener, sleep_fn=lambda _: None)
    connector = ElevationCapacityConnector(src, client, persist_raw=False)
    recs = connector.discover(cfg)
    assert len(recs) == 1
    assert recs[0].access_status == ACCESS_AUTH_REQUIRED
    assert recs[0].record_kind == RECORD_KIND_PORTAL_REFERENCE
    assert recs[0].contains_actual_measurements is False

    quality = validate_discovered_record(recs[0])
    assert quality.is_empirical_measurement is False
    gaps = identify_unresolved_gaps(recs)
    readiness = assess_scientific_readiness(recs, [quality], gaps)
    assert readiness["simulation_ready"] is False


def test_mettur_eac_registered_wired_discovered_and_recovered(tmp_path: Path) -> None:
    """mettur_eac is registered, built, discovered, persisted, and recovered offline."""
    from damsafe.research.catalogue import ResearchCatalogue
    from damsafe.research.connectors import build_connectors
    from damsafe.research.recovery import recover_local_evidence
    from damsafe.research.workflow import run_discover

    assert "mettur_eac" in get_source_map()
    connectors = build_connectors(["mettur_eac"])
    assert len(connectors) == 1
    assert isinstance(connectors[0], ElevationCapacityConnector)

    cfg = ResearchConfig(
        project_name="Test EAC Integration",
        study_area_name="Mettur Dam - Cauvery River",
        river_basin="Cauvery",
        bbox_epsg4326={"west": 77.7, "south": 11.7, "east": 77.95, "north": 11.9},
        search_queries=[],
        enabled_sources=["mettur_eac"],
        catalogue_dir=tmp_path / "data" / "metadata" / "scientific_research",
        raw_base_dir=tmp_path / "data" / "raw",
    )

    def opener(req: Any, timeout: float = 10.0) -> _MockResponse:
        return _MockResponse(_SYNTHETIC_HTML.encode("utf-8"), status=200)

    client = SafeHTTPClient(opener=opener, sleep_fn=lambda _: None)
    summary = run_discover(cfg, sources=["mettur_eac"], http_client=client)
    assert summary["record_count"] == 1
    assert summary["simulation_ready"] is False

    cat = ResearchCatalogue(catalogue_dir=cfg.catalogue_dir)
    saved = cat.load_records()
    assert len(saved) == 1
    assert saved[0].source_id == "mettur_eac"
    assert saved[0].data_category == "reservoir_elevation_storage"

    # Offline recovery after simulated catalogue reset must recover the local E-A-C dataset.
    cat.catalogue_path.unlink()
    recovered = recover_local_evidence(cfg)
    assert len(recovered) == 1
    assert recovered[0].raw_metadata["recovered_from"] == "mettur_eac_raw"
    assert recovered[0].is_locally_available is True

    offline_summary = run_discover(cfg, offline=True)
    assert offline_summary["record_count"] == 1
    assert offline_summary["simulation_ready"] is False


def test_eac_portal_reference_metadata_not_estimated_or_godl(tmp_path: Path) -> None:
    """Portal-only E-A-C reference uses unverified_reference and does not claim GODL-India."""
    from damsafe.research.models import PROVENANCE_UNVERIFIED_REFERENCE

    cfg = _config(tmp_path)
    src = get_source_map()["mettur_eac"]
    assert "godl" not in src.licence.lower()
    assert "unverified" in src.licence.lower()

    def opener(req: Any, timeout: float = 10.0) -> _MockResponse:
        raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, None)

    client = SafeHTTPClient(opener=opener, sleep_fn=lambda _: None)
    connector = ElevationCapacityConnector(src, client, persist_raw=False)
    recs = connector.discover(cfg)
    assert len(recs) == 1
    rec = recs[0]
    assert rec.provenance_class == PROVENANCE_UNVERIFIED_REFERENCE
    assert rec.provenance_class != "estimated"
    assert rec.record_kind == RECORD_KIND_PORTAL_REFERENCE
    assert rec.contains_actual_measurements is False
    assert rec.blocker_reason is not None
    assert "godl" not in (rec.licence or "").lower()

    quality = validate_discovered_record(rec)
    assert quality.is_empirical_measurement is False
    assert quality.measurement_validation_status == "unverified_portal_only"

    readiness = assess_scientific_readiness(recs, [quality], identify_unresolved_gaps(recs))
    assert "reservoir_elevation_storage" not in readiness["sufficient_evidence_categories"]
    assert readiness["simulation_ready"] is False
