"""Downstream Cauvery River surveyed cross-section parsing, validation, and storage.

Category: ``river_cross_sections`` (surveyed channel profiles with coordinates
and elevations ONLY).

Scientific safeguards:
- Synthetic or interpolated cross-sections must NEVER be labelled ``surveyed``.
- Minimum 3 distinct stationing points required per profile.
- Preserves original values, units, CRS, vertical datum, and survey date
  separately from retrieval date.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from damsafe.core.logging import get_logger
from damsafe.core.paths import DATA_RAW_DIR
from damsafe.research.http_client import SafeHTTPClient
from damsafe.research.mettur_reservoir import (
    FEET_TO_METRES,
    parse_numeric_value,
    parse_observation_date,
)
from damsafe.research.models import (
    ACCESS_MANUAL_APPROVAL,
    ACCESS_RESTRICTED,
    PROVENANCE_ESTIMATED,
    PROVENANCE_HYPOTHETICAL,
    PROVENANCE_INTERPOLATED,
    PROVENANCE_SURVEYED,
    PROVENANCE_UNVERIFIED_REFERENCE,
    RECORD_KIND_PORTAL_REFERENCE,
    DiscoveredRecord,
    ResearchConfig,
    SourceDefinition,
    now_iso,
)

logger = get_logger(__name__)

#: Dedicated immutable raw storage directory for surveyed river cross-sections.
DEFAULT_CROSS_SECTIONS_DIR: Path = DATA_RAW_DIR / "scientific" / "river_cross_sections"

#: Minimum stationing points required for a valid cross-section profile.
MIN_CROSS_SECTION_POINTS: int = 3

OFFICIAL_CROSS_SECTION_SOURCES: tuple[dict[str, str], ...] = (
    {
        "source_id": "tn_wrd",
        "name": "Tamil Nadu WRD — Downstream Cauvery Cross-Section Surveys",
        "url": "https://www.wrd.tn.gov.in/",
        "publisher": "Water Resources Department, Government of Tamil Nadu",
        "access_status": ACCESS_RESTRICTED,
        "blocker_reason": (
            "Surveyed cross-section profiles downstream of Mettur Dam are not "
            "published via a public machine-readable endpoint."
        ),
    },
    {
        "source_id": "cwc",
        "name": "Central Water Commission — River Cross-Section Records",
        "url": "https://cwc.gov.in/",
        "publisher": "Central Water Commission, Ministry of Jal Shakti, India",
        "access_status": ACCESS_MANUAL_APPROVAL,
        "blocker_reason": (
            "CWC interstate river cross-sections require formal request or "
            "authenticated portal access."
        ),
    },
)


def _unit_to_m(val: float | None, unit: str) -> float | None:
    if val is None:
        return None
    u = unit.lower().strip()
    if u in ("m", "metre", "metres", "meter", "meters"):
        return round(val, 6)
    if u in ("ft", "foot", "feet"):
        return round(val * FEET_TO_METRES, 6)
    return None


def _detect_len_unit(header: str) -> str:
    h = header.lower()
    if any(t in h for t in ("(ft)", "feet", "foot", " ft")):
        return "feet"
    if any(t in h for t in ("(m)", "metre", "meter", " m")):
        return "metres"
    return "metres"


@dataclass(frozen=True)
class CrossSectionPoint:
    """Single stationing point along a surveyed river cross-section."""

    station_raw: str
    station_m: float
    bed_elevation_raw: str
    bed_elevation_m: float
    station_unit: str = "metres"
    elevation_unit: str = "metres"
    x: float | None = None
    y: float | None = None
    bank_marker: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class CrossSectionProfile:
    """Validated channel cross-section profile."""

    section_id: str
    points: tuple[CrossSectionPoint, ...]
    crs: str | None
    vertical_datum: str | None
    source_id: str
    source_url: str
    publisher: str
    licence: str
    publication_date: str | None
    survey_date: str | None
    survey_method: str | None
    uncertainty_m: float | None
    provenance_class: str
    is_monotonic_stationing: bool
    retrieved_at: str
    raw_sha256: str
    dedup_key: str
    stationing_origin: str | None = None
    stationing_direction: str | None = None
    vertical_datum_status: str = "unverified"
    has_both_banks: bool | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["points"] = [p.to_dict() for p in self.points]
        data["point_count"] = len(self.points)
        return data


def parse_cross_sections_csv(
    csv_text: str,
    *,
    section_id: str,
    source_id: str,
    source_url: str,
    publisher: str,
    licence: str = "unverified",
    crs: str | None = None,
    vertical_datum: str | None = None,
    publication_date: str | None = None,
    survey_date: str | None = None,
    survey_method: str | None = None,
    uncertainty_m: float | None = None,
    provenance_class: str = PROVENANCE_SURVEYED,
    is_synthetic: bool = False,
    stationing_origin: str | None = None,
    stationing_direction: str | None = None,
    raw_sha256: str | None = None,
    retrieved_at: str | None = None,
) -> tuple[CrossSectionProfile | None, str]:
    """Parse a surveyed cross-section profile from CSV.

    Refuses to label synthetic profiles as ``surveyed``.
    """
    if is_synthetic and provenance_class == PROVENANCE_SURVEYED:
        return (
            None,
            "Scientific integrity violation: synthetic cross-sections must NEVER be labelled 'surveyed'.",
        )
    if not csv_text or not csv_text.strip():
        return None, "Empty cross-section CSV payload."

    rows = [r for r in csv.reader(io.StringIO(csv_text)) if any(c.strip() for c in r)]
    if len(rows) < 2:
        return None, "Cross-section CSV has fewer than 2 rows."

    headers = [h.strip().lower() for h in rows[0]]

    def _idx(*kws: str) -> int | None:
        for kw in kws:
            for i, h in enumerate(headers):
                if kw in h:
                    return i
        return None

    idx_st = _idx("station", "chainage", "offset", "distance")
    idx_el = _idx("bed_elevation", "bed elevation", "elevation", "rl", "bed_level")
    idx_x = _idx("lon", "easting", "x")
    idx_y = _idx("lat", "northing", "y")
    idx_bank = _idx("bank", "marker")

    if idx_st is None or idx_el is None:
        return None, "Cross-section CSV missing required station/offset and elevation columns."

    st_unit = _detect_len_unit(rows[0][idx_st])
    el_unit = _detect_len_unit(rows[0][idx_el])

    points: list[CrossSectionPoint] = []
    seen_st: set[float] = set()
    for row in rows[1:]:
        if max(idx_st, idx_el) >= len(row):
            continue
        st_raw = row[idx_st].strip()
        el_raw = row[idx_el].strip()
        st_val = _unit_to_m(parse_numeric_value(st_raw), st_unit)
        el_val = _unit_to_m(parse_numeric_value(el_raw), el_unit)
        if st_val is None or el_val is None or st_val in seen_st:
            continue
        seen_st.add(st_val)
        x_val = parse_numeric_value(row[idx_x]) if (idx_x is not None and idx_x < len(row)) else None
        y_val = parse_numeric_value(row[idx_y]) if (idx_y is not None and idx_y < len(row)) else None
        bank = row[idx_bank].strip() if (idx_bank is not None and idx_bank < len(row)) else None
        points.append(
            CrossSectionPoint(
                station_raw=st_raw,
                station_m=st_val,
                bed_elevation_raw=el_raw,
                bed_elevation_m=el_val,
                station_unit=st_unit,
                elevation_unit=el_unit,
                x=x_val,
                y=y_val,
                bank_marker=bank or None,
            )
        )

    if len(points) < MIN_CROSS_SECTION_POINTS:
        return (
            None,
            f"Insufficient cross-section points ({len(points)} < {MIN_CROSS_SECTION_POINTS}).",
        )

    stations = [p.station_m for p in points]
    monotonic = all(stations[i] < stations[i + 1] for i in range(len(stations) - 1))
    prov = (
        provenance_class
        if provenance_class
        in (
            PROVENANCE_SURVEYED,
            PROVENANCE_INTERPOLATED,
            PROVENANCE_ESTIMATED,
            PROVENANCE_HYPOTHETICAL,
        )
        else PROVENANCE_ESTIMATED
    )
    bank_labels = {(p.bank_marker or "").lower() for p in points if p.bank_marker}
    has_both_banks: bool | None = (
        ("left" in bank_labels and "right" in bank_labels) if bank_labels else None
    )
    vdatum_status = "declared_unverified" if vertical_datum else "unverified"

    sha = raw_sha256 or hashlib.sha256(csv_text.encode("utf-8", errors="replace")).hexdigest()
    profile = CrossSectionProfile(
        section_id=section_id,
        points=tuple(points),
        crs=crs,
        vertical_datum=vertical_datum,
        source_id=source_id,
        source_url=source_url,
        publisher=publisher,
        licence=licence,
        publication_date=parse_observation_date(publication_date) if publication_date else None,
        survey_date=parse_observation_date(survey_date) if survey_date else None,
        survey_method=survey_method,
        uncertainty_m=uncertainty_m,
        provenance_class=prov,
        is_monotonic_stationing=monotonic,
        retrieved_at=retrieved_at or now_iso(),
        raw_sha256=sha,
        dedup_key=f"{source_id}:xs:{section_id}:{sha[:12]}",
        stationing_origin=stationing_origin,
        stationing_direction=stationing_direction,
        vertical_datum_status=vdatum_status,
        has_both_banks=has_both_banks,
    )
    status = "parsed_cross_section" if monotonic else "parsed_non_monotonic_stationing"
    return profile, status


def save_cross_section_dataset(
    profile: CrossSectionProfile,
    *,
    raw_bytes: bytes,
    raw_ext: str = ".csv",
    output_dir: Path | None = None,
) -> tuple[Path, Path, bool]:
    """Save immutable raw cross-section file and normalized JSON without overwriting."""
    target_dir = output_dir if output_dir is not None else DEFAULT_CROSS_SECTIONS_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    ext = raw_ext if raw_ext.startswith(".") else f".{raw_ext}"

    for existing_json in sorted(target_dir.glob("*.json")):
        try:
            payload = json.loads(existing_json.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if payload.get("raw_sha256") == profile.raw_sha256 or (
            payload.get("dedup_key") == profile.dedup_key
        ):
            return existing_json, existing_json.with_suffix(ext), True

    stem = f"cauvery_xs_{profile.raw_sha256[:8]}"
    json_path = target_dir / f"{stem}.json"
    raw_path = target_dir / f"{stem}{ext}"
    if not raw_path.exists():
        raw_path.write_bytes(raw_bytes)
    if not json_path.exists():
        json_path.write_text(json.dumps(profile.to_dict(), indent=2), encoding="utf-8")
    return json_path, raw_path, False


def _stable_id(key: str) -> str:
    return f"xs_{hashlib.sha256(key.encode('utf-8')).hexdigest()[:12]}"


class CauveryCrossSectionConnector:
    """Investigates official agencies for downstream Cauvery cross-section surveys."""

    def __init__(
        self,
        source: SourceDefinition,
        http_client: SafeHTTPClient,
        *,
        candidate_urls: tuple[str, ...] = tuple(
            s["url"] for s in OFFICIAL_CROSS_SECTION_SOURCES
        ),
    ) -> None:
        self.source = source
        self.http_client = http_client
        self.candidate_urls = candidate_urls

    def discover(self, config: ResearchConfig) -> list[DiscoveredRecord]:
        """Report honest portal blockers when no public cross-section survey API exists."""
        reasons: list[str] = []
        for url in self.candidate_urls:
            resp = self.http_client.request(url, method="GET")
            if resp.blocked:
                reasons.append(f"{url}: {resp.blocker_reason}")
            elif not (200 <= resp.status < 300):
                reasons.append(f"{url}: {resp.blocker_reason or f'HTTP {resp.status}'}")
            else:
                reasons.append(f"{url}: no structured cross-section survey dataset exposed")

        return [
            DiscoveredRecord(
                record_id=_stable_id(f"unavailable:{self.source.source_id}"),
                source_id=self.source.source_id,
                title=f"{self.source.name} (No Public Cross-Section Survey Acquired)",
                data_category="river_cross_sections",
                provenance_class=PROVENANCE_UNVERIFIED_REFERENCE,
                publisher=self.source.publisher,
                source_url=self.candidate_urls[0] if self.candidate_urls else self.source.portal_url,
                licence="unverified (verify licence per official survey report)",
                usage_restrictions=self.source.usage_restrictions,
                access_status=self.source.access_status,
                blocker_reason="; ".join(reasons) or self.source.blocker_reason,
                record_kind=RECORD_KIND_PORTAL_REFERENCE,
                source_supports_category=True,
                contains_actual_measurements=False,
                is_downloaded=False,
                is_locally_available=False,
                measurement_validation_status="unverified_portal_only",
                raw_metadata={
                    "candidate_urls": list(self.candidate_urls),
                    "has_surveyed_profiles": False,
                },
            )
        ]
