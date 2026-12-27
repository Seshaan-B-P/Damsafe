"""Orchestration workflow for scientific research discovery, acquisition, and status."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from damsafe.core.logging import get_logger
from damsafe.research.catalogue import ResearchCatalogue
from damsafe.research.connectors import build_connectors
from damsafe.research.http_client import SafeHTTPClient
from damsafe.research.models import (
    ACCESS_PUBLIC_OPEN,
    RELEVANCE_ECOLOGICAL_CONTEXT,
    RELEVANCE_UNRELATED_NONLOCAL,
    AcquisitionRecord,
    DiscoveredRecord,
    ResearchConfig,
    storage_dir_for_category,
)
from damsafe.research.readiness import (
    assess_scientific_readiness,
    identify_unresolved_gaps,
)
from damsafe.research.recovery import recover_local_evidence
from damsafe.research.sources import list_sources
from damsafe.research.validation import is_licence_permitted, validate_discovered_record

logger = get_logger(__name__)

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def _safe_filename(record: DiscoveredRecord) -> str:
    """Build a deterministic, filesystem-safe filename for an acquired record."""
    stem = _SAFE_FILENAME_RE.sub("_", record.record_id).strip("_") or "dataset"
    ext = record.file_format if (record.file_format and record.file_format.startswith(".")) else ".bin"
    return f"{stem}{ext}"


def _deduplicate_records(records: list[DiscoveredRecord]) -> list[DiscoveredRecord]:
    """Deduplicate records by SHA-256 checksum (including raw_sha256), DOI, or record_id.

    When two records share the same ``raw_sha256`` from the same source,
    prefer the conservative undated snapshot over a record carrying an
    unverified inferred date.
    """
    by_key: dict[str, DiscoveredRecord] = {}
    for rec in records:
        meta = rec.raw_metadata if isinstance(rec.raw_metadata, dict) else {}
        sha = meta.get("sha256_checksum") or meta.get("raw_sha256")
        if sha:
            key = f"sha:{rec.source_id}:{sha}"
        elif rec.doi:
            key = f"doi:{rec.doi.lower().strip()}"
        else:
            key = f"id:{rec.record_id}"
        existing = by_key.get(key)
        if existing is None:
            by_key[key] = rec
            continue
        existing_meta = existing.raw_metadata if isinstance(existing.raw_metadata, dict) else {}
        # Prefer conservative retrieval_date_only record when underlying raw bytes are identical.
        if (
            meta.get("date_status") == "retrieval_date_only"
            and existing_meta.get("date_status") != "retrieval_date_only"
        ):
            by_key[key] = rec
    return list(by_key.values())


def run_discover(
    config: ResearchConfig,
    *,
    sources: list[str] | None = None,
    refresh: bool = False,
    dry_run: bool = False,
    offline: bool = False,
    http_client: SafeHTTPClient | None = None,
) -> dict[str, Any]:
    """Run scientific source discovery and update all machine-readable reports."""
    selected_sources = sources if sources else (config.enabled_sources or None)
    catalogue = ResearchCatalogue(catalogue_dir=config.catalogue_dir)
    source_defs = list_sources(selected_sources)

    existing_records: dict[str, DiscoveredRecord] = {}
    selected_set = set(selected_sources) if sources else None
    if catalogue.catalogue_path.exists():
        for rec in catalogue.load_records():
            if not refresh:
                existing_records[rec.record_id] = rec
            elif selected_set is not None and rec.source_id not in selected_set:
                # Source-filtered --refresh only refreshes the requested sources;
                # unrelated records from other sources are always preserved.
                existing_records[rec.record_id] = rec

    if dry_run:
        return {
            "mode": "dry_run",
            "sources": [s.source_id for s in source_defs],
            "existing_record_count": len(existing_records),
            "planned_queries": config.search_queries,
            "catalogue_dir": str(config.catalogue_dir),
            "offline": offline,
        }

    discovered_map: dict[str, DiscoveredRecord] = dict(existing_records)
    sources_queried: list[str] = []
    if not offline:
        client = (
            http_client
            if http_client is not None
            else SafeHTTPClient(
                timeout_s=config.request_timeout_s,
                max_retries=config.max_retries,
                backoff_base_s=config.backoff_base_s,
                user_agent=config.user_agent,
            )
        )
        connectors = build_connectors(selected_sources, http_client=client)
        for connector in connectors:
            logger.info("Discovering from source: %s", connector.source.source_id)
            recs = connector.discover(config)
            sources_queried.append(connector.source.source_id)
            for rec in recs:
                discovered_map[rec.record_id] = rec

    acq_log = catalogue.load_acquisition_log()
    for recovered in recover_local_evidence(config, acq_log=acq_log):
        # Preserve richer existing catalogue records when already present.
        if recovered.record_id not in discovered_map:
            discovered_map[recovered.record_id] = recovered

    all_records = _deduplicate_records(
        sorted(
            discovered_map.values(),
            key=lambda r: (r.source_id, r.data_category, r.record_id),
        )
    )
    quality_entries = [
        validate_discovered_record(r, allowed_licences=config.allowed_licences)
        for r in all_records
    ]
    # Only count categories whose local files are actually verified on disk;
    # acquisition-log entries alone do NOT establish dataset availability.
    acquired_cats = {
        r.data_category
        for r in all_records
        if r.is_locally_available or r.is_downloaded
    }
    gaps = identify_unresolved_gaps(all_records, acquired_categories=acquired_cats)
    readiness = assess_scientific_readiness(
        all_records, quality_entries, gaps, acquired_log=acq_log
    )

    catalogue.save_sources(list_sources())
    catalogue.save_data_quality_report(quality_entries)
    catalogue.save_unresolved_gaps(gaps)
    catalogue.save_readiness_report(readiness)
    catalogue.save_summary_markdown(
        study_area_name=config.study_area_name,
        records=all_records,
        quality_entries=quality_entries,
        gaps=gaps,
        readiness=readiness,
        acq_log=acq_log,
    )
    catalogue.save_catalogue(
        all_records,
        study_area_name=config.study_area_name,
        river_basin=config.river_basin,
        bbox_epsg4326=config.bbox_epsg4326,
        readiness=readiness,
    )

    return {
        "mode": "discover_offline" if offline else "discover",
        "sources_queried": sources_queried,
        "record_count": len(all_records),
        "quality_summary": readiness["data_quality_summary"],
        "unresolved_gap_count": len(gaps),
        "simulation_ready": readiness["simulation_ready"],
        "catalogue_dir": str(config.catalogue_dir),
    }


def run_acquire(
    config: ResearchConfig,
    *,
    sources: list[str] | None = None,
    resume: bool = True,
    dry_run: bool = False,
    limit: int | None = None,
    enforce_licence: bool | None = None,
    http_client: SafeHTTPClient | None = None,
) -> dict[str, Any]:
    """Download permitted public datasets from the discovery catalogue safely."""
    catalogue = ResearchCatalogue(catalogue_dir=config.catalogue_dir)
    records = catalogue.load_records()
    if sources:
        src_set = set(sources)
        records = [r for r in records if r.source_id in src_set]

    max_downloads = limit if limit is not None else config.max_downloads_per_run
    check_licence = (
        config.require_licence_check if enforce_licence is None else enforce_licence
    )
    known_sha = catalogue.known_checksums()
    client = (
        http_client
        if http_client is not None
        else SafeHTTPClient(
            timeout_s=config.request_timeout_s,
            max_retries=config.max_retries,
            backoff_base_s=config.backoff_base_s,
            user_agent=config.user_agent,
        )
    )

    audit_entries: list[AcquisitionRecord] = []
    downloaded_count = 0

    for rec in records:
        if not rec.download_url:
            if rec.blocker_reason:
                audit_entries.append(
                    AcquisitionRecord(
                        record_id=rec.record_id,
                        source_id=rec.source_id,
                        data_category=rec.data_category,
                        status="blocked",
                        source_url=rec.source_url,
                        publisher=rec.publisher,
                        publication_date=rec.publication_date,
                        licence=rec.licence,
                        usage_restrictions=rec.usage_restrictions,
                        reason=rec.blocker_reason,
                    )
                )
            continue

        if rec.access_status != ACCESS_PUBLIC_OPEN:
            audit_entries.append(
                AcquisitionRecord(
                    record_id=rec.record_id,
                    source_id=rec.source_id,
                    data_category=rec.data_category,
                    status="blocked",
                    source_url=rec.download_url,
                    publisher=rec.publisher,
                    publication_date=rec.publication_date,
                    licence=rec.licence,
                    usage_restrictions=rec.usage_restrictions,
                    reason=rec.blocker_reason or f"Access status is '{rec.access_status}'.",
                )
            )
            continue

        if check_licence:
            permitted, lic_reason = is_licence_permitted(
                rec.licence, allowed_licences=config.allowed_licences
            )
            if not permitted:
                audit_entries.append(
                    AcquisitionRecord(
                        record_id=rec.record_id,
                        source_id=rec.source_id,
                        data_category=rec.data_category,
                        status="skipped_licence",
                        source_url=rec.download_url,
                        publisher=rec.publisher,
                        publication_date=rec.publication_date,
                        licence=rec.licence,
                        usage_restrictions=rec.usage_restrictions,
                        reason=lic_reason,
                    )
                )
                continue

        if rec.extraction and rec.extraction.relevance_category in (
            RELEVANCE_ECOLOGICAL_CONTEXT,
            RELEVANCE_UNRELATED_NONLOCAL,
        ):
            audit_entries.append(
                AcquisitionRecord(
                    record_id=rec.record_id,
                    source_id=rec.source_id,
                    data_category=rec.data_category,
                    status="skipped_low_relevance",
                    source_url=rec.download_url,
                    publisher=rec.publisher,
                    publication_date=rec.publication_date,
                    licence=rec.licence,
                    usage_restrictions=rec.usage_restrictions,
                    reason=(
                        f"Skipped download: classified as "
                        f"'{rec.extraction.relevance_category}' "
                        f"(score={rec.extraction.hydraulic_relevance_score})."
                    ),
                )
            )
            continue

        if downloaded_count >= max_downloads:
            break

        target_dir = storage_dir_for_category(rec.data_category, config.raw_base_dir)
        target_path = target_dir / _safe_filename(rec)

        if dry_run:
            audit_entries.append(
                AcquisitionRecord(
                    record_id=rec.record_id,
                    source_id=rec.source_id,
                    data_category=rec.data_category,
                    status="skipped_dry_run",
                    source_url=rec.download_url,
                    local_path=str(target_path),
                    publisher=rec.publisher,
                    publication_date=rec.publication_date,
                    licence=rec.licence,
                    usage_restrictions=rec.usage_restrictions,
                    reason="Dry-run mode: no file downloaded.",
                )
            )
            downloaded_count += 1
            continue

        dl = client.download_file(
            rec.download_url,
            target_path,
            resume=resume,
            expected_format=rec.file_format or target_path.suffix,
        )
        if dl.status == "already_exists":
            audit_entries.append(
                AcquisitionRecord(
                    record_id=rec.record_id,
                    source_id=rec.source_id,
                    data_category=rec.data_category,
                    status="duplicate",
                    source_url=rec.download_url,
                    local_path=str(dl.destination),
                    sha256_checksum=dl.sha256_checksum,
                    file_size_bytes=dl.file_size_bytes,
                    publisher=rec.publisher,
                    publication_date=rec.publication_date,
                    licence=rec.licence,
                    usage_restrictions=rec.usage_restrictions,
                    attempts=dl.attempts,
                    reason="Original file already exists locally (preserved without overwrite).",
                )
            )
            continue

        if dl.status == "acquired":
            if dl.sha256_checksum and dl.sha256_checksum in known_sha:
                existing_path = known_sha[dl.sha256_checksum]
                # Remove newly downloaded duplicate only if it's a separate copy from original.
                if str(dl.destination) != existing_path and dl.destination.exists():
                    dl.destination.unlink()
                audit_entries.append(
                    AcquisitionRecord(
                        record_id=rec.record_id,
                        source_id=rec.source_id,
                        data_category=rec.data_category,
                        status="duplicate",
                        source_url=rec.download_url,
                        local_path=existing_path,
                        sha256_checksum=dl.sha256_checksum,
                        file_size_bytes=dl.file_size_bytes,
                        publisher=rec.publisher,
                        publication_date=rec.publication_date,
                        licence=rec.licence,
                        usage_restrictions=rec.usage_restrictions,
                        resumed_from_bytes=dl.resumed_from_bytes,
                        attempts=dl.attempts,
                        reason=f"SHA-256 matches existing file: {existing_path}",
                    )
                )
                continue

            if dl.sha256_checksum:
                known_sha[dl.sha256_checksum] = str(dl.destination)
            downloaded_count += 1
            audit_entries.append(
                AcquisitionRecord(
                    record_id=rec.record_id,
                    source_id=rec.source_id,
                    data_category=rec.data_category,
                    status="acquired",
                    source_url=rec.download_url,
                    local_path=str(dl.destination),
                    sha256_checksum=dl.sha256_checksum,
                    file_size_bytes=dl.file_size_bytes,
                    publisher=rec.publisher,
                    publication_date=rec.publication_date,
                    licence=rec.licence,
                    usage_restrictions=rec.usage_restrictions,
                    resumed_from_bytes=dl.resumed_from_bytes,
                    attempts=dl.attempts,
                )
            )
            continue

        audit_entries.append(
            AcquisitionRecord(
                record_id=rec.record_id,
                source_id=rec.source_id,
                data_category=rec.data_category,
                status="blocked" if dl.status == "blocked" else "failed",
                source_url=rec.download_url,
                local_path=str(dl.destination),
                publisher=rec.publisher,
                publication_date=rec.publication_date,
                licence=rec.licence,
                usage_restrictions=rec.usage_restrictions,
                resumed_from_bytes=dl.resumed_from_bytes,
                attempts=dl.attempts,
                reason=dl.blocker_reason or dl.error,
            )
        )

    if not dry_run:
        catalogue.append_acquisitions(audit_entries)
        all_records = catalogue.load_records()
        quality_entries = [
            validate_discovered_record(r, allowed_licences=config.allowed_licences)
            for r in all_records
        ]
        acq_log = catalogue.load_acquisition_log()
        acquired_cats = {
            str(e.get("data_category")) for e in acq_log if e.get("status") == "acquired"
        }
        gaps = identify_unresolved_gaps(all_records, acquired_categories=acquired_cats)
        readiness = assess_scientific_readiness(
            all_records, quality_entries, gaps, acquired_log=acq_log
        )
        catalogue.save_data_quality_report(quality_entries)
        catalogue.save_unresolved_gaps(gaps)
        catalogue.save_readiness_report(readiness)
        catalogue.save_summary_markdown(
            study_area_name=config.study_area_name,
            records=all_records,
            quality_entries=quality_entries,
            gaps=gaps,
            readiness=readiness,
            acq_log=acq_log,
        )
        catalogue.save_catalogue(
            all_records,
            study_area_name=config.study_area_name,
            river_basin=config.river_basin,
            bbox_epsg4326=config.bbox_epsg4326,
            readiness=readiness,
        )

    counts: dict[str, int] = {}
    for entry in audit_entries:
        counts[entry.status] = counts.get(entry.status, 0) + 1

    return {
        "mode": "dry_run" if dry_run else "acquire",
        "processed_count": len(audit_entries),
        "counts": counts,
        "catalogue_dir": str(config.catalogue_dir),
    }


def get_research_status(catalogue_dir: Path | None = None) -> dict[str, Any]:
    """Return a structured status & scientific readiness summary."""
    catalogue = ResearchCatalogue(catalogue_dir=catalogue_dir)
    raw = catalogue.load_catalogue()
    quality = catalogue.load_data_quality_report()
    gaps = catalogue.load_unresolved_gaps()
    acq_log = catalogue.load_acquisition_log()
    return {
        "catalogue_dir": str(catalogue.catalogue_dir),
        "catalogue_exists": catalogue.catalogue_path.exists(),
        "study_area_name": raw.get("study_area_name"),
        "river_basin": raw.get("river_basin"),
        "record_count": raw.get("record_count", 0),
        "acquisition_entry_count": len(acq_log),
        "data_quality_summary": quality.get("summary", {}),
        "unresolved_gap_count": gaps.get("gap_count", 0),
        "critical_gap_count": gaps.get("critical_count", 0),
        "readiness_assessment": raw.get("readiness_assessment"),
    }
