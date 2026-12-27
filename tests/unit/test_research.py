"""Unit tests for the DamSafe Scientific Data Research subsystem.

All tests run offline using temporary directories, synthetic fixtures, and
mocked HTTP responses.  No real network requests or credentials are used.
"""

from __future__ import annotations

import io
import json
import urllib.error
from pathlib import Path
from typing import Any

import pytest

from damsafe.cli import main
from damsafe.research.catalogue import ResearchCatalogue
from damsafe.research.connectors import (
    CopernicusCDSEConnector,
    NASAEarthdataCMRConnector,
    ScientificLiteratureConnector,
    TNAgrisnetConnector,
)
from damsafe.research.extraction import (
    classify_basin_locality,
    extract_html_tables,
    extract_markdown_tables,
    extract_measurements,
    extract_methodologies,
    extract_publication_metadata,
    extract_uncertainty_mentions,
    reconstruct_openalex_abstract,
)
from damsafe.research.http_client import SafeHTTPClient, validate_http_url
from damsafe.research.models import (
    ACCESS_AUTH_REQUIRED,
    ACCESS_PUBLIC_OPEN,
    PROVENANCE_ESTIMATED,
    PROVENANCE_PUBLISHED_SECONDARY,
    PROVENANCE_REMOTELY_SENSED,
    PROVENANCE_SURVEYED,
    DiscoveredRecord,
    ResearchConfig,
    storage_dir_for_category,
)
from damsafe.research.readiness import assess_scientific_readiness, identify_unresolved_gaps
from damsafe.research.sources import SOURCE_REGISTRY, get_source_map
from damsafe.research.validation import is_licence_permitted, validate_discovered_record
from damsafe.research.workflow import get_research_status, run_acquire, run_discover


class _MockResponse:
    """Minimal context-manager HTTP response stub for urllib opener mocking."""

    def __init__(
        self,
        body: bytes,
        status: int = 200,
        headers: dict[str, str] | None = None,
    ) -> None:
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


def _sample_config(tmp_path: Path) -> ResearchConfig:
    return ResearchConfig(
        project_name="Test Research",
        study_area_name="Mettur Dam - Cauvery River",
        river_basin="Cauvery",
        bbox_epsg4326={"west": 77.70, "south": 11.70, "east": 77.95, "north": 11.90},
        search_queries=["Mettur Dam Cauvery dam break"],
        enabled_sources=["copernicus_cdse", "nasa_earthdata", "scientific_literature", "tn_agrisnet"],
        catalogue_dir=tmp_path / "catalogue",
        raw_base_dir=tmp_path / "raw",
        max_retries=2,
        backoff_base_s=0.0,
    )


# ---------------------------------------------------------------------------
# Sources & models
# ---------------------------------------------------------------------------

def test_all_required_sources_registered() -> None:
    """All 10 requested agency/repository sources exist in SOURCE_REGISTRY."""
    ids = {s.source_id for s in SOURCE_REGISTRY}
    expected = {
        "nrsc_bhuvan",
        "cwc",
        "india_wris",
        "tn_wrd",
        "tn_agrisnet",
        "survey_of_india",
        "copernicus_cdse",
        "usgs_earthexplorer",
        "nasa_earthdata",
        "scientific_literature",
    }
    assert expected.issubset(ids)


def test_storage_dir_routing(tmp_path: Path) -> None:
    """Data categories route into the four required raw folders."""
    assert storage_dir_for_category("dem_dtm", tmp_path) == tmp_path / "scientific"
    assert storage_dir_for_category("inflow_outflow", tmp_path) == tmp_path / "hydrology"
    assert storage_dir_for_category("river_bathymetry", tmp_path) == tmp_path / "bathymetry"
    assert storage_dir_for_category("flood_observations", tmp_path) == tmp_path / "observations"


def test_research_config_validation() -> None:
    """Invalid bounding boxes are rejected."""
    with pytest.raises(ValueError, match="west"):
        ResearchConfig.from_dict(
            {"bbox_epsg4326": {"west": 78.0, "south": 11.0, "east": 77.0, "north": 12.0}}
        )


# ---------------------------------------------------------------------------
# SafeHTTPClient: scheme guard, retries, blockers, resume, no-overwrite
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "unsafe_url",
    [
        "file:///etc/passwd",
        "ftp://example.org/data.zip",
        "javascript:alert(1)",
        "data:text/plain;base64,SGVsbG8=",
        "/relative/path",
    ],
)
def test_url_scheme_validation_rejects_unsafe_schemes(tmp_path: Path, unsafe_url: str) -> None:
    """Only http/https URLs with a host are accepted; unsafe schemes never hit opener."""
    assert validate_http_url("http://example.org/data") == "http://example.org/data"
    assert validate_http_url("https://example.org/data") == "https://example.org/data"

    with pytest.raises(ValueError, match="Unsupported URL scheme"):
        validate_http_url(unsafe_url)

    with pytest.raises(ValueError, match="URL missing host"):
        validate_http_url("https://")

    called = False

    def fail_if_called(req: Any, timeout: float = 10.0) -> _MockResponse:
        nonlocal called
        called = True
        raise AssertionError("opener must not be called for unsafe URLs")

    client = SafeHTTPClient(opener=fail_if_called, sleep_fn=lambda _: None)
    with pytest.raises(ValueError, match="Unsupported URL scheme"):
        client.request(unsafe_url)
    with pytest.raises(ValueError, match="Unsupported URL scheme"):
        client.download_file(unsafe_url, tmp_path / "should_not_exist.bin")
    assert called is False


def test_http_client_retries_transient_then_succeeds() -> None:
    """Transient HTTP 503 is retried and succeeds on next attempt."""
    calls: list[str] = []

    def opener(req: Any, timeout: float = 10.0) -> _MockResponse:
        calls.append(req.full_url)
        if len(calls) == 1:
            raise urllib.error.HTTPError(req.full_url, 503, "Service Unavailable", {}, None)
        return _MockResponse(b'{"ok": true}', status=200)

    client = SafeHTTPClient(max_retries=2, backoff_base_s=0.0, opener=opener, sleep_fn=lambda _: None)
    data, resp = client.get_json("https://example.org/api")
    assert data == {"ok": True}
    assert resp.attempts == 2
    assert not resp.blocked


def test_http_client_reports_403_blocker_without_retry() -> None:
    """HTTP 403 is returned immediately as a blocker without bypassing or retrying."""
    calls: list[str] = []

    def opener(req: Any, timeout: float = 10.0) -> _MockResponse:
        calls.append(req.full_url)
        raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, None)

    client = SafeHTTPClient(max_retries=3, backoff_base_s=0.0, opener=opener, sleep_fn=lambda _: None)
    resp = client.request("https://example.org/protected")
    assert resp.blocked is True
    assert resp.status == 403
    assert len(calls) == 1


def test_http_client_resumable_download_and_no_overwrite(tmp_path: Path) -> None:
    """Resumes from existing .part file using Range header and refuses overwrite."""
    dest = tmp_path / "dataset.txt"
    part = dest.with_suffix(".txt.part")
    part.write_bytes(b"hello ")
    seen_ranges: list[str | None] = []

    def opener(req: Any, timeout: float = 10.0) -> _MockResponse:
        seen_ranges.append(req.get_header("Range"))
        return _MockResponse(b"world", status=206)

    client = SafeHTTPClient(opener=opener, sleep_fn=lambda _: None)
    res = client.download_file("https://example.org/dataset.txt", dest, resume=True)
    assert res.status == "acquired"
    assert res.resumed_from_bytes == 6
    assert seen_ranges == ["bytes=6-"]
    assert dest.read_bytes() == b"hello world"
    assert not part.exists()

    # Second call preserves existing file without overwriting or re-fetching.
    res2 = client.download_file("https://example.org/dataset.txt", dest, resume=True)
    assert res2.status == "already_exists"
    assert len(seen_ranges) == 1


# ---------------------------------------------------------------------------
# Research extraction
# ---------------------------------------------------------------------------

def test_extraction_openalex_basin_measurements_tables() -> None:
    """Extracts abstract, locality flag, methodology, measurements, uncertainty, tables."""
    abstract = reconstruct_openalex_abstract(
        {"Mettur": [0], "Dam": [1], "discharge": [2], "reached": [3], "2500": [4], "m3/s.": [5]}
    )
    assert abstract == "Mettur Dam discharge reached 2500 m3/s."

    _, basin, local, flag = classify_basin_locality(
        "Dam-break study of Teton Dam in USA.", target_basin="Cauvery"
    )
    assert local is False
    assert basin == "Teton"
    assert flag == "non_local_basin_reference_only"

    extraction = extract_publication_metadata(
        title="Hydrodynamic modelling of Mettur Dam using Delft3D FM and SPH",
        abstract=(
            "Cauvery River flow reached 2500 m3/s with storage of 93.47 TMC. "
            "Model uncertainty showed RMSE of 0.45 m."
        ),
        doi="10.1000/test-doi",
        authors=["A. Rao", "B. Kumar"],
        publication_year=2024,
        venue="Journal of Hydrology Test",
        raw_html_or_text="<table><tr><th>Station</th><th>Level</th></tr><tr><td>Mettur</td><td>120 ft</td></tr></table>",
    )
    assert extraction.is_local_basin is True
    assert "Delft3D FM" in extraction.methodology
    assert "SPH" in extraction.methodology
    assert len(extraction.measurements) >= 2
    assert len(extraction.uncertainty_mentions) == 1
    assert len(extraction.extracted_tables) == 1
    assert extraction.extracted_tables[0]["rows"] == [["Mettur", "120 ft"]]

    md_tables = extract_markdown_tables(
        "| Gauge | Discharge |\n| --- | --- |\n| Mettur | 1200 |"
    )
    assert len(md_tables) == 1
    assert extract_html_tables("<table><tr><td>only one row</td></tr></table>") == []
    assert extract_measurements("Depth was 12.5 metres.")[0]["value"] == 12.5
    assert extract_methodologies("HEC-RAS and Froehlich breach model") == [
        "HEC-RAS",
        "Froehlich Breach Equation",
    ]
    assert len(extract_uncertainty_mentions("Bias was +5% during calibration.")) == 1


# ---------------------------------------------------------------------------
# Scientific validation
# ---------------------------------------------------------------------------

def test_validation_rejects_unjustified_dsm_bathymetry() -> None:
    """Submerged bathymetry derived from land DSM without method FAILs validation."""
    rec = DiscoveredRecord(
        record_id="bad_bathy",
        source_id="copernicus_cdse",
        title="Estimated bathymetry from DSM",
        data_category="river_bathymetry",
        provenance_class=PROVENANCE_ESTIMATED,
        publisher="Test",
        source_url="https://example.org",
        is_submerged_bathymetry_derived_from_dsm=True,
        bathymetry_method=None,
    )
    entry = validate_discovered_record(rec)
    assert entry.validation_status == "FAIL"
    assert entry.is_empirical_measurement is False
    assert any("without an explicit scientifically defensible method" in i for i in entry.issues)


def test_validation_flags_breach_and_non_local_and_licence() -> None:
    """Unverified breach params, non-local basins, and unknown licences warn clearly."""
    rec = DiscoveredRecord(
        record_id="lit_nonlocal",
        source_id="scientific_literature",
        title="Teton Dam breach",
        data_category="dam_engineering_breach",
        provenance_class=PROVENANCE_PUBLISHED_SECONDARY,
        publisher="Journal",
        source_url="https://example.org",
        download_url="https://example.org/paper.pdf",
        licence="proprietary-all-rights-reserved",
        contains_unverified_breach_params=True,
        is_local_basin=False,
    )
    entry = validate_discovered_record(rec)
    assert entry.validation_status == "WARNING"
    assert is_licence_permitted("CC-BY-4.0")[0] is True
    assert is_licence_permitted("proprietary-all-rights-reserved")[0] is False


# ---------------------------------------------------------------------------
# Connectors & end-to-end mocked workflow
# ---------------------------------------------------------------------------

def test_connectors_with_mocked_apis(tmp_path: Path) -> None:
    """Copernicus STAC, NASA CMR, OpenAlex/Crossref, and TN Agrisnet parse responses."""
    config = _sample_config(tmp_path)
    src_map = get_source_map()

    def opener(req: Any, timeout: float = 10.0) -> _MockResponse:
        url = req.full_url
        if "stac.dataspace.copernicus.eu" in url:
            payload = {
                "features": [
                    {
                        "id": "COP-DEM_GLO-30_N11_E077",
                        "collection": "copernicus-dem",
                        "bbox": [77.0, 11.0, 78.0, 12.0],
                        "properties": {"title": "COP-DEM N11 E077", "datetime": "2023-01-01T00:00:00Z"},
                        "assets": {"data": {"href": "https://example.org/copdem.tif"}},
                    }
                ]
            }
            return _MockResponse(json.dumps(payload).encode("utf-8"))
        if "cmr.earthdata.nasa.gov" in url:
            payload = {
                "feed": {
                    "entry": [
                        {
                            "id": "G12345",
                            "title": "NASADEM_HGT_n11e077",
                            "time_start": "2000-02-11T00:00:00Z",
                            "links": [{"rel": "http://esipfed.org/ns/fedsearch/1.1/data#", "href": "https://example.org/nasadem.zip"}],
                        }
                    ]
                }
            }
            return _MockResponse(json.dumps(payload).encode("utf-8"))
        if "api.openalex.org" in url:
            payload = {
                "results": [
                    {
                        "id": "https://openalex.org/W1",
                        "title": "Mettur Dam Cauvery flood study",
                        "doi": "https://doi.org/10.1234/mettur",
                        "publication_year": 2024,
                        "abstract_inverted_index": {"Cauvery": [0], "flood": [1], "depth": [2], "3": [3], "metres.": [4]},
                        "authorships": [{"author": {"display_name": "R. Devi"}}],
                        "primary_location": {"license": "cc-by-4.0", "source": {"display_name": "Hydrology J"}},
                        "open_access": {"is_oa": True, "oa_url": "https://example.org/mettur.pdf"},
                    }
                ]
            }
            return _MockResponse(json.dumps(payload).encode("utf-8"))
        if "api.crossref.org" in url:
            return _MockResponse(json.dumps({"message": {"items": []}}).encode("utf-8"))
        if "tnagrisnet.tn.gov.in" in url:
            html = "<table><tr><th>Dam</th><th>Level</th></tr><tr><td>Mettur Dam</td><td>61.91 ft</td></tr></table>"
            return _MockResponse(html.encode("utf-8"))
        return _MockResponse(b"{}")

    client = SafeHTTPClient(opener=opener, sleep_fn=lambda _: None)

    cdse = CopernicusCDSEConnector(src_map["copernicus_cdse"], client).discover(config)
    assert len(cdse) == 1
    assert cdse[0].access_status == ACCESS_AUTH_REQUIRED

    nasa = NASAEarthdataCMRConnector(src_map["nasa_earthdata"], client).discover(config)
    assert len(nasa) == 2

    lit = ScientificLiteratureConnector(src_map["scientific_literature"], client).discover(config)
    assert len(lit) == 1
    assert lit[0].is_local_basin is True
    assert lit[0].access_status == ACCESS_PUBLIC_OPEN

    agri = TNAgrisnetConnector(src_map["tn_agrisnet"], client).discover(config)
    assert len(agri) == 1
    assert agri[0].raw_metadata["mettur_rows"] == [["Mettur Dam", "61.91 ft"]]


def test_discover_acquire_dedup_and_gate3_not_ready(tmp_path: Path) -> None:
    """End-to-end discover -> acquire deduplicates and never marks Gate 3 ready prematurely."""
    config = _sample_config(tmp_path)
    pdf_bytes = b"%PDF-1.4 mock open access paper\n%%EOF"

    def opener(req: Any, timeout: float = 10.0) -> _MockResponse:
        url = req.full_url
        if "api.openalex.org" in url:
            payload = {
                "results": [
                    {
                        "id": "https://openalex.org/W1",
                        "title": "Hydrodynamic dam-break flood inundation modelling of Mettur Dam",
                        "doi": "https://doi.org/10.1/a",
                        "publication_year": 2024,
                        "abstract_inverted_index": {
                            "Hydrodynamic": [0],
                            "flood": [1],
                            "routing": [2],
                            "simulation": [3],
                            "of": [4, 15],
                            "Mettur": [5],
                            "Dam": [6],
                            "on": [7],
                            "the": [8],
                            "Cauvery": [9],
                            "River": [10],
                            "using": [11],
                            "HEC-RAS": [12],
                            "and": [13],
                            "discharge": [14],
                            "2500": [16],
                            "m3/s.": [17],
                        },
                        "authorships": [],
                        "primary_location": {"license": "cc-by-4.0", "source": {"display_name": "J1"}},
                        "open_access": {"is_oa": True, "oa_url": "https://example.org/p1.pdf"},
                    },
                    {
                        "id": "https://openalex.org/W2",
                        "title": "Dam-break inundation simulation duplicate copy for Cauvery River",
                        "doi": "https://doi.org/10.1/b",
                        "publication_year": 2024,
                        "abstract_inverted_index": {
                            "Hydrodynamic": [0],
                            "inundation": [1],
                            "simulation": [2],
                            "of": [3],
                            "Mettur": [4],
                            "Dam": [5],
                            "Cauvery": [6],
                            "River": [7],
                            "discharge": [8],
                            "routing.": [9],
                        },
                        "authorships": [],
                        "primary_location": {"license": "cc-by-4.0", "source": {"display_name": "J2"}},
                        "open_access": {"is_oa": True, "oa_url": "https://example.org/p2.pdf"},
                    },
                ]
            }
            return _MockResponse(json.dumps(payload).encode("utf-8"))
        if "api.crossref.org" in url:
            return _MockResponse(json.dumps({"message": {"items": []}}).encode("utf-8"))
        if url.endswith(".pdf"):
            return _MockResponse(pdf_bytes, status=200)
        return _MockResponse(b"{}")

    client = SafeHTTPClient(opener=opener, sleep_fn=lambda _: None)

    disc = run_discover(config, sources=["scientific_literature"], refresh=True, http_client=client)
    assert disc["record_count"] == 2
    assert disc["simulation_ready"] is False

    acq = run_acquire(config, sources=["scientific_literature"], http_client=client)
    assert acq["counts"].get("acquired") == 1
    assert acq["counts"].get("duplicate") == 1

    status = get_research_status(catalogue_dir=config.catalogue_dir)
    assert status["catalogue_exists"] is True
    assert status["readiness_assessment"]["simulation_ready"] is False

    cat = ResearchCatalogue(catalogue_dir=config.catalogue_dir)
    assert cat.source_registry_path.exists()
    assert cat.acquisition_log_path.exists()
    assert cat.data_quality_path.exists()
    assert cat.unresolved_gaps_path.exists()


def test_readiness_refuses_simulation_ready_with_only_dem() -> None:
    """Having a DEM alone never makes DamSafe Gate 3 simulation-ready."""
    rec = DiscoveredRecord(
        record_id="dem1",
        source_id="nrsc_bhuvan",
        title="CartoDEM",
        data_category="dem_dtm",
        provenance_class=PROVENANCE_REMOTELY_SENSED,
        publisher="NRSC",
        source_url="https://bhuvan-app3.nrsc.gov.in/data/download/",
        access_status="local_existing",
        vertical_datum=None,
    )
    entry = validate_discovered_record(rec)
    gaps = identify_unresolved_gaps([rec], acquired_categories={"dem_dtm"})
    readiness = assess_scientific_readiness([rec], [entry], gaps)
    assert readiness["simulation_ready"] is False
    assert readiness["gate3_status"] == "blocked_missing_evidence"
    assert readiness["hydrodynamic_model_input_readiness"]["dualsphysics_ready"] is False
    assert readiness["hydrodynamic_model_input_readiness"]["delft3d_fm_ready"] is False


def test_cli_research_dry_run_and_status(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """CLI supports discover --dry-run and status with JSON output."""
    cfg_path = tmp_path / "cfg.json"
    cfg_path.write_text(json.dumps(_sample_config(tmp_path).to_dict()), encoding="utf-8")

    rc = main(["research", "discover", "--config", str(cfg_path), "--dry-run", "--log-format", "json"])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["mode"] == "dry_run"

    rc2 = main(
        [
            "research",
            "status",
            "--catalogue-dir",
            str(tmp_path / "catalogue"),
            "--log-format",
            "json",
        ]
    )
    assert rc2 == 0
    out2 = json.loads(capsys.readouterr().out)
    assert out2["catalogue_exists"] is False


def test_unused_imports_guard() -> None:
    """Empirical classification requires BOTH empirical provenance AND actual measurements."""
    from damsafe.research.models import RECORD_KIND_MEASUREMENT_RECORD

    rec = DiscoveredRecord(
        record_id="obs1",
        source_id="cwc",
        title="Surveyed cross-section",
        data_category="river_cross_sections",
        provenance_class=PROVENANCE_SURVEYED,
        publisher="CWC",
        source_url="https://cwc.gov.in/",
        horizontal_crs="EPSG:32643",
        vertical_datum="MSL",
        units="metres",
        spatial_coverage={"crs": "EPSG:32643", "station": "Mettur downstream"},
        temporal_coverage={"start": "2024-01-01", "end": "2024-01-01"},
        record_kind=RECORD_KIND_MEASUREMENT_RECORD,
        contains_actual_measurements=True,
    )
    assert validate_discovered_record(rec).is_empirical_measurement is True


def test_portal_only_cwc_and_india_wris_not_empirical() -> None:
    """CWC and India-WRIS portal-only records are NEVER classified as empirical measurements."""
    from damsafe.research.connectors import PortalBlockerConnector

    src_map = get_source_map()
    client = SafeHTTPClient(opener=lambda *a, **kw: None, sleep_fn=lambda _: None)

    for source_id in ("cwc", "india_wris"):
        connector = PortalBlockerConnector(src_map[source_id], client)
        recs = connector.discover(
            ResearchConfig(
                project_name="Test",
                study_area_name="Mettur Dam - Cauvery River",
                river_basin="Cauvery",
                bbox_epsg4326={"west": 77.7, "south": 11.7, "east": 77.95, "north": 11.9},
                search_queries=[],
                enabled_sources=[source_id],
            )
        )
        assert len(recs) == 1
        rec = recs[0]
        assert rec.source_supports_category is True
        assert rec.contains_actual_measurements is False
        assert rec.is_downloaded is False
        assert rec.is_locally_available is False
        entry = validate_discovered_record(rec)
        assert entry.is_empirical_measurement is False
        assert entry.measurement_validation_status == "unverified_portal_only"
        assert entry.validation_status == "WARNING"


def test_ecological_paper_not_hydraulic_input() -> None:
    """Biodiversity/ecological paper mentioning Mettur/Cauvery scores low and is excluded."""
    from damsafe.research.extraction import classify_publication_relevance
    from damsafe.research.models import RELEVANCE_ECOLOGICAL_CONTEXT

    cat, score, usage = classify_publication_relevance(
        title="Endemic fish biodiversity of the Cauvery River near Mettur",
        abstract="Survey of aquatic biodiversity and species diversity in Western Ghats.",
        is_local_basin=True,
    )
    assert cat == RELEVANCE_ECOLOGICAL_CONTEXT
    assert score <= 0.15
    assert "do NOT use" in usage


def test_file_integrity_checks_pdf_html_and_geotiff(tmp_path: Path) -> None:
    """Detects HTML disguised as PDF, truncated PDF, invalid GeoTIFF, and valid files."""
    from damsafe.research.integrity import verify_file_integrity

    html_pdf = tmp_path / "fake.pdf"
    html_pdf.write_bytes(b"<!DOCTYPE html><html><body>Access denied</body></html>")
    res_html = verify_file_integrity(html_pdf, expected_format=".pdf")
    assert res_html.is_valid is False
    assert res_html.detected_format == "html_disguised_as_pdf"

    trunc_pdf = tmp_path / "truncated.pdf"
    trunc_pdf.write_bytes(b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n")
    res_trunc = verify_file_integrity(trunc_pdf, expected_format=".pdf")
    assert res_trunc.is_valid is False
    assert res_trunc.detected_format == "truncated_pdf"

    valid_pdf = tmp_path / "good.pdf"
    valid_pdf.write_bytes(b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF\n")
    assert verify_file_integrity(valid_pdf, expected_format=".pdf").is_valid is True

    bad_tif = tmp_path / "bad.tif"
    bad_tif.write_bytes(b"NOT A TIFF FILE")
    res_tif = verify_file_integrity(bad_tif, expected_format=".tif")
    assert res_tif.is_valid is False
    assert res_tif.detected_format == "invalid_geotiff"

    good_tif = tmp_path / "good.tif"
    good_tif.write_bytes(b"II*\x00" + b"\x00" * 16)
    assert verify_file_integrity(good_tif, expected_format=".tif").is_valid is True

    empty = tmp_path / "empty.pdf"
    empty.write_bytes(b"")
    assert verify_file_integrity(empty, expected_format=".pdf").detected_format == "empty"


def test_http_client_retries_429_and_does_not_retry_400() -> None:
    """HTTP 429 is retried (respecting Retry-After); HTTP 400 is never retried."""
    sleeps: list[float] = []
    calls_429 = 0

    def opener_429(req: Any, timeout: float = 10.0) -> _MockResponse:
        nonlocal calls_429
        calls_429 += 1
        if calls_429 == 1:
            raise urllib.error.HTTPError(
                req.full_url, 429, "Too Many Requests", {"Retry-After": "1"}, None
            )
        return _MockResponse(b'{"ok": true}', status=200)

    client_429 = SafeHTTPClient(
        max_retries=2, backoff_base_s=0.0, opener=opener_429, sleep_fn=sleeps.append
    )
    data, resp = client_429.get_json("https://example.org/rate-limited")
    assert data == {"ok": True}
    assert resp.attempts == 2
    assert sleeps == [1.0]

    calls_400 = 0

    def opener_400(req: Any, timeout: float = 10.0) -> _MockResponse:
        nonlocal calls_400
        calls_400 += 1
        raise urllib.error.HTTPError(req.full_url, 400, "Bad Request", {}, None)

    client_400 = SafeHTTPClient(
        max_retries=3, backoff_base_s=0.0, opener=opener_400, sleep_fn=sleeps.append
    )
    resp_400 = client_400.request("https://example.org/bad")
    assert resp_400.status == 400
    assert calls_400 == 1


def test_invalid_measurement_units_fail_validation() -> None:
    """Invalid measurement units cause validation FAIL and block empirical status."""
    from damsafe.research.models import RECORD_KIND_MEASUREMENT_RECORD

    rec = DiscoveredRecord(
        record_id="bad_units",
        source_id="cwc",
        title="Bad units series",
        data_category="gauge_discharge",
        provenance_class=PROVENANCE_SURVEYED,
        publisher="CWC",
        source_url="https://cwc.gov.in/",
        units="bananas_per_fortnight",
        record_kind=RECORD_KIND_MEASUREMENT_RECORD,
        contains_actual_measurements=True,
    )
    entry = validate_discovered_record(rec)
    assert entry.validation_status == "FAIL"
    assert entry.is_empirical_measurement is False
    assert entry.measurement_validation_status == "invalid_units"


def test_offline_discover_generates_readiness_and_summary_reports(tmp_path: Path) -> None:
    """Offline discover regenerates all 7 reports including readiness JSON and summary MD."""
    config = _sample_config(tmp_path)
    cat = ResearchCatalogue(catalogue_dir=config.catalogue_dir)
    cat.save_catalogue(
        [
            DiscoveredRecord(
                record_id="cwc_portal",
                source_id="cwc",
                title="CWC Portal",
                data_category="reservoir_elevation_storage",
                provenance_class=PROVENANCE_ESTIMATED,
                publisher="CWC",
                source_url="https://cwc.gov.in/",
                record_kind="portal_reference",
                source_supports_category=True,
                contains_actual_measurements=False,
            )
        ],
        study_area_name=config.study_area_name,
        river_basin=config.river_basin,
        bbox_epsg4326=config.bbox_epsg4326,
    )
    summary = run_discover(config, offline=True)
    assert summary["mode"] == "discover_offline"
    assert summary["simulation_ready"] is False
    assert cat.readiness_report_path.exists()
    assert cat.summary_markdown_path.exists()
    md = cat.summary_markdown_path.read_text(encoding="utf-8")
    assert "Verified empirical measurements | 0" in md


def test_logging_handles_closed_stream_gracefully() -> None:
    """Logging must not raise ValueError when a previously captured stream is closed."""
    from damsafe.core.logging import get_logger, setup_logging

    buf = io.StringIO()
    setup_logging(level="INFO", stream=buf)
    buf.close()
    setup_logging(level="INFO")
    get_logger("test_closed_stream").info("safe log message after stream closed")


def test_empirical_evidence_strict_rules() -> None:
    """Abstracts, unparsed HTML, missing units, and missing attribution cannot be empirical."""
    from damsafe.research.models import (
        PROVENANCE_DIRECTLY_OBSERVED,
        RECORD_KIND_MEASUREMENT_RECORD,
        RECORD_KIND_PUBLICATION_REFERENCE,
    )

    pub_abs = DiscoveredRecord(
        record_id="pub_abs",
        source_id="scientific_literature",
        title="Cauvery discharge study",
        data_category="gauge_discharge",
        provenance_class=PROVENANCE_PUBLISHED_SECONDARY,
        publisher="Hydrology Journal",
        source_url="https://doi.org/10.1000/test",
        abstract="Observed discharge reached 2500 m3/s at Mettur.",
        units="m3/s",
        record_kind=RECORD_KIND_PUBLICATION_REFERENCE,
        contains_actual_measurements=False,
    )
    e_pub = validate_discovered_record(pub_abs)
    assert e_pub.is_empirical_measurement is False
    assert e_pub.measurement_validation_status == "unverified_secondary"

    unparsed = DiscoveredRecord(
        record_id="agrisnet_unparsed",
        source_id="tn_agrisnet",
        title="Tamil Nadu Agrisnet Reservoir Report (Mettur Row Not Parsed)",
        data_category="historical_reservoir_levels",
        provenance_class=PROVENANCE_DIRECTLY_OBSERVED,
        publisher="TN Agriculture",
        source_url="https://www.tnagrisnet.tn.gov.in/home/reservoir",
        raw_metadata={"tables_found": 0},
        contains_actual_measurements=True,
        units="ft",
    )
    e_html = validate_discovered_record(unparsed)
    assert e_html.is_empirical_measurement is False
    assert e_html.measurement_validation_status == "unverified_unparsed_html"

    missing_units = DiscoveredRecord(
        record_id="no_units",
        source_id="cwc",
        title="Gauge reading without units",
        data_category="gauge_discharge",
        provenance_class=PROVENANCE_DIRECTLY_OBSERVED,
        publisher="CWC",
        source_url="https://cwc.gov.in/",
        spatial_coverage={"station": "Mettur"},
        record_kind=RECORD_KIND_MEASUREMENT_RECORD,
        contains_actual_measurements=True,
        units=None,
    )
    e_units = validate_discovered_record(missing_units)
    assert e_units.is_empirical_measurement is False
    assert e_units.measurement_validation_status == "missing_units"

    missing_attr = DiscoveredRecord(
        record_id="no_attr",
        source_id="cwc",
        title="Gauge reading without source attribution",
        data_category="gauge_discharge",
        provenance_class=PROVENANCE_DIRECTLY_OBSERVED,
        publisher="",
        source_url="",
        spatial_coverage={"station": "Mettur"},
        units="m3/s",
        record_kind=RECORD_KIND_MEASUREMENT_RECORD,
        contains_actual_measurements=True,
    )
    e_attr = validate_discovered_record(missing_attr)
    assert e_attr.is_empirical_measurement is False
    assert e_attr.measurement_validation_status == "missing_source_attribution"


def test_tn_agrisnet_legacy_mettur_rows_fallback_and_no_fabrication(tmp_path: Path) -> None:
    """TNAgrisnetConnector falls back for mettur_rows and never fabricates rows when absent."""
    config = _sample_config(tmp_path)
    src = get_source_map()["tn_agrisnet"]

    def empty_opener(req: Any, timeout: float = 10.0) -> _MockResponse:
        return _MockResponse(b"<html><body>No tables</body></html>", status=200)

    client_empty = SafeHTTPClient(opener=empty_opener, sleep_fn=lambda _: None)
    recs_empty = TNAgrisnetConnector(src, client_empty).discover(config)
    assert len(recs_empty) == 1
    assert "mettur_rows" not in recs_empty[0].raw_metadata
    assert recs_empty[0].contains_actual_measurements is False
    assert validate_discovered_record(recs_empty[0]).is_empirical_measurement is False
