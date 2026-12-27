"""Machine-readable scientific research catalogue management.

Persists and loads the five required JSON files under
``data/metadata/scientific_research/``:

* ``research_catalogue.json``
* ``source_registry.json``
* ``acquisition_log.json``
* ``data_quality_report.json``
* ``unresolved_data_gaps.json``

All writes are atomic (write to temporary sibling, then ``os.replace``).
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from damsafe.research.models import (
    ACQUISITION_LOG_FILENAME,
    CATALOGUE_FILENAME,
    DATA_QUALITY_FILENAME,
    DEFAULT_RESEARCH_CATALOGUE_DIR,
    READINESS_REPORT_FILENAME,
    RESEARCH_SUMMARY_FILENAME,
    SOURCE_REGISTRY_FILENAME,
    UNRESOLVED_GAPS_FILENAME,
    AcquisitionRecord,
    DataQualityEntry,
    DiscoveredRecord,
    SourceDefinition,
    UnresolvedDataGap,
    now_iso,
)


def _atomic_write_json(path: Path, payload: Any) -> None:
    """Write JSON atomically to avoid corrupting catalogue files on interruption."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp_path, path)


def _read_json(path: Path, default: Any) -> Any:
    """Load JSON from *path*, returning *default* if missing or unreadable."""
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


class ResearchCatalogue:
    """Read/write interface for the DamSafe scientific research catalogue."""

    def __init__(self, catalogue_dir: Path | None = None) -> None:
        self.catalogue_dir = catalogue_dir or DEFAULT_RESEARCH_CATALOGUE_DIR
        self.catalogue_dir.mkdir(parents=True, exist_ok=True)

    @property
    def catalogue_path(self) -> Path:
        return self.catalogue_dir / CATALOGUE_FILENAME

    @property
    def source_registry_path(self) -> Path:
        return self.catalogue_dir / SOURCE_REGISTRY_FILENAME

    @property
    def acquisition_log_path(self) -> Path:
        return self.catalogue_dir / ACQUISITION_LOG_FILENAME

    @property
    def data_quality_path(self) -> Path:
        return self.catalogue_dir / DATA_QUALITY_FILENAME

    @property
    def unresolved_gaps_path(self) -> Path:
        return self.catalogue_dir / UNRESOLVED_GAPS_FILENAME

    @property
    def readiness_report_path(self) -> Path:
        return self.catalogue_dir / READINESS_REPORT_FILENAME

    @property
    def summary_markdown_path(self) -> Path:
        return self.catalogue_dir / RESEARCH_SUMMARY_FILENAME

    def save_sources(self, sources: list[SourceDefinition]) -> Path:
        """Persist source registry metadata."""
        payload = {
            "schema_version": "1.0",
            "updated_at": now_iso(),
            "source_count": len(sources),
            "sources": [s.to_dict() for s in sources],
        }
        _atomic_write_json(self.source_registry_path, payload)
        return self.source_registry_path

    def save_catalogue(
        self,
        records: list[DiscoveredRecord],
        *,
        study_area_name: str,
        river_basin: str,
        bbox_epsg4326: dict[str, float],
        readiness: dict[str, Any] | None = None,
    ) -> Path:
        """Persist discovered records and optional readiness snapshot."""
        payload = {
            "schema_version": "1.0",
            "updated_at": now_iso(),
            "study_area_name": study_area_name,
            "river_basin": river_basin,
            "bbox_epsg4326": bbox_epsg4326,
            "record_count": len(records),
            "records": [r.to_dict() for r in records],
            "readiness_assessment": readiness,
        }
        _atomic_write_json(self.catalogue_path, payload)
        return self.catalogue_path

    def load_catalogue(self) -> dict[str, Any]:
        """Load the raw catalogue dict."""
        return _read_json(
            self.catalogue_path,
            {"schema_version": "1.0", "record_count": 0, "records": []},
        )

    def load_records(self) -> list[DiscoveredRecord]:
        """Deserialize all discovered records from ``research_catalogue.json``."""
        raw = self.load_catalogue()
        records: list[DiscoveredRecord] = []
        for item in raw.get("records", []):
            if isinstance(item, dict):
                records.append(DiscoveredRecord.from_dict(item))
        return records

    def load_acquisition_log(self) -> list[dict[str, Any]]:
        """Load existing acquisition audit entries."""
        raw = _read_json(self.acquisition_log_path, {"entries": []})
        entries = raw.get("entries", [])
        return entries if isinstance(entries, list) else []

    def append_acquisitions(self, new_entries: list[AcquisitionRecord]) -> Path:
        """Append acquisition audit entries while preserving full history."""
        entries = self.load_acquisition_log()
        entries.extend(entry.to_dict() for entry in new_entries)
        payload = {
            "schema_version": "1.0",
            "updated_at": now_iso(),
            "entry_count": len(entries),
            "entries": entries,
        }
        _atomic_write_json(self.acquisition_log_path, payload)
        return self.acquisition_log_path

    def known_checksums(self) -> dict[str, str]:
        """Map already-acquired SHA-256 checksums to their local paths."""
        found: dict[str, str] = {}
        for entry in self.load_acquisition_log():
            sha = entry.get("sha256_checksum")
            path = entry.get("local_path")
            if sha and path and entry.get("status") == "acquired":
                found[str(sha)] = str(path)
        return found

    def save_data_quality_report(self, entries: list[DataQualityEntry]) -> Path:
        """Persist dataset-specific scientific validation results."""
        pass_count = sum(1 for e in entries if e.validation_status == "PASS")
        warn_count = sum(1 for e in entries if e.validation_status == "WARNING")
        fail_count = sum(1 for e in entries if e.validation_status == "FAIL")
        payload = {
            "schema_version": "1.0",
            "updated_at": now_iso(),
            "summary": {
                "total": len(entries),
                "pass": pass_count,
                "warning": warn_count,
                "fail": fail_count,
                "empirical_measurement_count": sum(
                    1 for e in entries if e.is_empirical_measurement
                ),
            },
            "entries": [e.to_dict() for e in entries],
        }
        _atomic_write_json(self.data_quality_path, payload)
        return self.data_quality_path

    def save_unresolved_gaps(self, gaps: list[UnresolvedDataGap]) -> Path:
        """Persist unresolved scientific and access data gaps."""
        payload = {
            "schema_version": "1.0",
            "updated_at": now_iso(),
            "gap_count": len(gaps),
            "critical_count": sum(1 for g in gaps if g.severity == "critical"),
            "gaps": [g.to_dict() for g in gaps],
        }
        _atomic_write_json(self.unresolved_gaps_path, payload)
        return self.unresolved_gaps_path

    def load_unresolved_gaps(self) -> dict[str, Any]:
        """Load unresolved data gaps JSON."""
        return _read_json(self.unresolved_gaps_path, {"gap_count": 0, "gaps": []})

    def load_data_quality_report(self) -> dict[str, Any]:
        """Load data quality report JSON."""
        return _read_json(self.data_quality_path, {"summary": {}, "entries": []})

    def save_readiness_report(self, readiness: dict[str, Any]) -> Path:
        """Persist ``research_readiness_report.json`` atomically."""
        payload = {
            "schema_version": "1.0",
            "updated_at": now_iso(),
            **readiness,
        }
        _atomic_write_json(self.readiness_report_path, payload)
        return self.readiness_report_path

    def save_summary_markdown(
        self,
        *,
        study_area_name: str,
        records: list[DiscoveredRecord],
        quality_entries: list[DataQualityEntry],
        gaps: list[UnresolvedDataGap],
        readiness: dict[str, Any],
        acq_log: list[dict[str, Any]],
    ) -> Path:
        """Persist a concise human-readable ``research_summary.md`` report."""
        local_relevant = [
            r for r in records if r.is_local_basin
        ]
        acquired = [e for e in acq_log if e.get("status") == "acquired"]
        failed = [e for e in acq_log if e.get("status") == "failed"]
        blocked = [e for e in acq_log if e.get("status") == "blocked"]
        licence_skipped = [e for e in acq_log if e.get("status") == "skipped_licence"]
        empirical_verified = sum(1 for q in quality_entries if q.is_empirical_measurement)
        critical_gaps = [g for g in gaps if g.severity == "critical"]

        lines = [
            f"# DamSafe Scientific Research Summary — {study_area_name}",
            "",
            f"- **Updated:** `{now_iso()}`",
            f"- **Simulation ready:** `{readiness.get('simulation_ready', False)}`",
            f"- **Gate 3 status:** `{readiness.get('gate3_status', 'blocked_missing_evidence')}`",
            "",
            "## Inventory Metrics",
            "",
            "| Metric | Count |",
            "| --- | ---: |",
            f"| Total discovered records | {len(records)} |",
            f"| Relevant local-basin records | {len(local_relevant)} |",
            f"| Acquired datasets (verified) | {len(acquired)} |",
            f"| Verified empirical measurements | {empirical_verified} |",
            f"| Download failures | {len(failed)} |",
            f"| Authentication / access blockers | {len(blocked)} |",
            f"| Licence-restricted skips | {len(licence_skipped)} |",
            f"| Unresolved data gaps | {len(gaps)} |",
            f"| Critical missing gaps | {len(critical_gaps)} |",
            "",
            "## Critical Missing Data Gaps",
            "",
        ]
        if critical_gaps:
            for gap in critical_gaps:
                lines.append(
                    f"- **`{gap.data_category}`** (`{gap.status}`): {gap.description}"
                )
        else:
            lines.append("- None recorded.")

        lines.extend(
            [
                "",
                "## Governance Notice",
                "",
                readiness.get(
                    "governance_note",
                    "Downloading datasets does not make DamSafe simulation-ready.",
                ),
                "",
                "## Recommended Next Automated Action",
                "",
                "Run `python -m damsafe research status` to inspect gaps and verify "
                "vertical datum compatibility before any Gate 3 review.",
                "",
            ]
        )
        self.summary_markdown_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self.summary_markdown_path.with_suffix(".md.tmp")
        tmp_path.write_text("\n".join(lines), encoding="utf-8")
        os.replace(tmp_path, self.summary_markdown_path)
        return self.summary_markdown_path
