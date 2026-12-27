"""Scientific readiness assessment and unresolved gap identification.

Enforces DamSafe Gate 3 governance:
Downloading files or discovering bibliographic metadata does NOT make
DamSafe simulation-ready.  Readiness requires verified empirical evidence
for bathymetry, compatible vertical datum, justified breach parameters,
and independent observed data for calibration and validation.
"""

from __future__ import annotations

from typing import Any

from damsafe.research.models import (
    ACCESS_LOCAL_EXISTING,
    EMPIRICAL_PROVENANCE_CLASSES,
    REQUIRED_DATA_CATEGORIES,
    DataQualityEntry,
    DiscoveredRecord,
    UnresolvedDataGap,
    now_iso,
)

#: Categories strictly required before real-world Gate 3 scientific simulation.
_CRITICAL_GATE3_CATEGORIES: frozenset[str] = frozenset(
    {
        "dem_dtm",
        "river_bathymetry",
        "river_cross_sections",
        "reservoir_elevation_storage",
        "dam_engineering_breach",
        "flood_observations",
    }
)


def identify_unresolved_gaps(
    records: list[DiscoveredRecord],
    acquired_categories: set[str] | None = None,
) -> list[UnresolvedDataGap]:
    """Identify genuine missing, blocked, partial, or unverified data gaps."""
    acquired = acquired_categories or set()
    by_category: dict[str, list[DiscoveredRecord]] = {}
    for rec in records:
        by_category.setdefault(rec.data_category, []).append(rec)

    gaps: list[UnresolvedDataGap] = []
    for category in REQUIRED_DATA_CATEGORIES:
        cat_records = by_category.get(category, [])
        local_or_acquired = category in acquired or any(
            r.access_status == ACCESS_LOCAL_EXISTING for r in cat_records
        )
        empirical_records = [
            r for r in cat_records if r.provenance_class in EMPIRICAL_PROVENANCE_CLASSES
        ]
        blockers = sorted(
            {
                r.blocker_reason
                for r in cat_records
                if r.blocker_reason
            }
        )
        sources = sorted({r.source_id for r in cat_records})
        severity = "critical" if category in _CRITICAL_GATE3_CATEGORIES else "high"

        if not cat_records and not local_or_acquired:
            gaps.append(
                UnresolvedDataGap(
                    gap_id=f"gap_{category}",
                    data_category=category,
                    severity=severity,
                    status="missing",
                    description=f"No local, acquired, or discovered dataset available for '{category}'.",
                    affected_sources=sources,
                    impact="Prevents complete physical setup or validation of Mettur Dam–Cauvery model.",
                    recommended_next_step=(
                        "Request official dataset from CWC / TNWRD / India-WRIS or "
                        "conduct peer-reviewed literature extraction."
                    ),
                )
            )
            continue

        if category in ("river_bathymetry", "river_cross_sections", "channel_geometry"):
            if not empirical_records or not local_or_acquired:
                gaps.append(
                    UnresolvedDataGap(
                        gap_id=f"gap_{category}",
                        data_category=category,
                        severity="critical",
                        status="blocked" if blockers else "missing",
                        description=(
                            f"Surveyed submerged '{category}' data for the Cauvery River "
                            "downstream of Mettur Dam are not yet acquired locally."
                        ),
                        affected_sources=sources or ["cwc", "tn_wrd", "india_wris"],
                        blocker_reason="; ".join(blockers) if blockers else None,
                        impact=(
                            "Land-surface DEMs (CartoDEM/COP-DEM/NASADEM) do not measure "
                            "submerged riverbed geometry; SPH and Delft3D FM bed elevations remain unverified."
                        ),
                        recommended_next_step=(
                            "Obtain surveyed cross-sections/bathymetry from TNWRD or CWC, "
                            "or document an explicit scientifically defensible estimation method."
                        ),
                    )
                )
            continue

        if category == "dem_dtm":
            missing_datum = [r for r in cat_records if not r.vertical_datum]
            if missing_datum or not local_or_acquired:
                gaps.append(
                    UnresolvedDataGap(
                        gap_id="gap_dem_vertical_datum",
                        data_category=category,
                        severity="critical",
                        status="unverified",
                        description=(
                            "DEM vertical datum metadata is unverified for local/discovered "
                            "elevation tiles (e.g., Bhuvan CartoDEM vertical datum is null)."
                        ),
                        affected_sources=sources,
                        blocker_reason="; ".join(blockers) if blockers else None,
                        impact="Cannot confirm datum compatibility with reservoir levels or cross-sections.",
                        recommended_next_step=(
                            "Verify authoritative vertical datum documentation (e.g., WGS84/EGM96/EGM2008/MSL) "
                            "before combining elevation datasets."
                        ),
                    )
                )
            continue

        if category in ("dam_engineering_breach", "flood_observations", "gauge_discharge"):
            if not local_or_acquired or blockers:
                gaps.append(
                    UnresolvedDataGap(
                        gap_id=f"gap_{category}",
                        data_category=category,
                        severity=severity,
                        status="blocked" if blockers else "partial",
                        description=(
                            f"Verified local dataset for '{category}' is not acquired; "
                            "only portal references or secondary literature are available."
                        ),
                        affected_sources=sources,
                        blocker_reason="; ".join(blockers) if blockers else None,
                        impact=(
                            "Gate 3 calibration, breach parameterization, and validation "
                            "against real observations remain blocked."
                        ),
                        recommended_next_step=(
                            "Acquire official records via TNWRD/CWC approval or document "
                            "explicit hypothetical scenario assumptions separately from observations."
                        ),
                    )
                )
            continue

        if blockers and not local_or_acquired:
            gaps.append(
                UnresolvedDataGap(
                    gap_id=f"gap_{category}",
                    data_category=category,
                    severity="medium",
                    status="blocked",
                    description=f"Access to '{category}' is gated or incomplete.",
                    affected_sources=sources,
                    blocker_reason="; ".join(blockers),
                    impact="Reduces temporal/spatial coverage for hydrological boundary conditions.",
                    recommended_next_step=(
                        "Complete authenticated portal export manually or provide credentials "
                        "through environment variables where supported."
                    ),
                )
            )

    return gaps


def _is_undated_snapshot(rec: DiscoveredRecord) -> bool:
    return bool(
        isinstance(rec.raw_metadata, dict)
        and (
            rec.raw_metadata.get("date_status") == "retrieval_date_only"
            or rec.raw_metadata.get("parsing_status") == "parsed_undated_snapshot"
        )
    )


def _has_local_evidence(rec: DiscoveredRecord) -> bool:
    return bool(
        rec.access_status == ACCESS_LOCAL_EXISTING
        or rec.is_locally_available
        or rec.is_downloaded
    )


def _records_for_category(
    category: str,
    records: list[DiscoveredRecord],
) -> list[DiscoveredRecord]:
    """Return records containing actual evidence relevant to *category*.

    A parsed Mettur reservoir snapshot (stored under ``historical_reservoir_levels``)
    also provides partial evidence for ``inflow_outflow`` and
    ``reservoir_elevation_storage`` when those fields were actually parsed.
    """
    matched: list[DiscoveredRecord] = []
    for rec in records:
        if rec.data_category == category:
            matched.append(rec)
            continue
        obs = rec.raw_metadata.get("observation") if isinstance(rec.raw_metadata, dict) else None
        if not isinstance(obs, dict):
            continue
        if category == "inflow_outflow" and (
            obs.get("inflow_cusecs") is not None or obs.get("outflow_cusecs") is not None
        ):
            matched.append(rec)
        elif category == "reservoir_elevation_storage" and (
            obs.get("level_ft") is not None and obs.get("storage_mcft") is not None
        ):
            matched.append(rec)
    return matched


def _dedup_evidence_records(records: list[DiscoveredRecord]) -> list[DiscoveredRecord]:
    """Deduplicate evidence records representing the same underlying raw artifact."""
    seen: set[str] = set()
    unique: list[DiscoveredRecord] = []
    for rec in records:
        meta = rec.raw_metadata if isinstance(rec.raw_metadata, dict) else {}
        sha = meta.get("raw_sha256") or meta.get("sha256_checksum")
        key = f"sha:{rec.source_id}:{sha}" if sha else f"id:{rec.record_id}"
        if key in seen:
            continue
        seen.add(key)
        unique.append(rec)
    return unique


def _evaluate_category_evidence(
    category: str,
    records: list[DiscoveredRecord],
    acquired_categories: set[str],
) -> dict[str, Any]:
    """Classify a single category as ``missing``, ``partial``, or ``sufficient``."""
    cat_records = _dedup_evidence_records(_records_for_category(category, records))
    local_recs = [r for r in cat_records if _has_local_evidence(r)]
    has_local = bool(local_recs) or (category in acquired_categories)

    record_ids = [r.record_id for r in (local_recs or cat_records)]
    provenances = sorted({r.provenance_class for r in (local_recs or cat_records)})

    local_flags = [r.is_local_basin for r in (local_recs or cat_records)]
    if not local_flags:
        spatial_rel = "unknown"
    elif all(local_flags):
        spatial_rel = "local_basin"
    elif any(local_flags):
        spatial_rel = "mixed"
    else:
        spatial_rel = "non_local"

    known_limitations: list[str] = []
    remaining_requirements: list[str] = []
    temporal_validity = "missing"
    state = "missing"

    if not local_recs and category not in acquired_categories:
        state = "missing"
        remaining_requirements.append(
            f"Acquire verified local dataset for '{category}'."
        )
        if cat_records:
            known_limitations.append(
                "Only remote/portal/catalogue references exist locally; no verified file acquired."
            )
    elif category == "dem_dtm":
        has_verified_datum = any(
            bool(r.vertical_datum) for r in local_recs
        )
        is_dsm_only = all(
            r.provenance_class == "remotely_sensed" for r in local_recs
        )
        temporal_validity = "not_applicable"
        if has_verified_datum and not is_dsm_only:
            state = "sufficient"
        else:
            state = "partial"
            if is_dsm_only:
                known_limitations.append(
                    "Remotely sensed surface model (e.g. CartoDEM DSM) is NOT bare-earth DTM or submerged bathymetry."
                )
            if not has_verified_datum:
                known_limitations.append("Vertical datum is unverified in raster metadata.")
            remaining_requirements.extend(
                [
                    "Verify authoritative vertical datum metadata.",
                    "Confirm bare-earth DTM suitability and supplement with surveyed riverbed bathymetry.",
                ]
            )
    elif category == "historical_reservoir_levels":
        dated_local = [
            r
            for r in local_recs
            if r.temporal_coverage is not None
            and r.publication_date is not None
            and not _is_undated_snapshot(r)
        ]
        if len(dated_local) >= 2:
            state = "sufficient"
            temporal_validity = "dated_verified"
        else:
            state = "partial"
            temporal_validity = (
                "dated_verified" if len(dated_local) == 1 else "retrieval_date_only_undated"
            )
            known_limitations.append(
                "Only a single reservoir snapshot exists (undated snapshots must NOT count as historical time-series points)."
            )
            remaining_requirements.append(
                "Acquire multi-date, officially dated historical Mettur reservoir water-level time series."
            )
    elif category == "inflow_outflow":
        dated_local = [
            r
            for r in local_recs
            if r.temporal_coverage is not None
            and r.publication_date is not None
            and not _is_undated_snapshot(r)
        ]
        if len(dated_local) >= 2:
            state = "sufficient"
            temporal_validity = "dated_verified"
        else:
            state = "partial"
            temporal_validity = (
                "dated_verified" if len(dated_local) == 1 else "retrieval_date_only_undated"
            )
            known_limitations.append(
                "Single inflow/outflow snapshot is NOT a historical hydrograph or downstream Cauvery gauge discharge."
            )
            remaining_requirements.append(
                "Acquire dated inflow/outflow hydrographs covering relevant flood events."
            )
    elif category == "reservoir_elevation_storage":
        # A single snapshot level-storage pair or incomplete (<3 pt) table
        # is NEVER a complete elevation-storage curve.
        def _is_complete_eac(rec: DiscoveredRecord) -> bool:
            if rec.data_category != "reservoir_elevation_storage":
                return False
            if rec.provenance_class not in EMPIRICAL_PROVENANCE_CLASSES:
                return False
            if not rec.contains_actual_measurements:
                return False
            meta = rec.raw_metadata if isinstance(rec.raw_metadata, dict) else {}
            eac_table = meta.get("eac_table")
            if isinstance(eac_table, dict):
                return bool(eac_table.get("is_complete_curve") is True)
            return True

        has_curve_dataset = any(_is_complete_eac(r) for r in local_recs)
        if has_curve_dataset:
            state = "sufficient"
            temporal_validity = "not_applicable"
        else:
            state = "partial"
            temporal_validity = (
                "retrieval_date_only_undated"
                if any(_is_undated_snapshot(r) for r in local_recs)
                else "not_applicable"
            )
            known_limitations.append(
                "Only a single level-storage pair (plus full depth/capacity) is available; NOT a complete elevation-storage curve."
            )
            remaining_requirements.append(
                "Acquire authoritative Mettur/Stanley Reservoir elevation-area-capacity curve from CWC/TNWRD."
            )
    elif category == "scientific_publication":
        state = "partial" if local_recs or category in acquired_categories else "missing"
        temporal_validity = "not_applicable"
        known_limitations.append(
            "Secondary literature supports methodology/context only; does not replace empirical hydraulic inputs."
        )
        remaining_requirements.append(
            "Verify DOI, basin relevance, and empirical provenance before citing as site evidence."
        )
    else:
        empirical_local = [
            r
            for r in local_recs
            if r.provenance_class in EMPIRICAL_PROVENANCE_CLASSES
            and r.contains_actual_measurements
        ]
        if empirical_local:
            state = "sufficient"
            temporal_validity = (
                "dated_verified"
                if any(r.temporal_coverage is not None and not _is_undated_snapshot(r) for r in empirical_local)
                else "retrieval_date_only_undated"
            )
        else:
            state = "partial"
            temporal_validity = "missing"
            known_limitations.append(
                f"Local artifact exists for '{category}' without verified empirical measurement evidence."
            )
            remaining_requirements.append(
                f"Verify provenance, units, datum, and empirical completeness for '{category}'."
            )

    return {
        "category": category,
        "evidence_state": state,
        "record_ids": record_ids,
        "local_file_available": has_local,
        "provenance": provenances,
        "temporal_validity": temporal_validity,
        "spatial_relevance": spatial_rel,
        "known_limitations": known_limitations,
        "remaining_requirements": remaining_requirements,
    }


def assess_scientific_readiness(
    records: list[DiscoveredRecord],
    quality_entries: list[DataQualityEntry],
    gaps: list[UnresolvedDataGap],
    *,
    acquired_log: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compute an honest, Gate-3-aware scientific readiness assessment."""
    log_entries = acquired_log or []
    # Acquisition-log entries alone do NOT prove a file exists locally;
    # only categories backed by verifiable local records are counted.
    acquired_categories = {
        r.data_category
        for r in records
        if r.is_locally_available or r.is_downloaded or r.access_status == ACCESS_LOCAL_EXISTING
    }

    category_evidence: dict[str, dict[str, Any]] = {
        cat: _evaluate_category_evidence(cat, records, acquired_categories)
        for cat in REQUIRED_DATA_CATEGORIES
    }
    sufficient_categories = sorted(
        cat for cat, info in category_evidence.items() if info["evidence_state"] == "sufficient"
    )
    partial_evidence_categories = {
        cat: info for cat, info in category_evidence.items() if info["evidence_state"] == "partial"
    }
    missing_categories = sorted(
        cat for cat, info in category_evidence.items() if info["evidence_state"] == "missing"
    )
    available_categories = sorted(sufficient_categories)

    # Vertical datum compatibility across elevation-related records.
    datums = sorted(
        {
            str(r.vertical_datum).strip()
            for r in records
            if r.data_category
            in (
                "dem_dtm",
                "river_bathymetry",
                "river_cross_sections",
                "reservoir_elevation_storage",
                "historical_reservoir_levels",
            )
            and r.vertical_datum
        }
    )
    unverified_datum_count = sum(
        1
        for r in records
        if r.data_category
        in ("dem_dtm", "river_bathymetry", "river_cross_sections")
        and not r.vertical_datum
    )
    if len(datums) <= 1 and unverified_datum_count == 0 and datums:
        datum_status = "compatible"
    elif len(datums) > 1:
        datum_status = "mixed_datums_conversion_required"
    else:
        datum_status = "unverified"

    has_sufficient_dem = "dem_dtm" in sufficient_categories
    has_bathymetry = (
        "river_bathymetry" in sufficient_categories
        or "river_cross_sections" in sufficient_categories
    )
    has_breach = "dam_engineering_breach" in sufficient_categories
    has_observations = (
        "flood_observations" in sufficient_categories
        or "gauge_discharge" in sufficient_categories
    )
    critical_gaps = [g for g in gaps if g.severity == "critical"]

    # Strict Gate 3 rule: NEVER mark simulation-ready from partial evidence or downloaded files.
    simulation_ready = bool(
        has_sufficient_dem
        and has_bathymetry
        and has_breach
        and has_observations
        and datum_status == "compatible"
        and len(critical_gaps) == 0
    )

    spatial_gaps: list[str] = []
    if not has_bathymetry:
        spatial_gaps.append(
            "No surveyed submerged channel bathymetry or cross-sections for downstream Cauvery reach."
        )
    if not any(
        r.is_local_basin and r.data_category == "scientific_publication" for r in records
    ):
        spatial_gaps.append(
            "Limited or no peer-reviewed dam-break inundation publications specific to Mettur Dam."
        )

    dated_reservoir_records = [
        r
        for r in records
        if r.data_category == "historical_reservoir_levels"
        and r.temporal_coverage is not None
        and r.publication_date is not None
        and not _is_undated_snapshot(r)
    ]

    temporal_gaps: list[str] = []
    if not dated_reservoir_records:
        temporal_gaps.append(
            "Missing multi-year historical Mettur reservoir water-level time series."
        )
    if "inflow_outflow" not in sufficient_categories:
        temporal_gaps.append("Missing historical inflow/outflow hydrographs for boundary conditions.")
    if "rainfall_catchment" not in sufficient_categories:
        temporal_gaps.append("Missing catchment rainfall time series for flood-routing context.")

    return {
        "assessed_at": now_iso(),
        "simulation_ready": simulation_ready,
        "gate3_status": "ready_for_review" if simulation_ready else "blocked_missing_evidence",
        "governance_note": (
            "Datasets downloaded or discovered do NOT automatically make DamSafe "
            "simulation-ready. Gate 3 requires verified bathymetry, compatible vertical "
            "datum, justified breach parameters, and real validation observations."
        ),
        "available_data_categories": available_categories,
        "sufficient_evidence_categories": sufficient_categories,
        "partial_evidence_categories": partial_evidence_categories,
        "missing_data_categories": missing_categories,
        "category_evidence": category_evidence,
        "discovered_record_count": len(records),
        "acquired_file_count": sum(1 for e in log_entries if e.get("status") == "acquired"),
        "data_quality_summary": {
            "total": len(quality_entries),
            "pass": sum(1 for e in quality_entries if e.validation_status == "PASS"),
            "warning": sum(1 for e in quality_entries if e.validation_status == "WARNING"),
            "fail": sum(1 for e in quality_entries if e.validation_status == "FAIL"),
        },
        "spatial_coverage_gaps": spatial_gaps,
        "temporal_coverage_gaps": temporal_gaps,
        "vertical_datum_compatibility": {
            "status": datum_status,
            "observed_datums": datums,
            "unverified_elevation_records": unverified_datum_count,
        },
        "hydrodynamic_model_input_readiness": {
            "dualsphysics_ready": False,
            "delft3d_fm_ready": False,
            "blockers": [
                "Surveyed bathymetry / cross-sections missing or unverified",
                "Vertical datum consistency unverified across datasets",
                "Breach parameters not officially verified",
            ]
            if not simulation_ready
            else [],
        },
        "calibration_and_validation_readiness": {
            "ready": False,
            "has_observed_flood_extents": "flood_observations" in sufficient_categories,
            "has_gauge_discharge_series": "gauge_discharge" in sufficient_categories,
            "note": (
                "No independent observed Mettur flood high-water marks or verified "
                "gauge calibration series acquired yet."
            ),
        },
        "unresolved_gap_count": len(gaps),
        "critical_gap_count": len(critical_gaps),
    }
