"""Regression tests for verifiable local evidence recovery and offline discovery."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from damsafe.data.registry import DatasetRegistry
from damsafe.research.catalogue import ResearchCatalogue
from damsafe.research.models import (
    PROVENANCE_ESTIMATED,
    AcquisitionRecord,
    DiscoveredRecord,
    ResearchConfig,
)
from damsafe.research.recovery import recover_local_evidence
from damsafe.research.workflow import run_discover


def _cfg(tmp_path: Path) -> ResearchConfig:
    return ResearchConfig(
        project_name="Recovery Test",
        study_area_name="Mettur Dam - Cauvery River",
        river_basin="Cauvery",
        bbox_epsg4326={"west": 77.7, "south": 11.7, "east": 77.95, "north": 11.9},
        search_queries=[],
        enabled_sources=["nrsc_bhuvan", "tn_agrisnet"],
        catalogue_dir=tmp_path / "data" / "metadata" / "scientific_research",
        raw_base_dir=tmp_path / "data" / "raw",
    )


def _create_bhuvan_dem(tmp_path: Path, content: bytes = b"II*\x00mockdem") -> tuple[Path, str]:
    dem_path = tmp_path / "data" / "raw" / "dem" / "bhuvan" / "extracted" / "cdnc43f.tif"
    dem_path.parent.mkdir(parents=True, exist_ok=True)
    dem_path.write_bytes(content)
    registry = DatasetRegistry(metadata_dir=tmp_path / "data" / "metadata")
    meta = registry.register(
        file_path=dem_path,
        data_category="dem",
        provenance=PROVENANCE_ESTIMATED,
        dataset_name="Bhuvan CartoDEM - cdnc43f",
        original_source="NRSC Bhuvan (Project / CartoDEM Version-3 R1)",
        source_url="https://bhuvan-app3.nrsc.gov.in/data/download/",
        horizontal_crs="EPSG:4326",
        vertical_datum=None,
        spatial_resolution_m=32.0,
    )
    return dem_path, meta.sha256_checksum


def _create_mettur_snapshot(tmp_path: Path) -> tuple[Path, str]:
    mettur_dir = tmp_path / "data" / "raw" / "hydrology" / "mettur_reservoir"
    mettur_dir.mkdir(parents=True, exist_ok=True)
    raw_html = b"<table><tr><td>METTUR</td></tr></table>"
    raw_sha = hashlib.sha256(raw_html).hexdigest()
    html_path = mettur_dir / f"mettur_undated_{raw_sha[:8]}.html"
    json_path = mettur_dir / f"mettur_undated_{raw_sha[:8]}.json"
    html_path.write_bytes(raw_html)
    payload = {
        "observation_date": None,
        "reservoir_name": "METTUR",
        "level_ft": 61.91,
        "storage_mcft": 26131.0,
        "inflow_cusecs": 228.0,
        "outflow_cusecs": 1003.0,
        "full_depth_ft": 120.0,
        "full_capacity_mcft": 93470.0,
        "source_id": "tn_agrisnet",
        "source_url": "https://tnagriculture.in/ARS/home/reservoir/",
        "publisher": "Department of Agriculture / WRD, Government of Tamil Nadu",
        "retrieved_at": "2026-12-26T09:59:39+00:00",
        "raw_sha256": raw_sha,
        "licence": "Open Data",
        "parsing_status": "parsed_undated_snapshot",
        "dedup_key": f"tn_agrisnet:undated:{raw_sha[:12]}:mettur",
    }
    json_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return json_path, raw_sha


def test_offline_discovery_recovers_bhuvan_and_mettur_idempotently(tmp_path: Path) -> None:
    """Offline discovery recovers local Bhuvan DEM + Mettur snapshot with IDs, hashes, and no duplicates."""
    cfg = _cfg(tmp_path)
    _, dem_sha = _create_bhuvan_dem(tmp_path)
    _, mettur_sha = _create_mettur_snapshot(tmp_path)

    # First offline run
    s1 = run_discover(cfg, offline=True)
    assert s1["record_count"] == 2
    assert s1["simulation_ready"] is False

    cat = ResearchCatalogue(catalogue_dir=cfg.catalogue_dir)
    recs = {r.record_id: r for r in cat.load_records()}
    bhuvan_id = f"bhuvan_local_{dem_sha[:12]}"
    assert bhuvan_id in recs
    assert recs[bhuvan_id].raw_metadata["sha256_checksum"] == dem_sha
    assert recs[bhuvan_id].is_locally_available is True

    mettur_recs = [r for r in recs.values() if r.source_id == "tn_agrisnet"]
    assert len(mettur_recs) == 1
    assert mettur_recs[0].raw_metadata["raw_sha256"] == mettur_sha
    assert mettur_recs[0].raw_metadata["date_status"] == "retrieval_date_only"
    assert mettur_recs[0].publication_date is None

    readiness = cat.load_catalogue()["readiness_assessment"]
    assert "dem_dtm" in readiness["partial_evidence_categories"]
    assert "historical_reservoir_levels" in readiness["partial_evidence_categories"]
    assert readiness["simulation_ready"] is False

    # Second offline run must be idempotent
    s2 = run_discover(cfg, offline=True)
    assert s2["record_count"] == 2
    assert {r.record_id for r in cat.load_records()} == set(recs.keys())


def test_missing_raw_file_and_log_only_are_not_reported_available(tmp_path: Path) -> None:
    """Acquisition logs alone or deleted raw files never count as locally available evidence."""
    cfg = _cfg(tmp_path)
    cat = ResearchCatalogue(catalogue_dir=cfg.catalogue_dir)
    cat.append_acquisitions(
        [
            AcquisitionRecord(
                record_id="ghost_pdf",
                source_id="scientific_literature",
                data_category="scientific_publication",
                status="acquired",
                source_url="https://example.org/ghost.pdf",
                local_path=str(tmp_path / "data" / "raw" / "scientific" / "does_not_exist.pdf"),
                sha256_checksum="a" * 64,
            )
        ]
    )

    # Register a Bhuvan file then remove it to simulate missing raw file.
    dem_path, _ = _create_bhuvan_dem(tmp_path)
    dem_path.unlink()

    recovered = recover_local_evidence(cfg, acq_log=cat.load_acquisition_log())
    assert recovered == []

    summary = run_discover(cfg, offline=True)
    assert summary["record_count"] == 0
    readiness = cat.load_catalogue()["readiness_assessment"]
    assert "scientific_publication" in readiness["missing_data_categories"]
    assert "dem_dtm" in readiness["missing_data_categories"]
    assert readiness["simulation_ready"] is False


def test_existing_unrelated_records_survive_offline_recovery(tmp_path: Path) -> None:
    """Existing catalogue records from other sources are preserved during offline discovery."""
    cfg = _cfg(tmp_path)
    _create_bhuvan_dem(tmp_path)
    cat = ResearchCatalogue(catalogue_dir=cfg.catalogue_dir)
    cat.save_catalogue(
        [
            DiscoveredRecord(
                record_id="cwc_portal_keep",
                source_id="cwc",
                title="CWC Portal",
                data_category="gauge_discharge",
                provenance_class=PROVENANCE_ESTIMATED,
                publisher="CWC",
                source_url="https://cwc.gov.in/",
                record_kind="portal_reference",
                source_supports_category=True,
                contains_actual_measurements=False,
            )
        ],
        study_area_name=cfg.study_area_name,
        river_basin=cfg.river_basin,
        bbox_epsg4326=cfg.bbox_epsg4326,
    )
    summary = run_discover(cfg, offline=True)
    assert summary["record_count"] == 2
    ids = {r.record_id for r in cat.load_records()}
    assert "cwc_portal_keep" in ids


def test_duplicate_inferred_date_json_is_corrected_and_deduplicated(tmp_path: Path) -> None:
    """Older JSON with inferred date sharing raw_sha256 with undated HTML is corrected to undated."""
    cfg = _cfg(tmp_path)
    mettur_dir = tmp_path / "data" / "raw" / "hydrology" / "mettur_reservoir"
    mettur_dir.mkdir(parents=True, exist_ok=True)
    raw_html = (
        b"<table><tr><th>Reservoirs</th><th>Full Depth (Feet)</th>"
        b"<th>Full Capacity (M.Cft.)</th><th>Current Year Level (Feet)</th>"
        b"<th>Current Year Storage (M.Cft.)</th><th>Current Year Inflow (CuSecs)</th>"
        b"<th>Current Year Outflow (CuSecs)</th></tr>"
        b"<tr><td>METTUR</td><td>120</td><td>93470</td><td>61.91</td>"
        b"<td>26131</td><td>228</td><td>1003</td></tr></table>"
    )
    raw_sha = hashlib.sha256(raw_html).hexdigest()
    base = {
        "reservoir_name": "METTUR",
        "level_ft": 61.91,
        "storage_mcft": 26131.0,
        "inflow_cusecs": 228.0,
        "outflow_cusecs": 1003.0,
        "full_depth_ft": 120.0,
        "full_capacity_mcft": 93470.0,
        "source_id": "tn_agrisnet",
        "source_url": "https://tnagriculture.in/ARS/home/reservoir/",
        "publisher": "Department of Agriculture / WRD, Government of Tamil Nadu",
        "raw_sha256": raw_sha,
        "licence": "Open Data",
    }

    # Older file with falsely inferred observation_date="2026-12-26"
    (mettur_dir / f"mettur_2026-12-26_{raw_sha[:8]}.html").write_bytes(raw_html)
    (mettur_dir / f"mettur_2026-12-26_{raw_sha[:8]}.json").write_text(
        json.dumps(
            {
                **base,
                "observation_date": "2026-12-26",
                "retrieved_at": "2026-12-26T09:57:02+00:00",
                "parsing_status": "parsed_verified",
                "dedup_key": "tn_agrisnet:2026-12-26:mettur",
            }
        ),
        encoding="utf-8",
    )
    # Newer undated snapshot with same raw_sha256
    (mettur_dir / f"mettur_undated_{raw_sha[:8]}.html").write_bytes(raw_html)
    (mettur_dir / f"mettur_undated_{raw_sha[:8]}.json").write_text(
        json.dumps(
            {
                **base,
                "observation_date": None,
                "retrieved_at": "2026-12-26T09:59:39+00:00",
                "parsing_status": "parsed_undated_snapshot",
                "dedup_key": f"tn_agrisnet:undated:{raw_sha[:12]}:mettur",
            }
        ),
        encoding="utf-8",
    )

    summary = run_discover(cfg, offline=True)
    assert summary["record_count"] == 1
    assert summary["simulation_ready"] is False

    cat = ResearchCatalogue(catalogue_dir=cfg.catalogue_dir)
    recs = cat.load_records()
    assert len(recs) == 1
    rec = recs[0]
    assert rec.publication_date is None
    assert rec.temporal_coverage is None
    assert rec.raw_metadata["date_status"] == "retrieval_date_only"
    assert rec.measurement_validation_status == "parsed_undated_snapshot"
    assert rec.raw_metadata["observation"]["observation_date"] is None
    assert rec.raw_metadata["raw_sha256"] == raw_sha
    assert len(rec.raw_metadata.get("duplicate_raw_files", [])) == 2

    readiness = cat.load_catalogue()["readiness_assessment"]
    partial = readiness["partial_evidence_categories"]
    for cat_name in (
        "historical_reservoir_levels",
        "inflow_outflow",
        "reservoir_elevation_storage",
    ):
        assert cat_name in partial
        assert partial[cat_name]["evidence_state"] == "partial"
        assert partial[cat_name]["temporal_validity"] == "retrieval_date_only_undated"

    # Both immutable raw HTML/JSON files still exist on disk untouched.
    assert (mettur_dir / f"mettur_2026-12-26_{raw_sha[:8]}.html").exists()
    assert (mettur_dir / f"mettur_undated_{raw_sha[:8]}.html").exists()

    # Repeated offline discovery is idempotent.
    summary2 = run_discover(cfg, offline=True)
    assert summary2["record_count"] == 1
