"""Dataset-specific scientific validation for research discovery & acquisition.

Enforces integrity rules from DamSafe governance:
- Strictly distinguishes all 7 scientific provenance classes.
- Never allows estimated/interpolated/hypothetical inputs to be treated as
  directly observed or surveyed measurements.
- Flags land-surface DSM/DEM products used as submerged bathymetry unless an
  explicit scientifically defensible method is documented.
- Flags unverified breach dimensions, formation times, riverbed elevations,
  or calibration observations.
- Validates licence compatibility prior to automated download.
"""

from __future__ import annotations

from typing import Any

from damsafe.research.models import (
    DEFAULT_ALLOWED_LICENCES,
    EMPIRICAL_PROVENANCE_CLASSES,
    PROVENANCE_ESTIMATED,
    PROVENANCE_HYPOTHETICAL,
    PROVENANCE_INTERPOLATED,
    PROVENANCE_REMOTELY_SENSED,
    PROVENANCE_SURVEYED,
    RECORD_KIND_CATALOGUE_ENTRY,
    RECORD_KIND_PORTAL_REFERENCE,
    RECORD_KIND_PUBLICATION_REFERENCE,
    RELEVANCE_ECOLOGICAL_CONTEXT,
    RELEVANCE_UNRELATED_NONLOCAL,
    DataQualityEntry,
    DiscoveredRecord,
)

STATUS_PASS: str = "PASS"
STATUS_WARNING: str = "WARNING"
STATUS_FAIL: str = "FAIL"

#: Recognized physical/hydraulic measurement units (case-insensitive substring match).
VALID_MEASUREMENT_UNIT_TOKENS: tuple[str, ...] = (
    "m",
    "metre",
    "meter",
    "ft",
    "feet",
    "km",
    "mm",
    "cm",
    "m3/s",
    "m³/s",
    "cumec",
    "cusec",
    "tmc",
    "bcm",
    "mcft",
    "m/s",
    "ft/s",
    "km2",
    "km²",
    "ha",
    "hour",
    "hr",
    "min",
    "sec",
    "deg",
    "degree",
)


def validate_measurement_units(units: str | None) -> tuple[bool, str]:
    """Validate that declared measurement units are recognized physical units."""
    if not units or not units.strip():
        return True, "No units declared."
    u_low = units.strip().lower()
    if any(tok in u_low for tok in VALID_MEASUREMENT_UNIT_TOKENS):
        return True, f"Units '{units}' recognized."
    return False, f"Unrecognized or invalid measurement units: '{units}'."

#: Categories requiring empirical observation/survey for calibration/validation.
_OBSERVATION_CATEGORIES: frozenset[str] = frozenset(
    {
        "gauge_discharge",
        "flood_observations",
        "river_bathymetry",
        "river_cross_sections",
    }
)


def is_licence_permitted(
    licence: str | None,
    allowed_licences: list[str] | frozenset[str] | None = None,
) -> tuple[bool, str]:
    """Check whether *licence* matches the permitted open-licence list."""
    if not licence or not licence.strip():
        return False, "Licence is missing or unspecified; manual review required before download."
    allowed = (
        {item.lower().strip() for item in allowed_licences}
        if allowed_licences is not None
        else set(DEFAULT_ALLOWED_LICENCES)
    )
    lic_l = licence.lower().strip()
    for token in allowed:
        if token in lic_l:
            return True, f"Licence '{licence}' matches permitted token '{token}'."
    return (
        False,
        f"Licence '{licence}' is not in the configured open-licence allowlist.",
    )


def validate_discovered_record(
    record: DiscoveredRecord,
    *,
    allowed_licences: list[str] | frozenset[str] | None = None,
) -> DataQualityEntry:
    """Validate a single :class:`DiscoveredRecord` using dataset-specific rules."""
    checks: list[dict[str, Any]] = []
    warnings: list[str] = []
    issues: list[str] = []

    # Strict empirical measurement classification:
    # A portal URL, catalogue entry, publication reference, or unparsed HTML
    # page is NEVER an empirical measurement even if its agency collects real
    # observations.  Genuine empirical measurements require verifiable values,
    # valid non-empty units, source attribution, and spatial/location context.
    is_non_data_ref = record.record_kind in (
        RECORD_KIND_PORTAL_REFERENCE,
        RECORD_KIND_CATALOGUE_ENTRY,
        RECORD_KIND_PUBLICATION_REFERENCE,
    )
    has_units = bool(record.units and record.units.strip())
    units_ok, units_msg = validate_measurement_units(record.units)
    if has_units and not units_ok:
        issues.append(units_msg)
        checks.append({"check": "measurement_units", "status": STATUS_FAIL, "message": units_msg})

    has_source_attribution = bool(
        (record.publisher and record.publisher.strip())
        or (record.source_url and record.source_url.strip())
    )
    has_location_context = bool(
        record.spatial_coverage
        or (
            isinstance(record.raw_metadata, dict)
            and (
                record.raw_metadata.get("mettur_rows")
                or record.raw_metadata.get("measurements")
            )
        )
    )
    is_unparsed_html = bool(
        (isinstance(record.raw_metadata, dict) and record.raw_metadata.get("tables_found") == 0)
        or "row not parsed" in record.title.lower()
    )

    if record.contains_actual_measurements and not has_units:
        msg = "Measurement record is missing units; cannot verify as empirical measurement."
        warnings.append(msg)
        checks.append({"check": "measurement_units", "status": STATUS_WARNING, "message": msg})
    if record.contains_actual_measurements and not has_source_attribution:
        msg = "Measurement record is missing source attribution (publisher/source_url)."
        warnings.append(msg)
        checks.append({"check": "source_attribution", "status": STATUS_WARNING, "message": msg})

    is_empirical = bool(
        not is_non_data_ref
        and not is_unparsed_html
        and record.contains_actual_measurements
        and record.provenance_class in EMPIRICAL_PROVENANCE_CLASSES
        and has_units
        and units_ok
        and has_source_attribution
        and has_location_context
    )

    is_undated_snapshot = bool(
        isinstance(record.raw_metadata, dict)
        and (
            record.raw_metadata.get("date_status") == "retrieval_date_only"
            or record.raw_metadata.get("parsing_status") == "parsed_undated_snapshot"
        )
    )

    if is_empirical and is_undated_snapshot:
        meas_status = "parsed_undated_snapshot"
        msg = (
            "Undated reservoir snapshot: observation_date is missing "
            "(date_status='retrieval_date_only'). Measurement authenticity is "
            "preserved, but this record MUST NOT be counted as a dated historical "
            "observation or time-series point."
        )
        warnings.append(msg)
        checks.append({"check": "temporal_validity", "status": STATUS_WARNING, "message": msg})
    elif is_empirical:
        meas_status = "verified_empirical"
    elif is_unparsed_html:
        meas_status = "unverified_unparsed_html"
    elif record.record_kind == RECORD_KIND_PORTAL_REFERENCE:
        meas_status = "unverified_portal_only"
    elif record.record_kind == RECORD_KIND_CATALOGUE_ENTRY:
        meas_status = "unverified_metadata_only"
    elif record.record_kind == RECORD_KIND_PUBLICATION_REFERENCE:
        meas_status = "unverified_secondary"
    elif has_units and not units_ok:
        meas_status = "invalid_units"
    elif record.contains_actual_measurements and not has_units:
        meas_status = "missing_units"
    elif record.contains_actual_measurements and not has_source_attribution:
        meas_status = "missing_source_attribution"
    else:
        meas_status = record.measurement_validation_status

    if record.record_kind == RECORD_KIND_PORTAL_REFERENCE:
        msg = (
            "Portal URL reference only: does not contain actual measurements "
            "or an acquired dataset."
        )
        warnings.append(msg)
        checks.append({"check": "empirical_measurement", "status": STATUS_WARNING, "message": msg})
    elif record.data_category in _OBSERVATION_CATEGORIES and not is_empirical:
        msg = (
            f"Category '{record.data_category}' has provenance "
            f"'{record.provenance_class}' without verified empirical measurements. "
            "Must NOT be presented as a field measurement."
        )
        warnings.append(msg)
        checks.append({"check": "provenance_class", "status": STATUS_WARNING, "message": msg})
    else:
        checks.append(
            {
                "check": "provenance_class",
                "status": STATUS_PASS,
                "message": f"Provenance explicitly recorded as '{record.provenance_class}'.",
            }
        )

    # 2. Submerged bathymetry vs land-surface DSM guard.
    if record.is_submerged_bathymetry_derived_from_dsm:
        if not record.bathymetry_method or not record.bathymetry_method.strip():
            msg = (
                "Submerged bathymetry is flagged as derived from a land-surface DSM "
                "without an explicit scientifically defensible method."
            )
            issues.append(msg)
            checks.append({"check": "bathymetry_method", "status": STATUS_FAIL, "message": msg})
        else:
            msg = (
                "Bathymetry derived from land-surface DSM using documented method: "
                f"{record.bathymetry_method} (must remain tagged estimated/interpolated)."
            )
            warnings.append(msg)
            checks.append({"check": "bathymetry_method", "status": STATUS_WARNING, "message": msg})
    elif record.data_category == "dem_dtm" and record.provenance_class == PROVENANCE_REMOTELY_SENSED:
        msg = (
            "Remotely sensed land-surface DEM/DSM does NOT capture submerged "
            "riverbed bathymetry under standing water."
        )
        warnings.append(msg)
        checks.append({"check": "dsm_bathymetry_warning", "status": STATUS_WARNING, "message": msg})

    # 3. Breach parameter fabrication guard.
    if record.contains_unverified_breach_params:
        msg = (
            "Record references breach dimensions or formation times without "
            "official engineering verification; treat as hypothetical/estimated only."
        )
        warnings.append(msg)
        checks.append({"check": "breach_params", "status": STATUS_WARNING, "message": msg})

    if (
        record.data_category == "dam_engineering_breach"
        and record.provenance_class in (PROVENANCE_ESTIMATED, PROVENANCE_HYPOTHETICAL)
    ):
        msg = (
            "Dam breach parameters are estimated/hypothetical and cannot satisfy "
            "Gate 3 real-world validation requirements on their own."
        )
        warnings.append(msg)
        checks.append({"check": "breach_provenance", "status": STATUS_WARNING, "message": msg})

    # 4. River-basin locality & hydraulic relevance check for publications.
    rel_cat = record.extraction.relevance_category if record.extraction else None
    rel_score = record.extraction.hydraulic_relevance_score if record.extraction else None
    if rel_cat in (RELEVANCE_ECOLOGICAL_CONTEXT, RELEVANCE_UNRELATED_NONLOCAL):
        msg = (
            f"Publication classified as '{rel_cat}' (hydraulic relevance score={rel_score}); "
            "do NOT count as hydraulic modelling or validation input."
        )
        warnings.append(msg)
        checks.append({"check": "publication_relevance", "status": STATUS_WARNING, "message": msg})
    if not record.is_local_basin:
        msg = (
            "Record pertains to a non-local river basin or unverified location; "
            "flag as contextual/reference-only evidence, not Mettur-specific input."
        )
        warnings.append(msg)
        checks.append({"check": "basin_locality", "status": STATUS_WARNING, "message": msg})

    # 5. Spatial & vertical datum metadata check for geospatial datasets.
    if record.data_category in (
        "dem_dtm",
        "river_bathymetry",
        "river_cross_sections",
        "channel_geometry",
    ):
        if not record.horizontal_crs:
            msg = "Horizontal CRS is missing/unverified (never assumed)."
            warnings.append(msg)
            checks.append({"check": "horizontal_crs", "status": STATUS_WARNING, "message": msg})
        if not record.vertical_datum:
            msg = (
                "Vertical datum is missing/unverified. Cannot verify compatibility "
                "across DEM, bathymetry, and reservoir level datasets."
            )
            warnings.append(msg)
            checks.append({"check": "vertical_datum", "status": STATUS_WARNING, "message": msg})
        if (
            record.data_category == "river_bathymetry"
            and record.provenance_class not in (PROVENANCE_SURVEYED, PROVENANCE_INTERPOLATED)
        ):
            msg = (
                f"Bathymetry record has provenance '{record.provenance_class}'; "
                "surveyed or explicitly documented interpolated bathymetry is required."
            )
            warnings.append(msg)
            checks.append({"check": "bathymetry_provenance", "status": STATUS_WARNING, "message": msg})

    # 6. Licence check for downloadable assets.
    if record.download_url:
        permitted, lic_msg = is_licence_permitted(record.licence, allowed_licences)
        checks.append(
            {
                "check": "licence",
                "status": STATUS_PASS if permitted else STATUS_WARNING,
                "message": lic_msg,
            }
        )
        if not permitted:
            warnings.append(lic_msg)

    # 7. Access blocker note.
    if record.blocker_reason:
        checks.append(
            {
                "check": "access_control",
                "status": STATUS_WARNING,
                "message": f"Access blocker: {record.blocker_reason}",
            }
        )

    if issues:
        overall = STATUS_FAIL
    elif warnings:
        overall = STATUS_WARNING
    else:
        overall = STATUS_PASS

    return DataQualityEntry(
        record_id=record.record_id,
        source_id=record.source_id,
        data_category=record.data_category,
        provenance_class=record.provenance_class,
        validation_status=overall,
        is_empirical_measurement=is_empirical,
        source_supports_category=record.source_supports_category,
        contains_actual_measurements=record.contains_actual_measurements,
        is_downloaded=record.is_downloaded,
        is_locally_available=record.is_locally_available,
        measurement_validation_status=meas_status,
        relevance_category=rel_cat,
        hydraulic_relevance_score=rel_score,
        checks=checks,
        warnings=warnings,
        issues=issues,
    )
