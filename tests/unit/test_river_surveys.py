"""Offline unit tests for Cauvery bathymetry, cross-sections, and derived geometry."""

from __future__ import annotations

import json
import urllib.error
from pathlib import Path
from typing import Any

import pytest

from damsafe.research.bathymetry import (
    CauveryBathymetryConnector,
    parse_bathymetry_csv,
    parse_bathymetry_geojson,
    save_bathymetry_dataset,
)
from damsafe.research.connectors import build_connectors
from damsafe.research.cross_sections import (
    CauveryCrossSectionConnector,
    parse_cross_sections_csv,
    save_cross_section_dataset,
)
from damsafe.research.http_client import SafeHTTPClient
from damsafe.research.mettur_reservoir import FEET_TO_METRES
from damsafe.research.models import (
    PROVENANCE_INTERPOLATED,
    PROVENANCE_SURVEYED,
    PROVENANCE_UNVERIFIED_REFERENCE,
    RECORD_KIND_PORTAL_REFERENCE,
    ResearchConfig,
)
from damsafe.research.readiness import assess_scientific_readiness, identify_unresolved_gaps
from damsafe.research.river_geometry import derive_channel_geometry
from damsafe.research.sources import get_source_map
from damsafe.research.validation import validate_discovered_record


def _cfg(tmp_path: Path) -> ResearchConfig:
    return ResearchConfig(
        project_name="Test River Surveys",
        study_area_name="Mettur Dam - Cauvery River",
        river_basin="Cauvery",
        bbox_epsg4326={"west": 77.7, "south": 11.7, "east": 77.95, "north": 11.9},
        search_queries=[],
        enabled_sources=["cauvery_bathymetry", "cauvery_cross_sections"],
        catalogue_dir=tmp_path / "catalogue",
        raw_base_dir=tmp_path / "raw",
    )


def test_sources_and_connector_factory_wiring() -> None:
    """Both river survey sources register and build their dedicated connectors."""
    src_map = get_source_map()
    assert "cauvery_bathymetry" in src_map
    assert "cauvery_cross_sections" in src_map
    assert "godl" not in src_map["cauvery_bathymetry"].licence.lower()
    assert "godl" not in src_map["cauvery_cross_sections"].licence.lower()

    connectors = build_connectors(["cauvery_bathymetry", "cauvery_cross_sections"])
    assert isinstance(connectors[0], CauveryBathymetryConnector)
    assert isinstance(connectors[1], CauveryCrossSectionConnector)


def test_bathymetry_csv_geojson_and_safeguards(tmp_path: Path) -> None:
    """Parses valid bathymetry, converts ft->m, rejects DSM-derived and WSE-only inputs."""
    csv_text = (
        "lon,lat,bed_elevation (ft),water_surface (ft),survey_date\n"
        "77.80,11.78,600.0,620.0,2024-03-10\n"
        "77.81,11.77,595.0,619.5,2024-03-10\n"
    )
    ds, status = parse_bathymetry_csv(
        csv_text,
        title="Synthetic Bathymetry Fixture",
        source_id="cwc",
        source_url="https://cwc.gov.in/",
        publisher="CWC",
        crs="EPSG:4326",
        vertical_datum="MSL",
    )
    assert ds is not None
    assert status == "parsed_bathymetry"
    assert ds.is_spatially_relevant is True
    assert ds.points[0].bed_elevation_m == pytest.approx(round(600.0 * FEET_TO_METRES, 6))
    assert ds.points[0].water_surface_elevation_m == pytest.approx(round(620.0 * FEET_TO_METRES, 6))

    # Reject DSM-derived bathymetry
    bad_dsm, reason_dsm = parse_bathymetry_csv(
        csv_text,
        title="DSM Bathymetry",
        source_id="nrsc_bhuvan",
        source_url="https://bhuvan-app3.nrsc.gov.in/",
        publisher="NRSC",
        crs="EPSG:4326",
        is_derived_from_dsm=True,
    )
    assert bad_dsm is None
    assert "must NOT be derived" in reason_dsm

    # Reject water-surface-only CSV
    wse_only = "lon,lat,water_surface (m)\n77.80,11.78,190.0\n"
    assert parse_bathymetry_csv(
        wse_only, title="WSE only", source_id="cwc", source_url="https://cwc.gov.in/", publisher="CWC", crs="EPSG:4326"
    )[0] is None

    # GeoJSON parsing
    geojson = json.dumps(
        {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "geometry": {"type": "Point", "coordinates": [77.80, 11.78]},
                    "properties": {"bed_elevation_m": 182.5, "survey_date": "2024-03-10"},
                }
            ],
        }
    )
    gj_ds, gj_status = parse_bathymetry_geojson(
        geojson, title="GJ Bathy", source_id="cwc", source_url="https://cwc.gov.in/", publisher="CWC"
    )
    assert gj_ds is not None
    assert gj_status == "parsed_bathymetry_geojson"

    # Save deduplicates and never overwrites raw file
    raw = csv_text.encode("utf-8")
    jp1, rp1, d1 = save_bathymetry_dataset(ds, raw_bytes=raw, output_dir=tmp_path)
    jp2, rp2, d2 = save_bathymetry_dataset(ds, raw_bytes=b"MUTATED", output_dir=tmp_path)
    assert d1 is False and d2 is True
    assert jp1 == jp2 and rp1 == rp2
    assert rp1.read_bytes() == raw


def test_cross_sections_and_derived_channel_geometry(tmp_path: Path) -> None:
    """Validates cross-sections, rejects synthetic-as-surveyed, derives traceable geometry."""
    xs_csv = (
        "station (m),bed_elevation (m),bank\n"
        "0,10,left\n"
        "10,5,channel\n"
        "20,5,channel\n"
        "30,10,right\n"
    )
    bad_syn, syn_reason = parse_cross_sections_csv(
        xs_csv,
        section_id="XS-SYN",
        source_id="test",
        source_url="https://example.org",
        publisher="Test",
        provenance_class=PROVENANCE_SURVEYED,
        is_synthetic=True,
    )
    assert bad_syn is None
    assert "NEVER be labelled 'surveyed'" in syn_reason

    prof, status = parse_cross_sections_csv(
        xs_csv,
        section_id="XS-01",
        source_id="tn_wrd",
        source_url="https://www.wrd.tn.gov.in/",
        publisher="TNWRD",
        crs="EPSG:32643",
        vertical_datum="MSL",
        survey_date="2024-02-15",
    )
    assert prof is not None
    assert status == "parsed_cross_section"
    assert prof.is_monotonic_stationing is True

    geom = derive_channel_geometry(prof, water_surface_elevation_m=10.0)
    assert geom.provenance_class == PROVENANCE_INTERPOLATED
    assert geom.top_width_m == pytest.approx(30.0)
    assert geom.flow_area_m2 == pytest.approx(100.0)
    assert geom.max_depth_m == pytest.approx(5.0)
    assert geom.source_raw_sha256 == prof.raw_sha256

    jp1, rp1, d1 = save_cross_section_dataset(prof, raw_bytes=xs_csv.encode("utf-8"), output_dir=tmp_path)
    jp2, rp2, d2 = save_cross_section_dataset(prof, raw_bytes=b"MUTATED", output_dir=tmp_path)
    assert d1 is False and d2 is True
    assert jp1 == jp2 and rp1 == rp2


def test_portal_blockers_use_unverified_reference_and_keep_gate3_blocked(tmp_path: Path) -> None:
    """Inaccessible bathymetry/cross-section sources are unverified references, never empirical."""
    cfg = _cfg(tmp_path)

    def opener(req: Any, timeout: float = 10.0) -> Any:
        raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, None)

    client = SafeHTTPClient(opener=opener, sleep_fn=lambda _: None)
    bathy_recs = CauveryBathymetryConnector(get_source_map()["cauvery_bathymetry"], client).discover(cfg)
    xs_recs = CauveryCrossSectionConnector(get_source_map()["cauvery_cross_sections"], client).discover(cfg)
    all_recs = bathy_recs + xs_recs

    for rec in all_recs:
        assert rec.provenance_class == PROVENANCE_UNVERIFIED_REFERENCE
        assert rec.record_kind == RECORD_KIND_PORTAL_REFERENCE
        assert rec.contains_actual_measurements is False
        assert validate_discovered_record(rec).is_empirical_measurement is False

    readiness = assess_scientific_readiness(
        all_recs,
        [validate_discovered_record(r) for r in all_recs],
        identify_unresolved_gaps(all_recs),
    )
    assert readiness["simulation_ready"] is False
    assert "river_bathymetry" in readiness["missing_data_categories"]
    assert "river_cross_sections" in readiness["missing_data_categories"]
    assert "channel_geometry" in readiness["missing_data_categories"]


def test_total_width_vs_wetted_top_width_and_out_of_reach_coords() -> None:
    """Distinguishes total profile width from wetted top width and flags out-of-reach points."""
    xs_csv = (
        "station (m),bed_elevation (m)\n"
        "0,12\n"
        "10,8\n"
        "20,5\n"
        "30,8\n"
        "40,12\n"
    )
    prof, _ = parse_cross_sections_csv(
        xs_csv,
        section_id="XS-PARTIAL",
        source_id="tn_wrd",
        source_url="https://www.wrd.tn.gov.in/",
        publisher="TNWRD",
        crs="EPSG:32643",
        vertical_datum=None,
        stationing_origin="left_bank",
        stationing_direction="left_to_right",
    )
    assert prof is not None
    assert prof.vertical_datum_status == "unverified"
    assert prof.has_both_banks is None
    assert prof.stationing_origin == "left_bank"

    geom = derive_channel_geometry(prof, water_surface_elevation_m=8.0)
    assert geom.total_profile_width_m == pytest.approx(40.0)
    assert geom.top_width_m == pytest.approx(20.0)
    assert geom.flow_area_m2 == pytest.approx(30.0)

    # Point outside Mettur downstream reach
    outside_csv = "lon,lat,bed_elevation (m)\n80.20,13.05,5.0\n"
    outside_ds, _ = parse_bathymetry_csv(
        outside_csv,
        title="Chennai Coast (outside reach)",
        source_id="test",
        source_url="https://example.org",
        publisher="Test",
        crs="EPSG:4326",
    )
    assert outside_ds is not None
    assert outside_ds.is_spatially_relevant is False


def test_offline_recovery_recovers_bathymetry_and_cross_sections(tmp_path: Path) -> None:
    """Offline recovery finds saved bathymetry and cross-sections with SHA-256 verification."""
    from damsafe.research.recovery import recover_local_evidence

    cfg = _cfg(tmp_path)
    bathy_csv = "lon,lat,bed_elevation (m)\n77.80,11.78,180.0\n"
    bds, _ = parse_bathymetry_csv(
        bathy_csv,
        title="Bathy",
        source_id="cwc",
        source_url="https://cwc.gov.in/",
        publisher="CWC",
        crs="EPSG:4326",
    )
    assert bds is not None
    save_bathymetry_dataset(
        bds, raw_bytes=bathy_csv.encode("utf-8"), output_dir=cfg.raw_base_dir / "bathymetry"
    )

    xs_csv = "station (m),bed_elevation (m)\n0,10\n10,5\n20,10\n"
    prof, _ = parse_cross_sections_csv(
        xs_csv,
        section_id="XS-1",
        source_id="tn_wrd",
        source_url="https://www.wrd.tn.gov.in/",
        publisher="TNWRD",
        crs="EPSG:32643",
    )
    assert prof is not None
    save_cross_section_dataset(
        prof,
        raw_bytes=xs_csv.encode("utf-8"),
        output_dir=cfg.raw_base_dir / "scientific" / "river_cross_sections",
    )

    recovered = recover_local_evidence(cfg)
    cats = {r.data_category for r in recovered}
    assert cats == {"river_bathymetry", "river_cross_sections"}
