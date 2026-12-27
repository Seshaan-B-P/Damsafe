"""Offline fixture-based unit tests for MetturReservoirObservationsConnector.

No live network requests are made.  All HTTP responses and saved snapshots
use temporary directories and synthetic/example HTML fixtures.
"""

from __future__ import annotations

import io
import json
import urllib.error
from pathlib import Path
from typing import Any

import pytest

from damsafe.research.connectors import build_connectors
from damsafe.research.http_client import SafeHTTPClient
from damsafe.research.mettur_reservoir import (
    ALTERNATIVE_METTUR_RESERVOIR_URL,
    ARS_ALT_METTUR_RESERVOIR_URL,
    CUSECS_TO_CUMECS,
    FEET_TO_METRES,
    MCFT_TO_MCM,
    PEOPLE_APP_METTUR_RESERVOIR_URL,
    PRIMARY_METTUR_RESERVOIR_URL,
    MetturReservoirObservationsConnector,
    detect_api_hints,
    parse_mettur_reservoir_html,
    parse_mettur_reservoir_json,
    parse_numeric_value,
    parse_observation_date,
    save_mettur_observation,
)
from damsafe.research.models import (
    ACCESS_AUTH_REQUIRED,
    ACCESS_PUBLIC_OPEN,
    RECORD_KIND_MEASUREMENT_RECORD,
    RECORD_KIND_PORTAL_REFERENCE,
    ResearchConfig,
)
from damsafe.research.readiness import assess_scientific_readiness, identify_unresolved_gaps
from damsafe.research.sources import get_source_map
from damsafe.research.validation import validate_discovered_record

_VALID_HTML = """
<!DOCTYPE html>
<html>
<body>
  <h2>Tamil Nadu Reservoir Status as on 26-12-2026</h2>
  <table>
    <tr>
      <th>Reservoir</th>
      <th>Full Depth (Feet)</th>
      <th>Full Capacity (M.Cft)</th>
      <th>Current Year Level (Feet)</th>
      <th>Current Year Storage (M.Cft)</th>
      <th>Current Year Inflow (CuSecs)</th>
      <th>Current Year Outflow (CuSecs)</th>
    </tr>
    <tr>
      <td>Mettur</td>
      <td>120.00</td>
      <td>93,470</td>
      <td>61.91</td>
      <td>26,131</td>
      <td>228</td>
      <td>1,003</td>
    </tr>
  </table>
</body>
</html>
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
        project_name="Test Mettur Reservoir",
        study_area_name="Mettur Dam - Cauvery River",
        river_basin="Cauvery",
        bbox_epsg4326={"west": 77.70, "south": 11.70, "east": 77.95, "north": 11.90},
        search_queries=[],
        enabled_sources=["tn_agrisnet"],
        catalogue_dir=tmp_path / "catalogue",
        raw_base_dir=tmp_path / "raw",
    )


def test_parse_valid_mettur_observation_and_normalization() -> None:
    """Extracts all 8 fields, preserves raw strings/units, and computes SI equivalents."""
    obs, status = parse_mettur_reservoir_html(
        _VALID_HTML,
        source_url=PRIMARY_METTUR_RESERVOIR_URL,
    )
    assert obs is not None
    assert status == "parsed_verified"
    assert obs.observation_date == "2026-12-26"
    assert obs.reservoir_name == "Mettur"
    assert obs.full_depth_ft == 120.0
    assert obs.full_capacity_mcft == 93470.0
    assert obs.level_ft == 61.91
    assert obs.storage_mcft == 26131.0
    assert obs.inflow_cusecs == 228.0
    assert obs.outflow_cusecs == 1003.0
    assert obs.storage_raw == "26,131"
    assert obs.level_unit == "feet"
    assert obs.storage_unit == "MCft"
    assert obs.inflow_unit == "cusecs"
    assert obs.outflow_unit == "cusecs"
    assert obs.level_m == pytest.approx(round(61.91 * FEET_TO_METRES, 6))
    assert obs.storage_mcm == pytest.approx(round(26131.0 * MCFT_TO_MCM, 6))
    assert obs.inflow_m3_s == pytest.approx(round(228.0 * CUSECS_TO_CUMECS, 6))
    assert obs.outflow_m3_s == pytest.approx(round(1003.0 * CUSECS_TO_CUMECS, 6))
    assert "NOT downstream Cauvery gauge discharge" in obs.notes


def test_parse_missing_values_and_empty_or_changed_layout() -> None:
    """Empty HTML, missing Mettur row, or all-missing measurements are rejected cleanly."""
    obs_empty, reason_empty = parse_mettur_reservoir_html("", source_url=PRIMARY_METTUR_RESERVOIR_URL)
    assert obs_empty is None
    assert "Empty HTML" in reason_empty

    obs_js, reason_js = parse_mettur_reservoir_html(
        "<html><body><div id='app'>Loading...</div></body></html>",
        source_url=PRIMARY_METTUR_RESERVOIR_URL,
    )
    assert obs_js is None
    assert "No static HTML tables" in reason_js

    missing_row_html = """
    <html><body><h2>As on 26-12-2026</h2>
    <table><tr><th>Reservoir</th><th>Level</th></tr><tr><td>Vaigai</td><td>50.0</td></tr></table>
    </body></html>
    """
    obs_other, reason_other = parse_mettur_reservoir_html(
        missing_row_html, source_url=PRIMARY_METTUR_RESERVOIR_URL
    )
    assert obs_other is None
    assert "no Mettur/Stanley" in reason_other

    missing_vals_html = """
    <html><body><h2>As on 26-12-2026</h2>
    <table>
      <tr><th>Reservoir</th><th>Level</th><th>Storage</th><th>Inflow</th><th>Outflow</th></tr>
      <tr><td>Mettur</td><td>-</td><td>N/A</td><td></td><td>--</td></tr>
    </table></body></html>
    """
    obs_missing, reason_missing = parse_mettur_reservoir_html(
        missing_vals_html, source_url=PRIMARY_METTUR_RESERVOIR_URL
    )
    assert obs_missing is None
    assert "all core measurement values are missing" in reason_missing
    assert parse_numeric_value("N/A") is None
    assert parse_numeric_value("93,470") == 93470.0


def test_invalid_and_missing_observation_dates() -> None:
    """Invalid calendar dates are rejected; missing dates block empirical classification."""
    assert parse_observation_date("2026-12-26") == "2026-12-26"
    assert parse_observation_date("26/12/2026") == "2026-12-26"
    assert parse_observation_date("26 Dec 2026") == "2026-12-26"
    assert parse_observation_date("2026-02-30") is None
    assert parse_observation_date("99/99/2026") is None
    assert parse_observation_date("no date here") is None

    no_date_html = """
    <html><body>
    <table>
      <tr><th>Reservoir</th><th>Level</th><th>Storage</th><th>Inflow</th><th>Outflow</th></tr>
      <tr><td>Mettur</td><td>61.91</td><td>26,131</td><td>228</td><td>1,003</td></tr>
    </table></body></html>
    """
    obs, status = parse_mettur_reservoir_html(no_date_html, source_url=PRIMARY_METTUR_RESERVOIR_URL)
    assert obs is not None
    assert obs.observation_date is None
    assert status == "parsed_undated_snapshot"
    assert obs.retrieved_at is not None
    assert "undated" in obs.dedup_key


def test_save_deduplicates_and_never_overwrites_raw_files(tmp_path: Path) -> None:
    """Saving the same source + observation date deduplicates without overwriting."""
    obs, _ = parse_mettur_reservoir_html(_VALID_HTML, source_url=PRIMARY_METTUR_RESERVOIR_URL)
    assert obs is not None
    raw_bytes = _VALID_HTML.encode("utf-8")

    json_path_1, html_path_1, dup_1 = save_mettur_observation(
        obs, raw_html=raw_bytes, output_dir=tmp_path
    )
    assert dup_1 is False
    assert json_path_1.exists()
    assert html_path_1.exists()
    original_html = html_path_1.read_bytes()

    json_path_2, html_path_2, dup_2 = save_mettur_observation(
        obs, raw_html=b"MODIFIED SHOULD NOT OVERWRITE", output_dir=tmp_path
    )
    assert dup_2 is True
    assert json_path_2 == json_path_1
    assert html_path_2 == html_path_1
    assert html_path_1.read_bytes() == original_html

    saved = json.loads(json_path_1.read_text(encoding="utf-8"))
    assert saved["dedup_key"] == obs.dedup_key
    assert saved["raw_sha256"] == obs.raw_sha256


def test_connector_fallback_empirical_classification_and_gaps(tmp_path: Path) -> None:
    """Connector falls back to alternative URL, verifies empirical status, keeps Gate 3 blocked."""
    config = _config(tmp_path)
    src = get_source_map()["tn_agrisnet"]
    calls: list[str] = []

    def opener(req: Any, timeout: float = 10.0) -> _MockResponse:
        calls.append(req.full_url)
        if req.full_url == PRIMARY_METTUR_RESERVOIR_URL:
            raise urllib.error.HTTPError(req.full_url, 503, "Unavailable", {}, None)
        return _MockResponse(_VALID_HTML.encode("utf-8"), status=200)

    client = SafeHTTPClient(max_retries=1, backoff_base_s=0.0, opener=opener, sleep_fn=lambda _: None)
    connector = MetturReservoirObservationsConnector(
        src,
        client,
        output_dir=tmp_path / "raw" / "hydrology" / "mettur_reservoir",
    )
    records = connector.discover(config)
    assert calls == [
        PRIMARY_METTUR_RESERVOIR_URL,
        ARS_ALT_METTUR_RESERVOIR_URL,
        PEOPLE_APP_METTUR_RESERVOIR_URL,
        ALTERNATIVE_METTUR_RESERVOIR_URL,
    ][: len(calls)]
    assert len(records) == 1
    rec = records[0]
    assert rec.record_kind == RECORD_KIND_MEASUREMENT_RECORD
    assert rec.contains_actual_measurements is True
    assert rec.access_status == ACCESS_PUBLIC_OPEN
    assert rec.is_downloaded is True
    assert rec.is_locally_available is True

    quality = validate_discovered_record(rec)
    assert quality.is_empirical_measurement is True
    assert quality.measurement_validation_status == "verified_empirical"

    # Gate 3 critical gaps MUST remain unresolved!
    gaps = identify_unresolved_gaps(records)
    gap_categories = {g.data_category for g in gaps}
    for required_gap in (
        "river_bathymetry",
        "river_cross_sections",
        "gauge_discharge",
        "reservoir_elevation_storage",
        "dam_engineering_breach",
        "flood_observations",
    ):
        assert required_gap in gap_categories

    readiness = assess_scientific_readiness(records, [quality], gaps)
    assert readiness["simulation_ready"] is False
    assert readiness["gate3_status"] == "blocked_missing_evidence"


def test_connector_handles_403_blocker_without_bypass(tmp_path: Path) -> None:
    """HTTP 403 returns a non-empirical portal reference with auth blocker."""
    config = _config(tmp_path)
    src = get_source_map()["tn_agrisnet"]

    def opener(req: Any, timeout: float = 10.0) -> _MockResponse:
        raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, None)

    client = SafeHTTPClient(max_retries=2, backoff_base_s=0.0, opener=opener, sleep_fn=lambda _: None)
    connector = MetturReservoirObservationsConnector(src, client, persist_raw=False)
    recs = connector.discover(config)
    assert len(recs) == 1
    assert recs[0].access_status == ACCESS_AUTH_REQUIRED
    assert recs[0].record_kind == RECORD_KIND_PORTAL_REFERENCE
    assert recs[0].contains_actual_measurements is False
    assert validate_discovered_record(recs[0]).is_empirical_measurement is False


def test_build_connectors_uses_mettur_reservoir_connector() -> None:
    """Source registry wires 'tn_agrisnet' to MetturReservoirObservationsConnector."""
    connectors = build_connectors(["tn_agrisnet"])
    assert len(connectors) == 1
    assert isinstance(connectors[0], MetturReservoirObservationsConnector)


def test_last_year_columns_do_not_override_current_year_values() -> None:
    """Full ARS table with preceding Last Year columns still extracts current values."""
    html = """
    <html><body><h2>As on 2026-12-26</h2>
    <table>
      <tr>
        <th>Reservoir</th><th>Full Depth</th><th>Full Capacity</th>
        <th>Last Year Level</th><th>Last Year Storage</th>
        <th>Current Year Level</th><th>Current Year Storage</th>
        <th>Inflow</th><th>Outflow</th>
      </tr>
      <tr>
        <td>Mettur</td><td>120.0</td><td>93470</td>
        <td>40.0</td><td>12000</td>
        <td>65.5</td><td>28500</td>
        <td>310</td><td>900</td>
      </tr>
    </table></body></html>
    """
    obs, status = parse_mettur_reservoir_html(html, source_url=ARS_ALT_METTUR_RESERVOIR_URL)
    assert obs is not None
    assert status == "parsed_verified"
    assert obs.level_ft == 65.5
    assert obs.storage_mcft == 28500.0
    assert obs.inflow_cusecs == 310.0
    assert obs.outflow_cusecs == 900.0


def test_people_app_reduced_layout_never_invents_storage_or_capacity() -> None:
    """Alternate people_app layout extracts available fields and leaves storage/capacity None."""
    html = """
    <html><body>
      <h3>Mettur Reservoir Status - 26/12/2026</h3>
      <div class="card">
        <p>Full Depth: 120.0 ft</p>
        <p>Present Level: 60.2 ft</p>
        <p>Inflow: 190 cusecs</p>
        <p>Outflow: 750 cusecs</p>
      </div>
    </body></html>
    """
    obs, status = parse_mettur_reservoir_html(html, source_url=PEOPLE_APP_METTUR_RESERVOIR_URL)
    assert obs is not None
    assert status == "parsed_reduced_layout"
    assert obs.observation_date == "2026-12-26"
    assert obs.full_depth_ft == 120.0
    assert obs.level_ft == 60.2
    assert obs.inflow_cusecs == 190.0
    assert obs.outflow_cusecs == 750.0
    assert obs.storage_mcft is None
    assert obs.full_capacity_mcft is None
    assert obs.storage_mcm is None
    assert obs.full_capacity_mcm is None
    assert obs.is_full_ars_record() is False


def test_structured_json_and_api_hint_detection() -> None:
    """Parses structured JSON payloads and extracts inline JS API hints for diagnostics."""
    payload = {
        "data": [
            {
                "reservoir_name": "Mettur",
                "date": "2026-12-26",
                "full_depth_ft": 120.0,
                "full_capacity_mcft": 93470,
                "level_ft": 62.0,
                "storage_mcft": 26500,
                "inflow_cusecs": 210,
                "outflow_cusecs": 800,
            }
        ]
    }
    obs, status = parse_mettur_reservoir_json(payload, source_url=PRIMARY_METTUR_RESERVOIR_URL)
    assert obs is not None
    assert status == "parsed_verified"
    assert obs.is_full_ars_record() is True
    assert obs.layout_type == "structured_json"

    js_html = """<html><script>fetch('/ARS/api/reservoir/latest')</script></html>"""
    hints = detect_api_hints(js_html)
    assert "/ARS/api/reservoir/latest" in hints
    obs_none, reason = parse_mettur_reservoir_html(js_html, source_url=PRIMARY_METTUR_RESERVOIR_URL)
    assert obs_none is None
    assert "/ARS/api/reservoir/latest" in reason


def test_connector_prefers_full_ars_over_reduced_people_app(tmp_path: Path) -> None:
    """Connector prefers full ARS table even when reduced people_app appears first."""
    config = _config(tmp_path)
    src = get_source_map()["tn_agrisnet"]
    reduced_html = """
    <html><body><h3>Mettur - 26-12-2026</h3>
    <p>Full Depth: 120 ft</p><p>Level: 60 ft</p><p>Inflow: 100</p><p>Outflow: 500</p>
    </body></html>
    """

    def opener(req: Any, timeout: float = 10.0) -> _MockResponse:
        if req.full_url == PEOPLE_APP_METTUR_RESERVOIR_URL:
            return _MockResponse(reduced_html.encode("utf-8"), status=200)
        return _MockResponse(_VALID_HTML.encode("utf-8"), status=200)

    client = SafeHTTPClient(opener=opener, sleep_fn=lambda _: None)
    connector = MetturReservoirObservationsConnector(
        src,
        client,
        candidate_urls=(PEOPLE_APP_METTUR_RESERVOIR_URL, PRIMARY_METTUR_RESERVOIR_URL),
        persist_raw=False,
    )
    recs = connector.discover(config)
    assert len(recs) == 1
    assert recs[0].source_url == PRIMARY_METTUR_RESERVOIR_URL
    assert recs[0].raw_metadata["observation"]["storage_mcft"] == 26131.0


def test_malformed_ars_table_with_unclosed_tr_tags() -> None:
    """Parses the exact live malformed ARS markup where <tr> appears instead of </tr>."""
    malformed_html = """
    <html><body>
    <table>
      <tr>
        <th>Reservoirs</th>
        <th>Full Depth (Feet)</th>
        <th>Full Capacity (M.Cft.)</th>
        <th>Current Year Level (Feet)</th>
        <th>Current Year Storage (M.Cft.)</th>
        <th>Current Year Inflow (CuSecs)</th>
        <th>Current Year Outflow (CuSecs)</th>
        <th>Last Year Level (Feet)</th>
        <th>Last Year Storage (M.Cft.)</th>
      <tr>
      <tr>
        <td>  mEtTuR  </td>
        <td>120</td>
        <td>93,470</td>
        <td>61.91</td>
        <td>26,131</td>
        <td>228</td>
        <td>1,003</td>
        <td>108.78</td>
        <td>76,688</td>
      <tr>
    </table>
    </body></html>
    """
    obs, status = parse_mettur_reservoir_html(
        malformed_html, source_url=PRIMARY_METTUR_RESERVOIR_URL
    )
    assert obs is not None
    assert obs.observation_date is None
    assert status == "parsed_undated_snapshot"
    assert obs.reservoir_name == "mEtTuR"
    assert obs.full_depth_ft == 120.0
    assert obs.full_capacity_mcft == 93470.0
    assert obs.level_ft == 61.91
    assert obs.storage_mcft == 26131.0
    assert obs.inflow_cusecs == 228.0
    assert obs.outflow_cusecs == 1003.0


def test_mettur_text_outside_table_is_not_parsed_as_ars_row() -> None:
    """Mettur text outside any <table> on ARS page must not create a false measurement."""
    html = """
    <html><body>
      <p>METTUR reservoir level is mentioned here 61.91 ft</p>
    </body></html>
    """
    obs, reason = parse_mettur_reservoir_html(html, source_url=PRIMARY_METTUR_RESERVOIR_URL)
    assert obs is None
    assert "No static HTML tables" in reason


def test_primary_success_is_never_merged_with_different_alternate(tmp_path: Path) -> None:
    """Primary endpoint success returns primary values alone without merging alternate."""
    config = _config(tmp_path)
    src = get_source_map()["tn_agrisnet"]
    alt_html = _VALID_HTML.replace("61.91", "99.99").replace("26,131", "55,555")
    called: list[str] = []

    def opener(req: Any, timeout: float = 10.0) -> _MockResponse:
        called.append(req.full_url)
        if req.full_url == PRIMARY_METTUR_RESERVOIR_URL:
            return _MockResponse(_VALID_HTML.encode("utf-8"), status=200)
        return _MockResponse(alt_html.encode("utf-8"), status=200)

    client = SafeHTTPClient(opener=opener, sleep_fn=lambda _: None)
    connector = MetturReservoirObservationsConnector(src, client, persist_raw=False)
    recs = connector.discover(config)
    assert called == [PRIMARY_METTUR_RESERVOIR_URL]
    assert len(recs) == 1
    assert recs[0].raw_metadata["observation"]["level_ft"] == 61.91
    assert recs[0].raw_metadata["observation"]["storage_mcft"] == 26131.0


def test_retrieval_or_unlabeled_page_date_never_copied_to_observation_date(
    tmp_path: Path,
) -> None:
    """Bare page dates / footers must NOT become observation_date or temporal_coverage."""
    config = _config(tmp_path)
    src = get_source_map()["tn_agrisnet"]
    unlabeled_date_html = """
    <html><body>
      <footer>Page generated 26-12-2026 | Copyright TN</footer>
      <table>
        <tr>
          <th>Reservoirs</th><th>Full Depth (Feet)</th><th>Full Capacity (M.Cft.)</th>
          <th>Current Year Level (Feet)</th><th>Current Year Storage (M.Cft.)</th>
          <th>Current Year Inflow (CuSecs)</th><th>Current Year Outflow (CuSecs)</th>
        </tr>
        <tr>
          <td>METTUR</td><td>120</td><td>93470</td>
          <td>61.91</td><td>26131</td><td>228</td><td>1003</td>
        </tr>
      </table>
    </body></html>
    """

    def opener(req: Any, timeout: float = 10.0) -> _MockResponse:
        return _MockResponse(unlabeled_date_html.encode("utf-8"), status=200)

    client = SafeHTTPClient(opener=opener, sleep_fn=lambda _: None)
    connector = MetturReservoirObservationsConnector(
        src, client, output_dir=tmp_path / "raw" / "hydrology" / "mettur_reservoir"
    )
    recs = connector.discover(config)
    assert len(recs) == 1
    rec = recs[0]
    assert rec.publication_date is None
    assert rec.temporal_coverage is None
    assert rec.raw_metadata["date_status"] == "retrieval_date_only"
    assert rec.raw_metadata["observation"]["observation_date"] is None
    assert rec.raw_metadata["retrieved_at"] is not None
    assert "+" in rec.raw_metadata["retrieved_at"] or rec.raw_metadata["retrieved_at"].endswith("Z")

    quality = validate_discovered_record(rec)
    assert quality.measurement_validation_status == "parsed_undated_snapshot"
    assert quality.validation_status == "WARNING"
    assert any(c["check"] == "temporal_validity" for c in quality.checks)

    gaps = identify_unresolved_gaps(recs)
    readiness = assess_scientific_readiness(recs, [quality], gaps)
    assert readiness["simulation_ready"] is False
    assert any("historical Mettur reservoir" in g for g in readiness["temporal_coverage_gaps"])
