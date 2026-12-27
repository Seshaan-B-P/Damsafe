"""Authoritative Mettur (Stanley Reservoir) elevation-area-capacity parser and connector.

Investigates official public sources (Tamil Nadu WRD, CWC, India-WRIS) for
structured elevation-area-capacity (E-A-C) tables and sedimentation survey
reports.

Scientific safeguards:
- Never constructs an E-A-C curve from a single daily Mettur snapshot or from
  FRL/full-capacity figures alone.
- Never invents missing elevations, areas, storages, dates, or vertical datums.
- Preserves original reported values, units, and immutable raw files under
  ``data/raw/hydrology/mettur_eac/`` with SHA-256 checksums.
- Distinguishes measured survey data (``surveyed``) from published secondary
  data (``published_secondary``), estimates (``estimated``), and hypothetical
  inputs (``hypothetical``).
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from damsafe.core.constants import PROVENANCE_ESTIMATED
from damsafe.core.logging import get_logger
from damsafe.core.paths import DATA_RAW_DIR
from damsafe.research.extraction import extract_html_tables
from damsafe.research.http_client import SafeHTTPClient
from damsafe.research.mettur_reservoir import (
    FEET_TO_METRES,
    MCFT_TO_MCM,
    extract_contextual_observation_date,
    parse_numeric_value,
    parse_observation_date,
)
from damsafe.research.models import (
    ACCESS_AUTH_REQUIRED,
    ACCESS_MANUAL_APPROVAL,
    ACCESS_PUBLIC_OPEN,
    ACCESS_RESTRICTED,
    ACCESS_UNREACHABLE,
    PROVENANCE_PUBLISHED_SECONDARY,
    PROVENANCE_SURVEYED,
    PROVENANCE_UNVERIFIED_REFERENCE,
    RECORD_KIND_DATASET,
    RECORD_KIND_PORTAL_REFERENCE,
    DiscoveredRecord,
    ResearchConfig,
    SourceDefinition,
    now_iso,
)

logger = get_logger(__name__)

#: Dedicated immutable raw storage directory for E-A-C tables/reports.
DEFAULT_METTUR_EAC_DIR: Path = DATA_RAW_DIR / "hydrology" / "mettur_eac"

#: Exact SI unit conversion constants (named and documented).
TMC_TO_MCM: float = 28.316846592
BCM_TO_MCM: float = 1000.0
HA_TO_KM2: float = 0.01
ACRE_TO_KM2: float = 0.0040468564224
M2_TO_KM2: float = 1e-6

#: Minimum distinct elevation-storage points required to treat a table as a curve.
MIN_CURVE_POINTS: int = 3

#: Official agency URLs investigated for Mettur (Stanley Reservoir) E-A-C tables.
OFFICIAL_EAC_SOURCES: tuple[dict[str, str], ...] = (
    {
        "source_id": "cwc",
        "name": "CWC Reservoir Sedimentation Assessment Series (Stanley / Mettur)",
        "url": "https://cwc.gov.in/",
        "publisher": "Central Water Commission, Ministry of Jal Shakti, India",
        "access_status": ACCESS_MANUAL_APPROVAL,
        "blocker_reason": (
            "No direct machine-readable E-A-C API/table published for Mettur Dam; "
            "sedimentation survey PDFs require manual portal navigation or request."
        ),
    },
    {
        "source_id": "india_wris",
        "name": "India-WRIS Reservoir Capacity & Sedimentation Repository",
        "url": "https://indiawris.gov.in/wris/",
        "publisher": "CWC & NRSC (ISRO)",
        "access_status": ACCESS_AUTH_REQUIRED,
        "blocker_reason": (
            "Bulk E-A-C table exports are session/CAPTCHA-gated via WebGIS; "
            "must not bypass access controls."
        ),
    },
    {
        "source_id": "tn_wrd",
        "name": "Tamil Nadu WRD Operational Stage-Capacity Lookup Table",
        "url": "https://www.wrd.tn.gov.in/",
        "publisher": "Water Resources Department, Government of Tamil Nadu",
        "access_status": ACCESS_RESTRICTED,
        "blocker_reason": (
            "Official foot-by-foot operational stage-capacity table is not exposed "
            "via a public machine-readable endpoint."
        ),
    },
)

_VERTICAL_DATUM_RE = re.compile(
    r"\b(EGM\s*96|EGM\s*2008|WGS\s*84|MSL|mean\s+sea\s+level|GTS\s+datum|NAVD\s*88)\b",
    re.IGNORECASE,
)


def _detect_elevation_unit(header: str) -> str:
    h = header.lower()
    if any(tok in h for tok in ("feet", "foot", "(ft)", " ft")):
        return "feet"
    if any(tok in h for tok in ("metre", "meter", "(m)", " m")):
        return "metres"
    return "unknown"


def _detect_area_unit(header: str) -> str:
    h = header.lower()
    if any(tok in h for tok in ("sq.km", "sq km", "km2", "km²")):
        return "km2"
    if any(tok in h for tok in ("ha", "hectare")):
        return "ha"
    if "acre" in h:
        return "acres"
    if any(tok in h for tok in ("sq.m", "m2", "m²")):
        return "m2"
    return "unknown"


def _detect_storage_unit(header: str) -> str:
    h = header.lower()
    if "bcm" in h or "billion cubic" in h:
        return "BCM"
    if "tmc" in h:
        return "TMC"
    if "mcft" in h or "m.cft" in h or "million cubic feet" in h:
        return "MCft"
    if "mcm" in h or "mm3" in h or "million cubic met" in h:
        return "MCM"
    return "unknown"


def _elevation_to_m(val: float | None, unit: str) -> float | None:
    if val is None:
        return None
    if unit == "feet":
        return round(val * FEET_TO_METRES, 6)
    if unit == "metres":
        return round(val, 6)
    return None


def _area_to_km2(val: float | None, unit: str) -> float | None:
    if val is None:
        return None
    if unit == "km2":
        return round(val, 6)
    if unit == "ha":
        return round(val * HA_TO_KM2, 6)
    if unit == "acres":
        return round(val * ACRE_TO_KM2, 6)
    if unit == "m2":
        return round(val * M2_TO_KM2, 6)
    return None


def _storage_to_mcm(val: float | None, unit: str) -> float | None:
    if val is None:
        return None
    if unit == "MCM":
        return round(val, 6)
    if unit == "MCft":
        return round(val * MCFT_TO_MCM, 6)
    if unit == "TMC":
        return round(val * TMC_TO_MCM, 6)
    if unit == "BCM":
        return round(val * BCM_TO_MCM, 6)
    return None


def _extract_vertical_datum(text: str) -> str | None:
    match = _VERTICAL_DATUM_RE.search(text)
    if not match:
        return None
    return " ".join(match.group(1).split())


def _match_header_idx(headers: list[str], *keywords: str) -> int | None:
    lowers = [h.lower().strip() for h in headers]
    for kw in keywords:
        for idx, h in enumerate(lowers):
            if kw in h:
                return idx
    return None


@dataclass(frozen=True)
class ElevationCapacityPoint:
    """Single elevation-area-capacity table row with raw and SI-normalized fields."""

    elevation_raw: str
    elevation_value: float
    elevation_unit: str
    elevation_m: float | None
    area_raw: str | None
    area_value: float | None
    area_unit: str | None
    area_km2: float | None
    storage_raw: str | None
    storage_value: float | None
    storage_unit: str | None
    storage_mcm: float | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ElevationCapacityTable:
    """Authoritative or secondary Mettur (Stanley Reservoir) E-A-C table."""

    reservoir_name: str
    points: tuple[ElevationCapacityPoint, ...]
    source_id: str
    source_url: str
    publisher: str
    licence: str
    publication_date: str | None
    survey_date: str | None
    observation_date: str | None
    vertical_datum: str | None
    measurement_method: str | None
    uncertainty: str | None
    provenance_class: str
    retrieved_at: str
    raw_sha256: str
    parsing_status: str
    dedup_key: str

    @property
    def is_complete_curve(self) -> bool:
        """True only when >= 3 monotonic elevation-storage points with valid SI values exist."""
        storage_pts = [
            p for p in self.points if p.elevation_m is not None and p.storage_mcm is not None
        ]
        if len(storage_pts) < MIN_CURVE_POINTS:
            return False
        elevations = [p.elevation_m for p in storage_pts if p.elevation_m is not None]
        return all(elevations[i] < elevations[i + 1] for i in range(len(elevations) - 1))

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["points"] = [p.to_dict() for p in self.points]
        data["point_count"] = len(self.points)
        data["is_complete_curve"] = self.is_complete_curve
        return data


def _build_table_from_rows(
    headers: list[str],
    rows: list[list[str]],
    *,
    context_text: str,
    source_id: str,
    source_url: str,
    publisher: str,
    licence: str,
    raw_sha256: str,
    retrieved_at: str | None = None,
    publication_date: str | None = None,
    survey_date: str | None = None,
    observation_date: str | None = None,
    vertical_datum: str | None = None,
    measurement_method: str | None = None,
    uncertainty: str | None = None,
    provenance_class: str = PROVENANCE_PUBLISHED_SECONDARY,
) -> tuple[ElevationCapacityTable | None, str]:
    idx_elev = _match_header_idx(headers, "elevation", "rl", "water level", "level", "depth")
    idx_area = _match_header_idx(headers, "water spread", "surface area", "area")
    idx_stor = _match_header_idx(headers, "capacity", "storage", "volume")
    if idx_elev is None or idx_stor is None:
        return None, "Table missing required elevation and storage/capacity columns."

    elev_unit = _detect_elevation_unit(headers[idx_elev])
    area_unit = _detect_area_unit(headers[idx_area]) if idx_area is not None else None
    stor_unit = _detect_storage_unit(headers[idx_stor])

    points: list[ElevationCapacityPoint] = []
    for row in rows:
        if idx_elev >= len(row):
            continue
        elev_raw = row[idx_elev].strip()
        elev_val = parse_numeric_value(elev_raw)
        if elev_val is None:
            continue

        area_raw = row[idx_area].strip() if (idx_area is not None and idx_area < len(row)) else None
        area_val = parse_numeric_value(area_raw)
        stor_raw = row[idx_stor].strip() if idx_stor < len(row) else None
        stor_val = parse_numeric_value(stor_raw)

        points.append(
            ElevationCapacityPoint(
                elevation_raw=elev_raw,
                elevation_value=elev_val,
                elevation_unit=elev_unit,
                elevation_m=_elevation_to_m(elev_val, elev_unit),
                area_raw=area_raw or None,
                area_value=area_val,
                area_unit=area_unit,
                area_km2=_area_to_km2(area_val, area_unit) if area_unit else None,
                storage_raw=stor_raw or None,
                storage_value=stor_val,
                storage_unit=stor_unit,
                storage_mcm=_storage_to_mcm(stor_val, stor_unit),
            )
        )

    if len(points) < MIN_CURVE_POINTS:
        return (
            None,
            f"Insufficient E-A-C points ({len(points)} < {MIN_CURVE_POINTS}); "
            "refusing to construct a curve from a single snapshot or FRL/capacity pair alone.",
        )

    # Sort check: never fabricate or reorder silently; flag non-monotonic elevations.
    elev_vals = [p.elevation_value for p in points]
    monotonic = all(elev_vals[i] < elev_vals[i + 1] for i in range(len(elev_vals) - 1))
    parsing_status = "parsed_curve" if monotonic else "parsed_non_monotonic_warning"

    pub_date = parse_observation_date(publication_date) if publication_date else None
    srv_date = parse_observation_date(survey_date) if survey_date else None
    obs_date = (
        parse_observation_date(observation_date)
        if observation_date
        else extract_contextual_observation_date(context_text)
    )
    datum = vertical_datum or _extract_vertical_datum(context_text)

    if provenance_class not in (
        PROVENANCE_SURVEYED,
        PROVENANCE_PUBLISHED_SECONDARY,
        PROVENANCE_ESTIMATED,
    ):
        provenance_class = PROVENANCE_PUBLISHED_SECONDARY

    table = ElevationCapacityTable(
        reservoir_name="Mettur (Stanley Reservoir)",
        points=tuple(points),
        source_id=source_id,
        source_url=source_url,
        publisher=publisher,
        licence=licence,
        publication_date=pub_date,
        survey_date=srv_date,
        observation_date=obs_date,
        vertical_datum=datum,
        measurement_method=measurement_method,
        uncertainty=uncertainty,
        provenance_class=provenance_class,
        retrieved_at=retrieved_at or now_iso(),
        raw_sha256=raw_sha256,
        parsing_status=parsing_status,
        dedup_key=f"{source_id}:eac:{raw_sha256[:12]}",
    )
    return table, parsing_status


def parse_elevation_capacity_html(
    html_text: str,
    *,
    source_id: str,
    source_url: str,
    publisher: str,
    licence: str,
    raw_sha256: str | None = None,
    **kwargs: Any,
) -> tuple[ElevationCapacityTable | None, str]:
    """Parse an authoritative E-A-C table from HTML without inventing missing values."""
    if not html_text or not html_text.strip():
        return None, "Empty HTML response received."
    tables = extract_html_tables(html_text)
    if not tables:
        msg = (
            "HTML contains <table> markup, but no valid multi-row table could be parsed."
            if "<table" in html_text.lower()
            else "No static HTML tables found."
        )
        return None, msg
    sha = raw_sha256 or hashlib.sha256(html_text.encode("utf-8", errors="replace")).hexdigest()
    last_reason = "No elevation-area-capacity table matched."
    for tbl in tables:
        headers = [str(h) for h in tbl.get("headers", [])]
        rows = [[str(c) for c in r] for r in tbl.get("rows", [])]
        table, reason = _build_table_from_rows(
            headers,
            rows,
            context_text=html_text,
            source_id=source_id,
            source_url=source_url,
            publisher=publisher,
            licence=licence,
            raw_sha256=sha,
            **kwargs,
        )
        if table is not None:
            return table, reason
        last_reason = reason
    return None, last_reason


def parse_elevation_capacity_csv(
    csv_text: str,
    *,
    source_id: str,
    source_url: str,
    publisher: str,
    licence: str,
    raw_sha256: str | None = None,
    **kwargs: Any,
) -> tuple[ElevationCapacityTable | None, str]:
    """Parse a structured CSV E-A-C table using stdlib :mod:`csv`."""
    if not csv_text or not csv_text.strip():
        return None, "Empty CSV payload received."
    reader = csv.reader(io.StringIO(csv_text))
    all_rows = [row for row in reader if any(cell.strip() for cell in row)]
    if len(all_rows) < 2:
        return None, "CSV payload has fewer than 2 rows."
    sha = raw_sha256 or hashlib.sha256(csv_text.encode("utf-8", errors="replace")).hexdigest()
    return _build_table_from_rows(
        all_rows[0],
        all_rows[1:],
        context_text=csv_text,
        source_id=source_id,
        source_url=source_url,
        publisher=publisher,
        licence=licence,
        raw_sha256=sha,
        **kwargs,
    )


def save_elevation_capacity_dataset(
    table: ElevationCapacityTable,
    *,
    raw_bytes: bytes,
    raw_ext: str = ".html",
    output_dir: Path | None = None,
) -> tuple[Path, Path, bool]:
    """Save immutable raw source bytes and normalized E-A-C JSON without overwriting."""
    target_dir = output_dir if output_dir is not None else DEFAULT_METTUR_EAC_DIR
    target_dir.mkdir(parents=True, exist_ok=True)

    for existing_json in sorted(target_dir.glob("*.json")):
        try:
            payload = json.loads(existing_json.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if payload.get("dedup_key") == table.dedup_key or (
            payload.get("raw_sha256") == table.raw_sha256
        ):
            ext = raw_ext if raw_ext.startswith(".") else f".{raw_ext}"
            return existing_json, existing_json.with_suffix(ext), True

    ext = raw_ext if raw_ext.startswith(".") else f".{raw_ext}"
    stem = f"mettur_eac_{table.raw_sha256[:8]}"
    json_path = target_dir / f"{stem}.json"
    raw_path = target_dir / f"{stem}{ext}"
    if not raw_path.exists():
        raw_path.write_bytes(raw_bytes)
    if not json_path.exists():
        json_path.write_text(
            json.dumps(table.to_dict(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    return json_path, raw_path, False


def _stable_eac_id(key: str) -> str:
    return f"mettur_eac_{hashlib.sha256(key.encode('utf-8')).hexdigest()[:12]}"


class ElevationCapacityConnector:
    """Investigates official sources for authoritative Mettur E-A-C curves."""

    def __init__(
        self,
        source: SourceDefinition,
        http_client: SafeHTTPClient,
        *,
        candidate_urls: tuple[str, ...] = (),
        output_dir: Path | None = None,
        persist_raw: bool = True,
    ) -> None:
        self.source = source
        self.http_client = http_client
        self.candidate_urls = candidate_urls or tuple(
            s["url"] for s in OFFICIAL_EAC_SOURCES if s["source_id"] == source.source_id
        )
        self.output_dir = output_dir
        self.persist_raw = persist_raw

    def discover(self, config: ResearchConfig) -> list[DiscoveredRecord]:
        """Probe candidate official URLs and report honest access limitations if gated."""
        failure_reasons: list[str] = []
        last_status = self.source.access_status or ACCESS_UNREACHABLE
        last_url = self.candidate_urls[0] if self.candidate_urls else self.source.portal_url

        for url in self.candidate_urls:
            last_url = url
            resp = self.http_client.request(url, method="GET")
            if resp.blocked:
                last_status = ACCESS_AUTH_REQUIRED
                failure_reasons.append(f"{url}: {resp.blocker_reason}")
                continue
            if not (200 <= resp.status < 300):
                last_status = ACCESS_UNREACHABLE
                failure_reasons.append(f"{url}: {resp.blocker_reason or f'HTTP {resp.status}'}")
                continue

            raw_bytes = resp.body
            raw_sha = hashlib.sha256(raw_bytes).hexdigest()
            text = resp.text("utf-8")
            ctype = resp.headers.get("content-type", "").lower()
            is_csv = "csv" in ctype or url.lower().endswith(".csv")
            if is_csv:
                table, reason = parse_elevation_capacity_csv(
                    text,
                    source_id=self.source.source_id,
                    source_url=url,
                    publisher=self.source.publisher,
                    licence=self.source.licence,
                    raw_sha256=raw_sha,
                )
            else:
                table, reason = parse_elevation_capacity_html(
                    text,
                    source_id=self.source.source_id,
                    source_url=url,
                    publisher=self.source.publisher,
                    licence=self.source.licence,
                    raw_sha256=raw_sha,
                )

            if table is None:
                last_status = ACCESS_PUBLIC_OPEN
                failure_reasons.append(f"{url}: {reason}")
                continue

            local_json: str | None = None
            local_raw: str | None = None
            is_dup = False
            if self.persist_raw:
                target = (
                    self.output_dir
                    if self.output_dir is not None
                    else config.raw_base_dir / "hydrology" / "mettur_eac"
                )
                jp, rp, is_dup = save_elevation_capacity_dataset(
                    table,
                    raw_bytes=raw_bytes,
                    raw_ext=".csv" if is_csv else ".html",
                    output_dir=target,
                )
                local_json, local_raw = str(jp), str(rp)

            return [
                DiscoveredRecord(
                    record_id=_stable_eac_id(table.dedup_key),
                    source_id=self.source.source_id,
                    title=f"Mettur (Stanley Reservoir) Elevation-Area-Capacity Table ({len(table.points)} pts)",
                    data_category="reservoir_elevation_storage",
                    provenance_class=table.provenance_class,
                    publisher=table.publisher,
                    source_url=url,
                    publication_date=table.publication_date,
                    licence=table.licence,
                    access_status=ACCESS_PUBLIC_OPEN,
                    file_format=".json",
                    spatial_coverage={
                        "location": "Mettur Dam / Stanley Reservoir",
                        "river": "Cauvery",
                        "state": "Tamil Nadu",
                    },
                    temporal_coverage=(
                        {"start": table.survey_date, "end": table.survey_date}
                        if table.survey_date
                        else None
                    ),
                    units="m, km2, MCM (normalized from reported units)",
                    vertical_datum=table.vertical_datum,
                    record_kind=RECORD_KIND_DATASET,
                    source_supports_category=True,
                    contains_actual_measurements=table.is_complete_curve,
                    is_downloaded=local_json is not None,
                    is_locally_available=local_json is not None,
                    measurement_validation_status=(
                        "verified_empirical" if table.is_complete_curve else "parsed_incomplete"
                    ),
                    raw_metadata={
                        "eac_table": table.to_dict(),
                        "raw_sha256": table.raw_sha256,
                        "dedup_key": table.dedup_key,
                        "is_duplicate": is_dup,
                        "local_json_path": local_json,
                        "local_raw_path": local_raw,
                        "date_status": (
                            "published"
                            if (table.survey_date or table.observation_date)
                            else "retrieval_date_only"
                        ),
                    },
                )
            ]

        return [
            DiscoveredRecord(
                record_id=_stable_eac_id(f"unavailable:{self.source.source_id}:{last_url}"),
                source_id=self.source.source_id,
                title=f"{self.source.name} — Mettur E-A-C Table (Not Directly Accessible)",
                data_category="reservoir_elevation_storage",
                provenance_class=PROVENANCE_UNVERIFIED_REFERENCE,
                publisher=self.source.publisher,
                source_url=last_url,
                licence=self.source.licence,
                usage_restrictions=self.source.usage_restrictions,
                access_status=last_status,
                blocker_reason="; ".join(failure_reasons) or self.source.blocker_reason,
                record_kind=RECORD_KIND_PORTAL_REFERENCE,
                source_supports_category=True,
                contains_actual_measurements=False,
                is_downloaded=False,
                is_locally_available=False,
                measurement_validation_status="unverified_portal_only",
                raw_metadata={
                    "candidate_urls": list(self.candidate_urls),
                    "gap_note": (
                        "No authoritative multi-point E-A-C table acquired. "
                        "Refusing to construct a curve from the single Mettur snapshot "
                        "or FRL/full-capacity figures alone."
                    ),
                },
            )
        ]
