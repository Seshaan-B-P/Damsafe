"""Automated acquisition connector for official Mettur reservoir observations.

Sources (official Tamil Nadu public reservoir status portals):
- Primary:     https://tnagriculture.in/ARS/home/reservoir/
- Alternative: https://www.tnagrisnet.tn.gov.in/home/reservoir/

Scientific safeguards:
- Extracts only values actually present in a parsed Mettur/Stanley Reservoir
  HTML table row with a valid calendar observation date.
- Preserves original reported values, units, and raw HTML snapshots immutably
  under ``data/raw/hydrology/mettur_reservoir/`` (never overwrites).
- Normalizes reported imperial units (feet, MCft, cusecs) into SI fields
  using exact documented conversion factors.
- Never classifies a portal page, empty table, or changed layout as an
  empirical observation.
- Never treats reservoir inflow as downstream Cauvery gauge discharge.
- Never infers historical time series from a single daily snapshot.
- Never bypasses authentication, CAPTCHA, or access restrictions.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from damsafe.core.logging import get_logger
from damsafe.core.paths import DATA_RAW_DIR
from damsafe.research.extraction import extract_html_tables
from damsafe.research.http_client import SafeHTTPClient
from damsafe.research.models import (
    ACCESS_AUTH_REQUIRED,
    ACCESS_PUBLIC_OPEN,
    ACCESS_UNREACHABLE,
    PROVENANCE_DIRECTLY_OBSERVED,
    PROVENANCE_ESTIMATED,
    RECORD_KIND_MEASUREMENT_RECORD,
    RECORD_KIND_PORTAL_REFERENCE,
    DiscoveredRecord,
    ResearchConfig,
    SourceDefinition,
    now_iso,
)

logger = get_logger(__name__)

#: Official primary and alternative URLs for Tamil Nadu reservoir status.
PRIMARY_METTUR_RESERVOIR_URL: str = "https://tnagriculture.in/ARS/home/reservoir/"
ARS_ALT_METTUR_RESERVOIR_URL: str = "https://www.tnagrisnet.tn.gov.in/ARS/home/reservoir"
PEOPLE_APP_METTUR_RESERVOIR_URL: str = "https://tnagriculture.in/people_app/more/reservoir/en/"
ALTERNATIVE_METTUR_RESERVOIR_URL: str = "https://www.tnagrisnet.tn.gov.in/home/reservoir/"

DEFAULT_CANDIDATE_URLS: tuple[str, ...] = (
    PRIMARY_METTUR_RESERVOIR_URL,
    ARS_ALT_METTUR_RESERVOIR_URL,
    PEOPLE_APP_METTUR_RESERVOIR_URL,
    ALTERNATIVE_METTUR_RESERVOIR_URL,
)

#: Dedicated raw storage directory for immutable Mettur reservoir snapshots.
DEFAULT_METTUR_RESERVOIR_DIR: Path = DATA_RAW_DIR / "hydrology" / "mettur_reservoir"

#: Exact physical unit conversion constants (ISO 80000 / international foot = 0.3048 m).
FEET_TO_METRES: float = 0.3048
MCFT_TO_MCM: float = 0.028316846592
CUSECS_TO_CUMECS: float = 0.028316846592

#: Regex patterns for calendar observation dates published in portal headers/cells.
_ISO_DATE_RE = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
_DMY_NUM_RE = re.compile(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})\b")
_DMY_TEXT_RE = re.compile(
    r"\b(\d{1,2})\s+"
    r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|"
    r"jul(?:y)?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
    r"\s+(\d{4})\b",
    re.IGNORECASE,
)
_NUMBER_RE = re.compile(r"-?\d+(?:,\d{3})*(?:\.\d+)?")

_MONTH_MAP: dict[str, int] = {
    "jan": 1,
    "feb": 2,
    "mar": 3,
    "apr": 4,
    "may": 5,
    "jun": 6,
    "jul": 7,
    "aug": 8,
    "sep": 9,
    "oct": 10,
    "nov": 11,
    "dec": 12,
}


def parse_observation_date(text: str | None) -> str | None:
    """Parse and strictly validate a calendar date string into ISO ``YYYY-MM-DD``.

    Returns ``None`` if no valid calendar date is found (e.g. ``2026-02-30``
    or ``99/99/2026`` are rejected).
    """
    if not text:
        return None

    m_iso = _ISO_DATE_RE.search(text)
    if m_iso:
        year, month, day = int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))
        try:
            return datetime.date(year, month, day).isoformat()
        except ValueError:
            return None

    m_dmy = _DMY_NUM_RE.search(text)
    if m_dmy:
        day, month, year = int(m_dmy.group(1)), int(m_dmy.group(2)), int(m_dmy.group(3))
        try:
            return datetime.date(year, month, day).isoformat()
        except ValueError:
            return None

    m_txt = _DMY_TEXT_RE.search(text)
    if m_txt:
        day = int(m_txt.group(1))
        month_key = m_txt.group(2)[:3].lower()
        year = int(m_txt.group(3))
        month = _MONTH_MAP.get(month_key)
        if month is not None:
            try:
                return datetime.date(year, month, day).isoformat()
            except ValueError:
                return None

    return None


#: Explicit contextual label pattern for published observation dates only.
#: Prevents matching random footer, copyright, clock, or retrieval dates.
_OBSERVATION_DATE_LABEL_RE = re.compile(
    r"(?:observation\s+date|observed\s+on|status\s+as\s+on|water\s+level\s+as\s+on|"
    r"reservoir\s+(?:status|levels?|data)\s+as\s+(?:on|of)|as\s+on|as\s+of)"
    r"\s*[:\-]?\s*([^\n<]{0,40})",
    re.IGNORECASE,
)


def extract_contextual_observation_date(text: str | None) -> str | None:
    """Extract an observation date ONLY when anchored to an explicit observation label.

    Never treats arbitrary page dates, footers, clocks, or retrieval dates as
    an observation date.
    """
    if not text:
        return None
    for match in _OBSERVATION_DATE_LABEL_RE.finditer(text):
        snippet = match.group(1)
        parsed = parse_observation_date(snippet)
        if parsed is not None:
            return parsed
    return None


def parse_numeric_value(raw: str | None) -> float | None:
    """Extract a numeric value from a table cell, returning ``None`` if missing."""
    if raw is None:
        return None
    cleaned = raw.strip()
    if not cleaned or cleaned.lower() in {"-", "--", "na", "n/a", "nil", "null", "none"}:
        return None
    match = _NUMBER_RE.search(cleaned)
    if not match:
        return None
    return float(match.group(0).replace(",", ""))


def _convert_opt(value: float | None, factor: float) -> float | None:
    if value is None:
        return None
    return round(value * factor, 6)


def _match_column_index(
    headers: list[str],
    *keywords: str,
    exclude: tuple[str, ...] = (),
) -> int | None:
    """Return index of first header matching keywords in priority order."""
    normalized = [h.lower().strip() for h in headers]
    for kw in keywords:
        for idx, h_low in enumerate(normalized):
            if exclude and any(ex in h_low for ex in exclude):
                continue
            if kw in h_low:
                return idx
    return None


#: Regex to discover potential public JSON/API endpoints referenced in JS bundles.
_API_HINT_RE = re.compile(
    r"""(?:fetch|axios\.get|\.get|url\s*[:=])\s*\(?\s*['"]([^'"]*(?:api|reservoir|mettur|data)[^'"]*)['"]""",
    re.IGNORECASE,
)


def detect_api_hints(html_text: str) -> list[str]:
    """Extract possible JS/API endpoint clues from inline scripts (diagnostic only)."""
    hints: list[str] = []
    for match in _API_HINT_RE.finditer(html_text):
        candidate = match.group(1).strip()
        if candidate and candidate not in hints:
            hints.append(candidate)
    return hints[:10]


def _strip_html_text(html_text: str) -> str:
    """Extract plain text from HTML for date-banner scanning."""
    no_scripts = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html_text, flags=re.IGNORECASE | re.DOTALL)
    plain = re.sub(r"<[^>]+>", " ", no_scripts)
    return " ".join(plain.split())


@dataclass(frozen=True)
class MetturReservoirObservation:
    """Structured daily Mettur (Stanley) Reservoir observation record."""

    observation_date: str | None
    reservoir_name: str
    # Original reported values & units preserved verbatim
    level_ft: float | None
    level_raw: str | None
    level_unit: str
    storage_mcft: float | None
    storage_raw: str | None
    storage_unit: str
    inflow_cusecs: float | None
    inflow_raw: str | None
    inflow_unit: str
    outflow_cusecs: float | None
    outflow_raw: str | None
    outflow_unit: str
    full_depth_ft: float | None
    full_depth_raw: str | None
    full_depth_unit: str
    full_capacity_mcft: float | None
    full_capacity_raw: str | None
    full_capacity_unit: str
    # Normalized SI values
    level_m: float | None
    storage_mcm: float | None
    inflow_m3_s: float | None
    outflow_m3_s: float | None
    full_depth_m: float | None
    full_capacity_mcm: float | None
    # Provenance & integrity metadata
    source_id: str
    source_url: str
    publisher: str
    retrieved_at: str
    raw_sha256: str
    licence: str
    access_status: str
    parsing_status: str
    dedup_key: str
    layout_type: str = "ars_full_table"
    notes: str = (
        "Single daily snapshot from official Tamil Nadu portal. "
        "Reservoir inflow is NOT downstream Cauvery gauge discharge. "
        "Historical time series are NOT inferred from this snapshot."
    )

    def is_full_ars_record(self) -> bool:
        """Return ``True`` if storage and capacity are present alongside level/flow."""
        return all(
            v is not None
            for v in (
                self.level_ft,
                self.storage_mcft,
                self.inflow_cusecs,
                self.outflow_cusecs,
                self.full_capacity_mcft,
            )
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize observation to a JSON-compatible dict."""
        return asdict(self)

    def has_core_measurements(self) -> bool:
        """Return ``True`` if at least one core level/storage/flow value exists."""
        return any(
            val is not None
            for val in (self.level_ft, self.storage_mcft, self.inflow_cusecs, self.outflow_cusecs)
        )


def parse_mettur_reservoir_json(
    payload: Any,
    *,
    source_url: str,
    source_id: str = "tn_agrisnet",
    publisher: str = "Department of Agriculture / WRD, Government of Tamil Nadu",
    licence: str = "Open Data (Government of Tamil Nadu public status bulletin)",
    raw_sha256: str | None = None,
    retrieved_at: str | None = None,
) -> tuple[MetturReservoirObservation | None, str]:
    """Parse a Mettur/Stanley Reservoir observation from a structured JSON API payload."""
    rows: list[dict[str, Any]] = []
    if isinstance(payload, list):
        rows = [item for item in payload if isinstance(item, dict)]
    elif isinstance(payload, dict):
        for key in ("data", "reservoirs", "results", "records", "items"):
            val = payload.get(key)
            if isinstance(val, list):
                rows = [item for item in val if isinstance(item, dict)]
                break
        if not rows:
            rows = [payload]

    raw_str = json.dumps(payload, sort_keys=True, default=str)
    sha = raw_sha256 or hashlib.sha256(raw_str.encode("utf-8")).hexdigest()
    timestamp = retrieved_at or now_iso()

    for item in rows:
        name = str(
            item.get("reservoir_name")
            or item.get("reservoir")
            or item.get("dam_name")
            or item.get("name")
            or ""
        ).strip()
        if "mettur" not in name.lower() and "stanley" not in name.lower():
            continue
        obs_date = parse_observation_date(
            str(
                item.get("observation_date")
                or item.get("date")
                or item.get("as_on_date")
                or ""
            )
        )
        if not obs_date:
            return None, "Mettur JSON record found, but observation date is missing or invalid."

        def _get(obj: dict[str, Any], *keys: str) -> str | None:
            for k in keys:
                if k in obj and obj[k] is not None and str(obj[k]).strip():
                    return str(obj[k]).strip()
            return None

        level_raw = _get(item, "level_ft", "current_level", "water_level", "level")
        storage_raw = _get(item, "storage_mcft", "current_storage", "storage")
        inflow_raw = _get(item, "inflow_cusecs", "current_inflow", "inflow")
        outflow_raw = _get(item, "outflow_cusecs", "current_outflow", "outflow")
        full_depth_raw = _get(item, "full_depth_ft", "full_depth", "frl")
        full_cap_raw = _get(item, "full_capacity_mcft", "full_capacity", "capacity")

        level_ft = parse_numeric_value(level_raw)
        storage_mcft = parse_numeric_value(storage_raw)
        inflow_cusecs = parse_numeric_value(inflow_raw)
        outflow_cusecs = parse_numeric_value(outflow_raw)
        full_depth_ft = parse_numeric_value(full_depth_raw)
        full_cap_mcft = parse_numeric_value(full_cap_raw)

        slug = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or "mettur"
        parsing_status = (
            "parsed_verified"
            if all(v is not None for v in (level_ft, storage_mcft, inflow_cusecs, outflow_cusecs))
            else "parsed_incomplete"
        )
        obs = MetturReservoirObservation(
            observation_date=obs_date,
            reservoir_name=name,
            level_ft=level_ft,
            level_raw=level_raw,
            level_unit="feet",
            storage_mcft=storage_mcft,
            storage_raw=storage_raw,
            storage_unit="MCft",
            inflow_cusecs=inflow_cusecs,
            inflow_raw=inflow_raw,
            inflow_unit="cusecs",
            outflow_cusecs=outflow_cusecs,
            outflow_raw=outflow_raw,
            outflow_unit="cusecs",
            full_depth_ft=full_depth_ft,
            full_depth_raw=full_depth_raw,
            full_depth_unit="feet",
            full_capacity_mcft=full_cap_mcft,
            full_capacity_raw=full_cap_raw,
            full_capacity_unit="MCft",
            level_m=_convert_opt(level_ft, FEET_TO_METRES),
            storage_mcm=_convert_opt(storage_mcft, MCFT_TO_MCM),
            inflow_m3_s=_convert_opt(inflow_cusecs, CUSECS_TO_CUMECS),
            outflow_m3_s=_convert_opt(outflow_cusecs, CUSECS_TO_CUMECS),
            full_depth_m=_convert_opt(full_depth_ft, FEET_TO_METRES),
            full_capacity_mcm=_convert_opt(full_cap_mcft, MCFT_TO_MCM),
            source_id=source_id,
            source_url=source_url,
            publisher=publisher,
            retrieved_at=timestamp,
            raw_sha256=sha,
            licence=licence,
            access_status=ACCESS_PUBLIC_OPEN,
            parsing_status=parsing_status,
            dedup_key=f"{source_id}:{obs_date}:{slug}",
            layout_type="structured_json",
        )
        if not obs.has_core_measurements():
            return None, "Mettur JSON record found, but all core measurement values are missing."
        return obs, parsing_status
    return None, "JSON payload did not contain a Mettur/Stanley Reservoir record."


def _parse_reduced_status_text(
    html_text: str,
    *,
    source_url: str,
    source_id: str,
    publisher: str,
    licence: str,
    raw_sha256: str,
    retrieved_at: str,
    explicit_date: str | None = None,
) -> tuple[MetturReservoirObservation | None, str]:
    """Parse the alternate ``people_app`` reduced status layout (no storage/capacity invented)."""
    plain = _strip_html_text(html_text)
    if "mettur" not in plain.lower() and "stanley" not in plain.lower():
        return None, "No Mettur/Stanley Reservoir text found in alternate status layout."

    obs_date = parse_observation_date(explicit_date) if explicit_date else parse_observation_date(plain)
    if not obs_date:
        return None, "Alternate status layout mentions Mettur, but observation date is missing or invalid."

    def _extract_label(pattern: str) -> str | None:
        m = re.search(pattern, plain, re.IGNORECASE)
        return m.group(1).strip() if m else None

    full_depth_raw = _extract_label(r"(?:full\s*depth|frl)[^\d-]{0,20}(-?\d+(?:,\d{3})*(?:\.\d+)?)")
    level_raw = _extract_label(r"(?:present\s*level|current\s*level|water\s*level|\blevel\b)[^\d-]{0,20}(-?\d+(?:,\d{3})*(?:\.\d+)?)")
    inflow_raw = _extract_label(r"\binflow\b[^\d-]{0,20}(-?\d+(?:,\d{3})*(?:\.\d+)?)")
    outflow_raw = _extract_label(r"\boutflow\b[^\d-]{0,20}(-?\d+(?:,\d{3})*(?:\.\d+)?)")

    level_ft = parse_numeric_value(level_raw)
    inflow_cusecs = parse_numeric_value(inflow_raw)
    outflow_cusecs = parse_numeric_value(outflow_raw)
    full_depth_ft = parse_numeric_value(full_depth_raw)

    obs = MetturReservoirObservation(
        observation_date=obs_date,
        reservoir_name="Mettur",
        level_ft=level_ft,
        level_raw=level_raw,
        level_unit="feet",
        storage_mcft=None,
        storage_raw=None,
        storage_unit="MCft",
        inflow_cusecs=inflow_cusecs,
        inflow_raw=inflow_raw,
        inflow_unit="cusecs",
        outflow_cusecs=outflow_cusecs,
        outflow_raw=outflow_raw,
        outflow_unit="cusecs",
        full_depth_ft=full_depth_ft,
        full_depth_raw=full_depth_raw,
        full_depth_unit="feet",
        full_capacity_mcft=None,
        full_capacity_raw=None,
        full_capacity_unit="MCft",
        level_m=_convert_opt(level_ft, FEET_TO_METRES),
        storage_mcm=None,
        inflow_m3_s=_convert_opt(inflow_cusecs, CUSECS_TO_CUMECS),
        outflow_m3_s=_convert_opt(outflow_cusecs, CUSECS_TO_CUMECS),
        full_depth_m=_convert_opt(full_depth_ft, FEET_TO_METRES),
        full_capacity_mcm=None,
        source_id=source_id,
        source_url=source_url,
        publisher=publisher,
        retrieved_at=retrieved_at,
        raw_sha256=raw_sha256,
        licence=licence,
        access_status=ACCESS_PUBLIC_OPEN,
        parsing_status="parsed_reduced_layout",
        dedup_key=f"{source_id}:{obs_date}:mettur",
        layout_type="people_app_reduced",
        notes=(
            "Parsed from alternate reduced status layout (storage and full capacity "
            "are NOT published on this layout and are left null). Reservoir inflow is "
            "NOT downstream Cauvery gauge discharge."
        ),
    )
    if not obs.has_core_measurements():
        return None, "Alternate status layout matched Mettur, but no numeric measurements were parsed."
    return obs, "parsed_reduced_layout"


def parse_mettur_reservoir_html(
    html_text: str,
    *,
    source_url: str,
    source_id: str = "tn_agrisnet",
    publisher: str = "Department of Agriculture / WRD, Government of Tamil Nadu",
    licence: str = "Open Data (Government of Tamil Nadu public status bulletin)",
    raw_sha256: str | None = None,
    retrieved_at: str | None = None,
    explicit_date: str | None = None,
) -> tuple[MetturReservoirObservation | None, str]:
    """Parse a Mettur/Stanley Reservoir observation row from official portal HTML.

    Returns:
        Tuple of ``(observation_or_none, status_reason)``.
    """
    if not html_text or not html_text.strip():
        return None, "Empty HTML response received from reservoir portal."

    tables = extract_html_tables(html_text)
    sha = raw_sha256 or hashlib.sha256(html_text.encode("utf-8", errors="replace")).hexdigest()
    timestamp = retrieved_at or now_iso()

    if not tables:
        if "people_app" in source_url.lower():
            return _parse_reduced_status_text(
                html_text,
                source_url=source_url,
                source_id=source_id,
                publisher=publisher,
                licence=licence,
                raw_sha256=sha,
                retrieved_at=timestamp,
                explicit_date=explicit_date,
            )
        hints = detect_api_hints(html_text)
        hint_suffix = f" Detected API hints: {', '.join(hints)}." if hints else ""
        if "<table" in html_text.lower():
            return None, (
                "HTML contains <table> markup, but no valid multi-row table could be "
                f"parsed (malformed or empty table).{hint_suffix}"
            )
        return None, (
            "No static HTML tables found (portal layout changed or JS-rendered)."
            f"{hint_suffix}"
        )

    page_text = _strip_html_text(html_text)
    page_date = (
        parse_observation_date(explicit_date)
        if explicit_date
        else extract_contextual_observation_date(page_text)
    )

    for tbl in tables:
        headers = [str(h).strip() for h in tbl.get("headers", [])]
        rows = tbl.get("rows", [])
        if not headers or not rows:
            continue

        # Identify column indices dynamically in priority order, excluding last-year columns.
        _prev_excl = ("last year", "previous year", "prev year", "last yr")
        idx_name = _match_column_index(headers, "reservoir", "dam", "name")
        idx_date = _match_column_index(headers, "date", "as on")
        idx_full_depth = _match_column_index(headers, "full depth", "frl", "max depth")
        idx_full_cap = _match_column_index(headers, "full capacity", "capacity")
        idx_level = _match_column_index(
            headers, "current year level", "current level", "present level", "level", exclude=_prev_excl
        )
        idx_storage = _match_column_index(
            headers, "current year storage", "current storage", "present storage", "storage", exclude=_prev_excl
        )
        idx_inflow = _match_column_index(
            headers, "current year inflow", "current inflow", "inflow", exclude=_prev_excl
        )
        idx_outflow = _match_column_index(
            headers, "current year outflow", "current outflow", "outflow", exclude=_prev_excl
        )

        for row in rows:
            row_strs = [str(c).strip() for c in row]
            name_cell = row_strs[idx_name] if (idx_name is not None and idx_name < len(row_strs)) else " ".join(row_strs)
            if "mettur" not in name_cell.lower() and "stanley" not in name_cell.lower():
                continue

            row_date = (
                parse_observation_date(row_strs[idx_date])
                if (idx_date is not None and idx_date < len(row_strs))
                else None
            )
            obs_date = row_date or page_date

            def _cell(index: int | None, _r: list[str] = row_strs) -> str | None:
                if index is None or index >= len(_r):
                    return None
                val = _r[index].strip()
                return val or None

            level_raw = _cell(idx_level)
            storage_raw = _cell(idx_storage)
            inflow_raw = _cell(idx_inflow)
            outflow_raw = _cell(idx_outflow)
            full_depth_raw = _cell(idx_full_depth)
            full_cap_raw = _cell(idx_full_cap)

            level_ft = parse_numeric_value(level_raw)
            storage_mcft = parse_numeric_value(storage_raw)
            inflow_cusecs = parse_numeric_value(inflow_raw)
            outflow_cusecs = parse_numeric_value(outflow_raw)
            full_depth_ft = parse_numeric_value(full_depth_raw)
            full_cap_mcft = parse_numeric_value(full_cap_raw)

            if obs_date is None:
                parsing_status = "parsed_undated_snapshot"
            elif all(v is not None for v in (level_ft, storage_mcft, inflow_cusecs, outflow_cusecs)):
                parsing_status = "parsed_verified"
            else:
                parsing_status = "parsed_incomplete"
            res_name = name_cell if idx_name is not None else "Mettur Reservoir"
            slug = re.sub(r"[^a-z0-9]+", "_", res_name.lower()).strip("_") or "mettur"
            dedup_key = (
                f"{source_id}:{obs_date}:{slug}"
                if obs_date is not None
                else f"{source_id}:undated:{sha[:12]}:{slug}"
            )

            obs = MetturReservoirObservation(
                observation_date=obs_date,
                reservoir_name=res_name,
                level_ft=level_ft,
                level_raw=level_raw,
                level_unit="feet",
                storage_mcft=storage_mcft,
                storage_raw=storage_raw,
                storage_unit="MCft",
                inflow_cusecs=inflow_cusecs,
                inflow_raw=inflow_raw,
                inflow_unit="cusecs",
                outflow_cusecs=outflow_cusecs,
                outflow_raw=outflow_raw,
                outflow_unit="cusecs",
                full_depth_ft=full_depth_ft,
                full_depth_raw=full_depth_raw,
                full_depth_unit="feet",
                full_capacity_mcft=full_cap_mcft,
                full_capacity_raw=full_cap_raw,
                full_capacity_unit="MCft",
                level_m=_convert_opt(level_ft, FEET_TO_METRES),
                storage_mcm=_convert_opt(storage_mcft, MCFT_TO_MCM),
                inflow_m3_s=_convert_opt(inflow_cusecs, CUSECS_TO_CUMECS),
                outflow_m3_s=_convert_opt(outflow_cusecs, CUSECS_TO_CUMECS),
                full_depth_m=_convert_opt(full_depth_ft, FEET_TO_METRES),
                full_capacity_mcm=_convert_opt(full_cap_mcft, MCFT_TO_MCM),
                source_id=source_id,
                source_url=source_url,
                publisher=publisher,
                retrieved_at=timestamp,
                raw_sha256=sha,
                licence=licence,
                access_status=ACCESS_PUBLIC_OPEN,
                parsing_status=parsing_status,
                dedup_key=dedup_key,
            )
            if not obs.has_core_measurements():
                return None, "Mettur row parsed, but all core measurement values are missing."
            return obs, parsing_status

    return None, "HTML tables found, but no Mettur/Stanley Reservoir row matched."


def save_mettur_observation(
    obs: MetturReservoirObservation,
    *,
    raw_html: bytes,
    output_dir: Path | None = None,
) -> tuple[Path, Path, bool]:
    """Persist an observation JSON and raw HTML snapshot without overwriting.

    Deduplicates using ``obs.dedup_key`` (source identity + observation date).

    Returns:
        Tuple of ``(obs_json_path, raw_html_path, is_duplicate)``.
    """
    target_dir = output_dir if output_dir is not None else DEFAULT_METTUR_RESERVOIR_DIR
    target_dir.mkdir(parents=True, exist_ok=True)

    # Check existing records for matching dedup_key before writing anything.
    for existing_json in sorted(target_dir.glob("*.json")):
        try:
            payload = json.loads(existing_json.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if payload.get("dedup_key") == obs.dedup_key:
            raw_candidate = existing_json.with_suffix(".html")
            return existing_json, raw_candidate, True

    date_label = obs.observation_date if obs.observation_date is not None else "undated"
    stem = f"mettur_{date_label}_{obs.raw_sha256[:8]}"
    obs_path = target_dir / f"{stem}.json"
    raw_path = target_dir / f"{stem}.html"

    # Never overwrite existing raw files.
    if not raw_path.exists():
        raw_path.write_bytes(raw_html)
    if not obs_path.exists():
        obs_path.write_text(
            json.dumps(obs.to_dict(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
    return obs_path, raw_path, False


def _stable_id(key: str) -> str:
    return f"mettur_res_{hashlib.sha256(key.encode('utf-8')).hexdigest()[:12]}"


class MetturReservoirObservationsConnector:
    """Dedicated connector for official Mettur (Stanley) Reservoir daily snapshots.

    Queries the primary Tamil Nadu Agriculture portal first and falls back to
    the alternative TN Agrisnet URL.  Saves immutable raw snapshots and
    normalized JSON records under ``data/raw/hydrology/mettur_reservoir/``.
    """

    def __init__(
        self,
        source: SourceDefinition,
        http_client: SafeHTTPClient,
        *,
        candidate_urls: tuple[str, ...] = DEFAULT_CANDIDATE_URLS,
        output_dir: Path | None = None,
        persist_raw: bool = True,
    ) -> None:
        self.source = source
        self.http_client = http_client
        self.candidate_urls = candidate_urls
        self.output_dir = output_dir
        self.persist_raw = persist_raw

    def discover(self, config: ResearchConfig) -> list[DiscoveredRecord]:
        """Fetch, parse, verify, and catalogue Mettur reservoir observation.

        Prefers a full ARS table record (containing storage and full capacity)
        over the alternate reduced ``people_app`` status layout.
        """
        failure_reasons: list[str] = []
        detected_hints: list[str] = []
        last_status = ACCESS_UNREACHABLE
        last_url = self.candidate_urls[0] if self.candidate_urls else self.source.portal_url
        best_reduced: tuple[MetturReservoirObservation, bytes, str] | None = None

        for url in self.candidate_urls:
            last_url = url
            resp = self.http_client.request(url, method="GET")
            if resp.blocked:
                last_status = ACCESS_AUTH_REQUIRED
                failure_reasons.append(f"{url}: {resp.blocker_reason}")
                continue
            if not (200 <= resp.status < 300):
                last_status = ACCESS_UNREACHABLE
                failure_reasons.append(
                    f"{url}: {resp.blocker_reason or f'HTTP {resp.status}'}"
                )
                continue

            raw_bytes = resp.body
            raw_sha = hashlib.sha256(raw_bytes).hexdigest()
            text = resp.text("utf-8")
            content_type = resp.headers.get("content-type", "").lower()

            if "application/json" in content_type or text.lstrip().startswith(("{", "[")):
                try:
                    obs, reason = parse_mettur_reservoir_json(
                        json.loads(text),
                        source_url=url,
                        source_id=self.source.source_id,
                        publisher=self.source.publisher,
                        licence=self.source.licence,
                        raw_sha256=raw_sha,
                    )
                except json.JSONDecodeError as exc:
                    obs, reason = None, f"Invalid JSON response: {exc}"
            else:
                obs, reason = parse_mettur_reservoir_html(
                    text,
                    source_url=url,
                    source_id=self.source.source_id,
                    publisher=self.source.publisher,
                    licence=self.source.licence,
                    raw_sha256=raw_sha,
                )
                if obs is None:
                    for h in detect_api_hints(text):
                        if h not in detected_hints:
                            detected_hints.append(h)

            if obs is None:
                last_status = ACCESS_PUBLIC_OPEN
                failure_reasons.append(f"{url}: {reason}")
                continue

            if obs.is_full_ars_record():
                return [self._build_record(obs, raw_bytes, url, config)]
            if best_reduced is None:
                best_reduced = (obs, raw_bytes, url)

        if best_reduced is not None:
            obs, raw_bytes, url = best_reduced
            return [self._build_record(obs, raw_bytes, url, config)]

        return [
            DiscoveredRecord(
                record_id=_stable_id(f"unavailable:{last_url}"),
                source_id=self.source.source_id,
                title="Tamil Nadu Mettur Reservoir Status (Not Parsed / Unavailable)",
                data_category="historical_reservoir_levels",
                provenance_class=PROVENANCE_ESTIMATED,
                publisher=self.source.publisher,
                source_url=last_url,
                licence=self.source.licence,
                usage_restrictions=self.source.usage_restrictions,
                access_status=last_status,
                blocker_reason="; ".join(failure_reasons) or "Portal unavailable.",
                record_kind=RECORD_KIND_PORTAL_REFERENCE,
                source_supports_category=True,
                contains_actual_measurements=False,
                is_downloaded=False,
                is_locally_available=False,
                measurement_validation_status="unverified_portal_only",
                raw_metadata={
                    "candidate_urls": list(self.candidate_urls),
                    "detected_api_hints": detected_hints,
                },
            )
        ]

    def _build_record(
        self,
        obs: MetturReservoirObservation,
        raw_bytes: bytes,
        url: str,
        config: ResearchConfig,
    ) -> DiscoveredRecord:
        local_json: str | None = None
        local_html: str | None = None
        is_dup = False
        if self.persist_raw:
            target_dir = (
                self.output_dir
                if self.output_dir is not None
                else config.raw_base_dir / "hydrology" / "mettur_reservoir"
            )
            obs_path, raw_path, is_dup = save_mettur_observation(
                obs, raw_html=raw_bytes, output_dir=target_dir
            )
            local_json = str(obs_path)
            local_html = str(raw_path)

        title = (
            f"Mettur Reservoir Daily Observation ({obs.observation_date})"
            if obs.observation_date is not None
            else "Mettur Reservoir Undated Snapshot (no published observation date)"
        )
        temporal = (
            {"start": obs.observation_date, "end": obs.observation_date}
            if obs.observation_date is not None
            else None
        )
        return DiscoveredRecord(
            record_id=_stable_id(obs.dedup_key),
            source_id=self.source.source_id,
            title=title,
            data_category="historical_reservoir_levels",
            provenance_class=PROVENANCE_DIRECTLY_OBSERVED,
            publisher=self.source.publisher,
            source_url=url,
            publication_date=obs.observation_date,
            licence=self.source.licence,
            usage_restrictions=self.source.usage_restrictions,
            access_status=ACCESS_PUBLIC_OPEN,
            file_format=".json",
            spatial_coverage={
                "location": "Mettur Dam / Stanley Reservoir",
                "river": "Cauvery",
                "state": "Tamil Nadu",
            },
            temporal_coverage=temporal,
            units="feet, MCft, cusecs (normalized to m, MCM, m3/s)",
            horizontal_crs=None,
            vertical_datum=None,
            record_kind=RECORD_KIND_MEASUREMENT_RECORD,
            source_supports_category=True,
            contains_actual_measurements=True,
            is_downloaded=local_json is not None,
            is_locally_available=local_json is not None,
            measurement_validation_status=(
                "verified_empirical"
                if obs.observation_date is not None
                else "parsed_undated_snapshot"
            ),
            raw_metadata={
                "observation": obs.to_dict(),
                "mettur_rows": [obs.to_dict()],
                "layout_type": obs.layout_type,
                "date_status": (
                    "published"
                    if obs.observation_date is not None
                    else "retrieval_date_only"
                ),
                "retrieved_at": obs.retrieved_at,
                "raw_sha256": obs.raw_sha256,
                "parsing_status": obs.parsing_status,
                "dedup_key": obs.dedup_key,
                "is_duplicate": is_dup,
                "local_json_path": local_json,
                "local_html_path": local_html,
                "limitation_note": obs.notes,
            },
        )
