"""Idempotent recovery of verifiable local scientific evidence records.

Scans only existing local metadata and raw storage files — never downloads
anything, never modifies raw files, and never treats an acquisition-log entry
alone as proof that a file exists on disk.

Sources inspected:
1. ``DatasetRegistry`` (e.g. ``data/metadata/dataset_index.json``) — verifies
   the referenced file exists on disk and its SHA-256 matches before marking
   ``is_locally_available=True``.
2. ``data/raw/hydrology/mettur_reservoir/*.json`` — recovers saved Mettur
   reservoir observation snapshots while preserving undated status.
3. ``acquisition_log.json`` — recovers entries with ``status == "acquired"``
   ONLY when ``local_path`` exists on disk and its SHA-256 matches.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from damsafe.core.logging import get_logger
from damsafe.data.bhuvan import BHUVAN_PORTAL_URL
from damsafe.data.metadata import calculate_sha256
from damsafe.data.registry import DatasetRegistry
from damsafe.research.models import (
    ACCESS_LOCAL_EXISTING,
    ACCESS_PUBLIC_OPEN,
    PROVENANCE_DIRECTLY_OBSERVED,
    PROVENANCE_PUBLISHED_SECONDARY,
    PROVENANCE_REMOTELY_SENSED,
    RECORD_KIND_DATASET,
    RECORD_KIND_MEASUREMENT_RECORD,
    RECORD_KIND_PUBLICATION_REFERENCE,
    DiscoveredRecord,
    ResearchConfig,
)

logger = get_logger(__name__)

_PATH_FROM_HISTORY_RE = re.compile(r"\bfrom\s+(.+)$", re.IGNORECASE)


def _resolve_registry_file(
    ds_filename: str,
    processing_history: list[dict[str, Any]],
    raw_base_dir: Path,
) -> Path | None:
    """Locate a registered dataset file on disk without modifying it."""
    for step in processing_history:
        desc = str(step.get("description") or "")
        match = _PATH_FROM_HISTORY_RE.search(desc)
        if match:
            candidate = Path(match.group(1).strip())
            if candidate.exists() and candidate.is_file():
                return candidate

    if raw_base_dir.exists():
        for candidate in raw_base_dir.rglob(ds_filename):
            if candidate.is_file():
                return candidate
    return None


def _verify_file_sha256(path: Path, expected_sha: str | None) -> bool:
    """Return ``True`` if *path* exists and matches *expected_sha* (when provided)."""
    if not path.exists() or not path.is_file():
        return False
    if not expected_sha:
        return True
    try:
        actual = calculate_sha256(path)
    except OSError:
        return False
    return actual.lower() == expected_sha.lower()


def _recover_from_registry(config: ResearchConfig) -> list[DiscoveredRecord]:
    """Recover locally verified Bhuvan CartoDEM records from DatasetRegistry."""
    metadata_dir = config.catalogue_dir.parent
    if not metadata_dir.exists():
        return []

    registry = DatasetRegistry(metadata_dir=metadata_dir)
    recovered: list[DiscoveredRecord] = []
    for ds in registry.list_datasets():
        if not ds.original_source or "bhuvan" not in ds.original_source.lower():
            continue
        file_path = _resolve_registry_file(
            ds.original_filename,
            ds.processing_history,
            config.raw_base_dir,
        )
        if file_path is None or not _verify_file_sha256(file_path, ds.sha256_checksum):
            logger.warning(
                "Skipping registry dataset %s (%s): file missing or SHA-256 mismatch.",
                ds.dataset_id,
                ds.original_filename,
            )
            continue

        recovered.append(
            DiscoveredRecord(
                record_id=f"bhuvan_local_{ds.sha256_checksum[:12]}",
                source_id="nrsc_bhuvan",
                title=ds.dataset_name,
                data_category="dem_dtm",
                provenance_class=PROVENANCE_REMOTELY_SENSED,
                publisher=ds.original_source,
                source_url=ds.source_url or BHUVAN_PORTAL_URL,
                publication_date=ds.acquisition_date,
                licence="NRSC Bhuvan Open Data (registration & attribution required)",
                usage_restrictions=(
                    "Already acquired locally; raw file preserved. "
                    "Land-surface DSM — NOT bare-earth DTM or riverbed bathymetry."
                ),
                access_status=ACCESS_LOCAL_EXISTING,
                file_format=ds.file_format,
                spatial_coverage=ds.spatial_bounds,
                units=ds.measurement_units,
                horizontal_crs=ds.horizontal_crs,
                vertical_datum=ds.vertical_datum,
                resolution=(
                    f"{ds.spatial_resolution_m} m"
                    if ds.spatial_resolution_m is not None
                    else None
                ),
                record_kind=RECORD_KIND_DATASET,
                source_supports_category=True,
                contains_actual_measurements=False,
                is_downloaded=True,
                is_locally_available=True,
                measurement_validation_status="not_applicable",
                raw_metadata={
                    "dataset_id": ds.dataset_id,
                    "sha256_checksum": ds.sha256_checksum,
                    "original_filename": ds.original_filename,
                    "local_file_path": str(file_path),
                    "recovered_from": "dataset_registry",
                },
            )
        )
    return recovered


def _recover_mettur_observations(config: ResearchConfig) -> list[DiscoveredRecord]:
    """Recover locally saved Mettur reservoir snapshots without inventing dates.

    Re-verifies ``observation_date`` against the immutable raw HTML file when
    present so older JSON files with falsely inferred retrieval dates cannot
    re-enter the catalogue as dated observations.  Deduplicates by
    ``raw_sha256`` so duplicate snapshots of the same HTML never count as
    independent observations.
    """
    from damsafe.research.mettur_reservoir import parse_mettur_reservoir_html

    mettur_dir = config.raw_base_dir / "hydrology" / "mettur_reservoir"
    if not mettur_dir.exists():
        return []

    by_sha: dict[str, DiscoveredRecord] = {}
    dup_files_by_sha: dict[str, list[str]] = {}
    without_sha: list[DiscoveredRecord] = []

    for json_path in sorted(mettur_dir.glob("*.json")):
        try:
            obs = json.loads(json_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Skipping unreadable Mettur snapshot %s: %s", json_path, exc)
            continue
        if not isinstance(obs, dict):
            continue

        obs_clean = dict(obs)
        source_id = str(obs_clean.get("source_id") or "tn_agrisnet")
        raw_sha = obs_clean.get("raw_sha256")
        html_path = json_path.with_suffix(".html")
        verified_from_html = False
        if html_path.exists():
            if raw_sha and not _verify_file_sha256(html_path, str(raw_sha)):
                logger.warning("Skipping Mettur snapshot %s: raw HTML SHA-256 mismatch.", json_path)
                continue
            try:
                html_text = html_path.read_text(encoding="utf-8", errors="replace")
                reparsed, _ = parse_mettur_reservoir_html(
                    html_text,
                    source_url=str(
                        obs_clean.get("source_url")
                        or "https://tnagriculture.in/ARS/home/reservoir/"
                    ),
                    source_id=source_id,
                    publisher=str(
                        obs_clean.get("publisher")
                        or "Department of Agriculture / WRD, Government of Tamil Nadu"
                    ),
                    licence=str(
                        obs_clean.get("licence")
                        or "Open Data (Government of Tamil Nadu public status bulletin)"
                    ),
                    raw_sha256=str(raw_sha) if raw_sha else None,
                    retrieved_at=obs_clean.get("retrieved_at"),
                )
                if reparsed is not None:
                    verified_from_html = True
                    # Never trust a previously inferred date unsupported by raw HTML.
                    obs_clean["observation_date"] = reparsed.observation_date
                    obs_clean["dedup_key"] = reparsed.dedup_key
                    obs_clean["parsing_status"] = reparsed.parsing_status
            except OSError as exc:
                logger.warning("Could not re-verify raw HTML %s: %s", html_path, exc)

        obs_date = obs_clean.get("observation_date")
        is_dated = bool(obs_date)
        slug = (
            re.sub(r"[^a-z0-9]+", "_", str(obs_clean.get("reservoir_name") or "mettur").lower()).strip("_")
            or "mettur"
        )
        dedup_key = (
            str(obs_clean.get("dedup_key"))
            if obs_clean.get("dedup_key")
            else (
                f"{source_id}:{obs_date}:{slug}"
                if is_dated
                else f"{source_id}:undated:{str(raw_sha or json_path.stem)[:12]}:{slug}"
            )
        )
        rec_id = f"mettur_res_{hashlib.sha256(dedup_key.encode('utf-8')).hexdigest()[:12]}"

        record = DiscoveredRecord(
            record_id=rec_id,
            source_id=source_id,
            title=(
                f"Mettur Reservoir Daily Observation ({obs_date})"
                if is_dated
                else "Mettur Reservoir Undated Snapshot (no published observation date)"
            ),
            data_category="historical_reservoir_levels",
            provenance_class=PROVENANCE_DIRECTLY_OBSERVED,
            publisher=str(
                obs_clean.get("publisher")
                or "Department of Agriculture / WRD, Government of Tamil Nadu"
            ),
            source_url=str(
                obs_clean.get("source_url") or "https://tnagriculture.in/ARS/home/reservoir/"
            ),
            publication_date=str(obs_date) if is_dated else None,
            licence=str(
                obs_clean.get("licence")
                or "Open Data (Government of Tamil Nadu public status bulletin)"
            ),
            usage_restrictions=(
                "Daily snapshot only (level, storage, inflow, outflow). Reservoir inflow "
                "is NOT downstream Cauvery gauge discharge; verify datum before calibration use."
            ),
            access_status=ACCESS_PUBLIC_OPEN,
            file_format=".json",
            spatial_coverage={
                "location": "Mettur Dam / Stanley Reservoir",
                "river": "Cauvery",
                "state": "Tamil Nadu",
            },
            temporal_coverage=(
                {"start": str(obs_date), "end": str(obs_date)} if is_dated else None
            ),
            units="feet, MCft, cusecs (normalized to m, MCM, m3/s)",
            horizontal_crs=None,
            vertical_datum=None,
            record_kind=RECORD_KIND_MEASUREMENT_RECORD,
            source_supports_category=True,
            contains_actual_measurements=True,
            is_downloaded=True,
            is_locally_available=True,
            measurement_validation_status=(
                "verified_empirical" if is_dated else "parsed_undated_snapshot"
            ),
            raw_metadata={
                "observation": obs_clean,
                "mettur_rows": [obs_clean],
                "layout_type": obs_clean.get("layout_type", "ars_full_table"),
                "date_status": "published" if is_dated else "retrieval_date_only",
                "date_verified_from_html": verified_from_html,
                "retrieved_at": obs_clean.get("retrieved_at"),
                "raw_sha256": raw_sha,
                "parsing_status": obs_clean.get(
                    "parsing_status",
                    "parsed_verified" if is_dated else "parsed_undated_snapshot",
                ),
                "dedup_key": dedup_key,
                "local_json_path": str(json_path),
                "local_html_path": str(html_path) if html_path.exists() else None,
                "recovered_from": "mettur_reservoir_raw",
                "limitation_note": obs_clean.get("notes"),
            },
        )

        if raw_sha:
            sha_key = f"{source_id}:{raw_sha}"
            dup_files_by_sha.setdefault(sha_key, []).append(json_path.name)
            existing = by_sha.get(sha_key)
            if existing is None:
                by_sha[sha_key] = record
            elif existing.publication_date is not None and record.publication_date is None:
                # Prefer the conservative undated snapshot over any unverified inferred date.
                by_sha[sha_key] = record
        else:
            without_sha.append(record)

    for sha_key, rec in by_sha.items():
        files = dup_files_by_sha.get(sha_key, [])
        if len(files) > 1:
            rec.raw_metadata["duplicate_raw_files"] = files

    return list(by_sha.values()) + without_sha


def _resolve_log_path(raw_path_str: str, config: ResearchConfig) -> Path:
    """Resolve relative acquisition-log paths against project root or cwd."""
    candidate = Path(raw_path_str)
    if candidate.is_absolute() or candidate.exists():
        return candidate
    # Try relative to parent of raw_base_dir (typically repo root).
    repo_candidate = config.raw_base_dir.parent.parent / candidate
    if repo_candidate.exists():
        return repo_candidate
    return candidate


def _recover_from_acquisition_log(
    config: ResearchConfig,
    acq_log: list[dict[str, Any]],
) -> list[DiscoveredRecord]:
    """Recover acquired files ONLY if they physically exist and match SHA-256."""
    recovered: list[DiscoveredRecord] = []
    for entry in acq_log:
        if entry.get("status") != "acquired":
            continue
        local_path_str = entry.get("local_path")
        if not local_path_str:
            continue
        path = _resolve_log_path(str(local_path_str), config)
        expected_sha = entry.get("sha256_checksum")
        if not _verify_file_sha256(path, str(expected_sha) if expected_sha else None):
            logger.warning(
                "Acquisition log entry %s not recovered: file missing or SHA-256 mismatch (%s).",
                entry.get("record_id"),
                local_path_str,
            )
            continue

        category = str(entry.get("data_category") or "scientific_publication")
        rec_id = str(entry.get("record_id") or f"acq_{str(expected_sha)[:12]}")
        is_pub = category == "scientific_publication"
        recovered.append(
            DiscoveredRecord(
                record_id=rec_id,
                source_id=str(entry.get("source_id") or "scientific_literature"),
                title=f"Recovered local artifact ({path.name})",
                data_category=category,
                provenance_class=(
                    PROVENANCE_PUBLISHED_SECONDARY if is_pub else PROVENANCE_REMOTELY_SENSED
                ),
                publisher=str(entry.get("publisher") or "Unknown Publisher"),
                source_url=str(entry.get("source_url") or ""),
                publication_date=entry.get("publication_date"),
                licence=entry.get("licence"),
                usage_restrictions=entry.get("usage_restrictions"),
                access_status=ACCESS_LOCAL_EXISTING,
                file_format=path.suffix.lower() or None,
                record_kind=(
                    RECORD_KIND_PUBLICATION_REFERENCE if is_pub else RECORD_KIND_DATASET
                ),
                source_supports_category=not is_pub,
                contains_actual_measurements=False,
                is_downloaded=True,
                is_locally_available=True,
                measurement_validation_status=(
                    "unverified_secondary" if is_pub else "not_applicable"
                ),
                raw_metadata={
                    "sha256_checksum": expected_sha,
                    "local_file_path": str(path),
                    "file_size_bytes": path.stat().st_size,
                    "recovered_from": "acquisition_log_verified_file",
                },
            )
        )
    return recovered


def _recover_mettur_eac_datasets(config: ResearchConfig) -> list[DiscoveredRecord]:
    """Recover locally saved Mettur elevation-area-capacity JSON datasets."""
    eac_dir = config.raw_base_dir / "hydrology" / "mettur_eac"
    if not eac_dir.exists():
        return []

    recovered: list[DiscoveredRecord] = []
    for json_path in sorted(eac_dir.glob("*.json")):
        try:
            payload = json.loads(json_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Skipping unreadable E-A-C dataset %s: %s", json_path, exc)
            continue
        if not isinstance(payload, dict):
            continue

        raw_sha = payload.get("raw_sha256")
        raw_match: Path | None = None
        for ext in (".html", ".csv", ".pdf", ".xlsx"):
            cand = json_path.with_suffix(ext)
            if cand.exists():
                raw_match = cand
                break
        if raw_match is not None and raw_sha and not _verify_file_sha256(raw_match, str(raw_sha)):
            logger.warning("Skipping E-A-C dataset %s: raw file SHA-256 mismatch.", json_path)
            continue

        dedup_key = str(payload.get("dedup_key") or f"mettur_eac:{json_path.stem}")
        rec_id = f"mettur_eac_{hashlib.sha256(dedup_key.encode('utf-8')).hexdigest()[:12]}"
        points = payload.get("points") if isinstance(payload.get("points"), list) else []
        is_complete = bool(payload.get("is_complete_curve") and len(points) >= 3)
        survey_date = payload.get("survey_date")
        obs_date = payload.get("observation_date")
        pub_date = payload.get("publication_date")

        recovered.append(
            DiscoveredRecord(
                record_id=rec_id,
                source_id=str(payload.get("source_id") or "mettur_eac"),
                title=f"Mettur (Stanley Reservoir) Elevation-Area-Capacity Table ({len(points)} pts)",
                data_category="reservoir_elevation_storage",
                provenance_class=str(payload.get("provenance_class") or "published_secondary"),
                publisher=str(payload.get("publisher") or "CWC / India-WRIS / Tamil Nadu WRD"),
                source_url=str(payload.get("source_url") or "https://cwc.gov.in/"),
                publication_date=str(pub_date) if pub_date else None,
                licence=payload.get("licence"),
                access_status=ACCESS_LOCAL_EXISTING,
                file_format=".json",
                spatial_coverage={
                    "location": "Mettur Dam / Stanley Reservoir",
                    "river": "Cauvery",
                    "state": "Tamil Nadu",
                },
                temporal_coverage=(
                    {"start": str(survey_date), "end": str(survey_date)}
                    if survey_date
                    else None
                ),
                units="m, km2, MCM (normalized from reported units)",
                vertical_datum=payload.get("vertical_datum"),
                record_kind=RECORD_KIND_DATASET,
                source_supports_category=True,
                contains_actual_measurements=is_complete,
                is_downloaded=True,
                is_locally_available=True,
                measurement_validation_status=(
                    "verified_empirical" if is_complete else "parsed_incomplete"
                ),
                raw_metadata={
                    "eac_table": payload,
                    "raw_sha256": raw_sha,
                    "dedup_key": dedup_key,
                    "local_json_path": str(json_path),
                    "local_raw_path": str(raw_match) if raw_match is not None else None,
                    "recovered_from": "mettur_eac_raw",
                    "date_status": (
                        "published"
                        if (survey_date or obs_date)
                        else "retrieval_date_only"
                    ),
                },
            )
        )
    return recovered


def _recover_survey_dir(
    config: ResearchConfig,
    *,
    subdir: Path,
    category: str,
    raw_exts: tuple[str, ...],
    id_prefix: str,
    provenance_default: str,
    tag: str,
) -> list[DiscoveredRecord]:
    """Recover locally saved bathymetry or cross-section JSONs with SHA-256 verification."""
    if not subdir.exists():
        return []
    recovered: list[DiscoveredRecord] = []
    for json_path in sorted(subdir.glob("*.json")):
        try:
            payload = json.loads(json_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Skipping unreadable %s dataset %s: %s", category, json_path, exc)
            continue
        if not isinstance(payload, dict):
            continue
        raw_sha = payload.get("raw_sha256")
        raw_match: Path | None = None
        for ext in raw_exts:
            cand = json_path.with_suffix(ext)
            if cand.exists():
                raw_match = cand
                break
        if raw_match is not None and raw_sha and not _verify_file_sha256(raw_match, str(raw_sha)):
            logger.warning("Skipping %s %s: raw file SHA-256 mismatch.", category, json_path)
            continue
        dedup_key = str(payload.get("dedup_key") or f"{id_prefix}:{json_path.stem}")
        rec_id = f"{id_prefix}_{hashlib.sha256(dedup_key.encode('utf-8')).hexdigest()[:12]}"
        survey_date = payload.get("survey_date")
        pub_date = payload.get("publication_date")
        recovered.append(
            DiscoveredRecord(
                record_id=rec_id,
                source_id=str(payload.get("source_id") or id_prefix),
                title=str(payload.get("title") or payload.get("section_id") or json_path.stem),
                data_category=category,
                provenance_class=str(payload.get("provenance_class") or provenance_default),
                publisher=str(payload.get("publisher") or "Unknown"),
                source_url=str(payload.get("source_url") or ""),
                publication_date=str(pub_date) if pub_date else None,
                licence=payload.get("licence"),
                access_status=ACCESS_LOCAL_EXISTING,
                file_format=".json",
                temporal_coverage=(
                    {"start": str(survey_date), "end": str(survey_date)}
                    if survey_date
                    else None
                ),
                vertical_datum=payload.get("vertical_datum"),
                record_kind=RECORD_KIND_DATASET,
                source_supports_category=True,
                contains_actual_measurements=bool(payload.get("points")),
                is_downloaded=True,
                is_locally_available=True,
                raw_metadata={
                    "raw_sha256": raw_sha,
                    "dedup_key": dedup_key,
                    "local_json_path": str(json_path),
                    "local_raw_path": str(raw_match) if raw_match is not None else None,
                    "recovered_from": tag,
                },
            )
        )
    return recovered


def recover_local_evidence(
    config: ResearchConfig,
    *,
    acq_log: list[dict[str, Any]] | None = None,
) -> list[DiscoveredRecord]:
    """Recover all verifiable local evidence records without network access."""
    records: list[DiscoveredRecord] = []
    records.extend(_recover_from_registry(config))
    records.extend(_recover_mettur_observations(config))
    records.extend(_recover_mettur_eac_datasets(config))
    records.extend(
        _recover_survey_dir(
            config,
            subdir=config.raw_base_dir / "bathymetry",
            category="river_bathymetry",
            raw_exts=(".csv", ".geojson", ".json"),
            id_prefix="bathy",
            provenance_default="surveyed",
            tag="bathymetry_raw",
        )
    )
    records.extend(
        _recover_survey_dir(
            config,
            subdir=config.raw_base_dir / "scientific" / "river_cross_sections",
            category="river_cross_sections",
            raw_exts=(".csv", ".geojson", ".json"),
            id_prefix="xs",
            provenance_default="surveyed",
            tag="cross_sections_raw",
        )
    )
    if acq_log:
        records.extend(_recover_from_acquisition_log(config, acq_log))
    return records
