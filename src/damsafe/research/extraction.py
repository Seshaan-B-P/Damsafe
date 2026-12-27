"""Structured scientific extraction from peer-reviewed publication records.

Extracts study location, river-basin locality (explicitly flagging non-local
basins), methodology indicators, quantitative measurements with units,
uncertainty statements, and HTML/Markdown tables where technically possible.
Never invents missing values or uncertainties.
"""

from __future__ import annotations

import re
from html.parser import HTMLParser
from typing import Any

from damsafe.research.models import (
    RELEVANCE_CATCHMENT_LANDCOVER,
    RELEVANCE_DIRECT_HYDRAULIC,
    RELEVANCE_ECOLOGICAL_CONTEXT,
    RELEVANCE_FLOOD_HISTORY,
    RELEVANCE_HYDROLOGICAL_OBS,
    RELEVANCE_RESERVOIR_ENGINEERING,
    RELEVANCE_RIVER_MORPHOLOGY,
    RELEVANCE_UNRELATED_NONLOCAL,
    PublicationExtraction,
)

#: Ecological/biodiversity terms that must NOT be misclassified as hydraulic inputs.
_ECOLOGICAL_TERMS: tuple[str, ...] = (
    "biodiversity",
    "endemic",
    "fish",
    "fisheries",
    "ichthyofauna",
    "entomolog",
    "entomon",
    "insect",
    "butterfly",
    "bird",
    "avian",
    "plankton",
    "phytoplankton",
    "zooplankton",
    "algae",
    "botany",
    "flora",
    "fauna",
    "wildlife",
    "species diversity",
    "macroinvertebrate",
    "ecological niche",
    "aquatic biodiversity",
    "conservation genetics",
)

#: Data availability statement pattern.
_DATA_AVAIL_RE = re.compile(
    r"([^.!?]*\b(?:data availability|available upon request|zenodo|dryad|figshare|"
    r"supplementary data|open[- ]access dataset|github\.com)\b[^.!?]*[.!?]?)",
    re.IGNORECASE,
)

#: Terms identifying the local Mettur Dam / Cauvery River basin.
LOCAL_BASIN_TERMS: tuple[str, ...] = (
    "cauvery",
    "kaveri",
    "mettur",
    "stanley reservoir",
    "tamil nadu",
)

#: Known non-local river basins to flag explicitly when found.
KNOWN_OTHER_BASINS: tuple[str, ...] = (
    "ganga",
    "ganges",
    "brahmaputra",
    "yamuna",
    "godavari",
    "krishna",
    "narmada",
    "mahanadi",
    "tapi",
    "indus",
    "periyar",
    "vaigai",
    "mississippi",
    "yangtze",
    "nile",
    "danube",
    "rhine",
    "colorado",
    "columbia",
    "teton",
    "banqiao",
    "malpasset",
    "vajont",
)

#: Hydrodynamic / hydrological modelling methodology terms.
METHODOLOGY_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\bdualsphysics\b", "DualSPHysics"),
    (r"\bsph\b|smoothed particle hydrodynamics", "SPH"),
    (r"\bdelft3d(?:\s*fm)?\b", "Delft3D FM"),
    (r"\bhec[- ]?ras\b", "HEC-RAS"),
    (r"\bhec[- ]?hms\b", "HEC-HMS"),
    (r"\bmike\s*(?:11|21|flood)?\b", "MIKE"),
    (r"\blisflood\b", "LISFLOOD"),
    (r"\bshallow water equations?\b", "Shallow Water Equations"),
    (r"\bsaint[- ]?venant\b", "Saint-Venant Equations"),
    (r"\bdam[- ]?break\b", "Dam-Break Modelling"),
    (r"\bbathymetr(?:y|ic)\b", "Bathymetric Survey/Analysis"),
    (r"\bmanning(?:'s)?\s*n\b", "Manning Roughness Calibration"),
    (r"\bremote sensing\b|\bsentinel[- ]?[12]\b|\blandsat\b", "Remote Sensing"),
    (r"\bgis\b|\barcgis\b|\bqgis\b", "GIS Analysis"),
    (r"\bfroehlich\b", "Froehlich Breach Equation"),
    (r"\bvon thun\b", "Von Thun & Gillette Breach Equation"),
)

#: Quantitative measurement + unit pattern (conservative, factual extraction only).
_MEASUREMENT_RE = re.compile(
    r"(?P<value>\d+(?:,\d{3})*(?:\.\d+)?)\s*"
    r"(?P<unit>m\^?3/s|m³/s|cumecs?|cusecs?|tmc|bcm|mm/h|mm/day|mm|km\^?2|km²|ha|"
    r"m/s|ft/s|metres?|meters?|feet|ft|km|hours?|hrs?|minutes?|min)\b",
    re.IGNORECASE,
)

#: Sentences mentioning uncertainty, error metrics, or calibration bounds.
_UNCERTAINTY_RE = re.compile(
    r"([^.!?]*\b(?:uncertainty|rmse|nash[- ]?sutcliffe|nse|bias|calibration|"
    r"error\s+bar|confidence\s+interval|sensitivity|limitation|±|\+/-)\b[^.!?]*[.!?]?)",
    re.IGNORECASE,
)


def reconstruct_openalex_abstract(
    inverted_index: dict[str, list[int]] | None,
) -> str:
    """Reconstruct plain-text abstract from an OpenAlex inverted index."""
    if not inverted_index:
        return ""
    positioned: list[tuple[int, str]] = []
    for token, positions in inverted_index.items():
        if not isinstance(positions, list):
            continue
        for pos in positions:
            positioned.append((int(pos), str(token)))
    if not positioned:
        return ""
    positioned.sort(key=lambda item: item[0])
    return " ".join(token for _, token in positioned)


class _SimpleHTMLTableParser(HTMLParser):
    """Tolerant stdlib HTML table extractor.

    Properly flushes unclosed ``<td>``/``<th>`` cells, unclosed ``<tr>`` rows
    (e.g. malformed pages where ``<tr>`` appears where ``</tr>`` should be),
    and unclosed ``<table>`` blocks at EOF.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[list[list[str]]] = []
        self._in_table = False
        self._in_row = False
        self._in_cell = False
        self._current_table: list[list[str]] = []
        self._current_row: list[str] = []
        self._current_cell: list[str] = []

    def _flush_cell(self) -> None:
        if self._in_cell:
            self._in_cell = False
            text = " ".join("".join(self._current_cell).split())
            self._current_row.append(text)
            self._current_cell = []

    def _flush_row(self) -> None:
        self._flush_cell()
        if self._in_row:
            self._in_row = False
            if any(cell for cell in self._current_row):
                self._current_table.append(self._current_row)
            self._current_row = []

    def _flush_table(self) -> None:
        self._flush_row()
        if self._in_table:
            self._in_table = False
            if self._current_table:
                self.tables.append(self._current_table)
            self._current_table = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag_l = tag.lower()
        if tag_l == "table":
            self._flush_table()
            self._in_table = True
            self._current_table = []
        elif tag_l == "tr" and self._in_table:
            self._flush_row()
            self._in_row = True
            self._current_row = []
        elif tag_l in ("td", "th") and self._in_table:
            if not self._in_row:
                self._in_row = True
                self._current_row = []
            self._flush_cell()
            self._in_cell = True
            self._current_cell = []

    def handle_endtag(self, tag: str) -> None:
        tag_l = tag.lower()
        if tag_l in ("td", "th"):
            self._flush_cell()
        elif tag_l == "tr":
            self._flush_row()
        elif tag_l == "table":
            self._flush_table()

    def handle_data(self, data: str) -> None:
        if self._in_cell:
            self._current_cell.append(data)

    def close(self) -> None:
        super().close()
        self._flush_table()


def extract_html_tables(html_text: str) -> list[dict[str, Any]]:
    """Extract structured tables from HTML text using stdlib :mod:`html.parser`."""
    if not html_text or "<table" not in html_text.lower():
        return []
    parser = _SimpleHTMLTableParser()
    parser.feed(html_text)
    parser.close()
    extracted: list[dict[str, Any]] = []
    for idx, rows in enumerate(parser.tables, start=1):
        if len(rows) < 2:
            continue
        headers = rows[0]
        data_rows = rows[1:]
        extracted.append(
            {
                "table_index": idx,
                "headers": headers,
                "row_count": len(data_rows),
                "rows": data_rows,
            }
        )
    return extracted


def extract_markdown_tables(text: str) -> list[dict[str, Any]]:
    """Extract pipe-delimited Markdown tables from plain text."""
    lines = text.splitlines()
    tables: list[dict[str, Any]] = []
    i = 0
    while i < len(lines) - 1:
        if "|" in lines[i] and re.match(r"^\s*\|?[\s:|-]+\|[\s:|-]+\|?\s*$", lines[i + 1]):
            headers = [c.strip() for c in lines[i].strip().strip("|").split("|")]
            rows: list[list[str]] = []
            j = i + 2
            while j < len(lines) and "|" in lines[j] and lines[j].strip():
                row = [c.strip() for c in lines[j].strip().strip("|").split("|")]
                rows.append(row)
                j += 1
            if rows:
                tables.append(
                    {
                        "table_index": len(tables) + 1,
                        "headers": headers,
                        "row_count": len(rows),
                        "rows": rows,
                    }
                )
            i = j
            continue
        i += 1
    return tables


def classify_basin_locality(
    text: str,
    target_basin: str = "Cauvery",
) -> tuple[str | None, str | None, bool, str]:
    """Identify study location/basin and flag non-local river basins.

    Returns:
        Tuple of ``(study_location, river_basin, is_local_basin, basin_flag)``.
    """
    lowered = text.lower()
    target_l = target_basin.lower()

    has_target = target_l in lowered or any(term in lowered for term in LOCAL_BASIN_TERMS)
    other_found = [b for b in KNOWN_OTHER_BASINS if b in lowered and b != target_l]

    if has_target:
        location = "Mettur Dam / Cauvery River" if "mettur" in lowered else "Cauvery Basin"
        return location, target_basin, True, "local_basin"
    if other_found:
        other_name = other_found[0].title()
        return other_name, other_name, False, "non_local_basin_reference_only"
    return None, None, False, "unverified_basin"


def extract_measurements(text: str, max_items: int = 25) -> list[dict[str, Any]]:
    """Extract numeric measurement values with explicit units from text."""
    results: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for match in _MEASUREMENT_RE.finditer(text):
        raw_val = match.group("value")
        unit = match.group("unit")
        key = (raw_val, unit.lower())
        if key in seen:
            continue
        seen.add(key)
        start = max(0, match.start() - 40)
        end = min(len(text), match.end() + 40)
        context = " ".join(text[start:end].split())
        results.append(
            {
                "value": float(raw_val.replace(",", "")),
                "raw_value": raw_val,
                "unit": unit,
                "context": context,
            }
        )
        if len(results) >= max_items:
            break
    return results


def extract_uncertainty_mentions(text: str, max_items: int = 10) -> list[str]:
    """Extract sentences mentioning uncertainty, error metrics, or limitations."""
    mentions: list[str] = []
    for match in _UNCERTAINTY_RE.finditer(text):
        sentence = " ".join(match.group(1).split())
        if len(sentence) >= 12 and sentence not in mentions:
            mentions.append(sentence)
        if len(mentions) >= max_items:
            break
    return mentions


def extract_methodologies(text: str) -> list[str]:
    """Identify modelling/analysis methodologies referenced in text."""
    methods: list[str] = []
    for pattern, label in METHODOLOGY_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE) and label not in methods:
            methods.append(label)
    return methods


def extract_data_availability(text: str) -> str | None:
    """Extract a concise data-availability note if mentioned in text."""
    match = _DATA_AVAIL_RE.search(text)
    if not match:
        return None
    return " ".join(match.group(1).split())


def classify_publication_relevance(
    *,
    title: str,
    abstract: str = "",
    venue: str | None = None,
    is_local_basin: bool = False,
    methodology: list[str] | None = None,
) -> tuple[str, float, str]:
    """Classify a publication into the 8-class hydraulic relevance taxonomy.

    Returns:
        Tuple of ``(relevance_category, hydraulic_relevance_score, recommended_usage)``.
    """
    text = f"{title} {abstract} {venue or ''}".lower()
    methods = methodology or []

    has_hydraulic = any(
        k in text
        for k in (
            "dam-break",
            "dam break",
            "inundation",
            "hydrodynamic",
            "flood routing",
            "dualsphysics",
            "delft3d",
            "hec-ras",
            "saint-venant",
            "shallow water",
            "breach",
            "flood wave",
        )
    ) or any(
        m in methods
        for m in ("DualSPHysics", "SPH", "Delft3D FM", "HEC-RAS", "Dam-Break Modelling")
    )

    has_ecology = any(term in text for term in _ECOLOGICAL_TERMS)
    has_bathymetry = any(
        k in text
        for k in (
            "bathymetr",
            "cross-section",
            "cross section",
            "riverbed",
            "bed elevation",
            "channel geometry",
            "sedimentation",
            "morphology",
            "thalweg",
        )
    )
    has_flood_history = any(
        k in text
        for k in (
            "flood extent",
            "high-water mark",
            "high water mark",
            "historical flood",
            "flood mapping",
            "flood hazard",
            "submergence",
            "inundation map",
        )
    )
    has_reservoir_eng = any(
        k in text
        for k in (
            "reservoir",
            "spillway",
            "elevation-storage",
            "stage-storage",
            "capacity curve",
            "dam safety",
            "structural",
            "seepage",
            "overtopping",
            "piping",
        )
    )
    has_hydrology_obs = any(
        k in text
        for k in (
            "discharge",
            "inflow",
            "outflow",
            "streamflow",
            "gauge",
            "hydrograph",
            "water level",
            "runoff",
        )
    )
    has_catchment = any(
        k in text
        for k in (
            "rainfall",
            "precipitation",
            "monsoon",
            "catchment",
            "watershed",
            "land cover",
            "land use",
            "lulc",
            "manning",
            "roughness",
        )
    )

    # Ecological/biodiversity papers must NOT be treated as hydraulic inputs
    # even when they mention Mettur or Cauvery.
    if has_ecology and not has_hydraulic and not has_bathymetry:
        return (
            RELEVANCE_ECOLOGICAL_CONTEXT,
            0.05,
            "Ecological/environmental context only; do NOT use as hydraulic modelling or validation input.",
        )

    locality_bonus = 0.25 if is_local_basin else 0.0

    if not is_local_basin and not (has_hydraulic or has_bathymetry):
        return (
            RELEVANCE_UNRELATED_NONLOCAL,
            0.10,
            "Non-local or unrelated study; exclude from Mettur-specific evidence.",
        )

    if has_hydraulic:
        score = round(min(1.0, 0.70 + locality_bonus), 2)
        usage = (
            "Primary methodological/hydraulic reference for Mettur Dam–Cauvery modelling."
            if is_local_basin
            else "Non-local hydraulic methodology reference only; never substitute site data."
        )
        return RELEVANCE_DIRECT_HYDRAULIC, score, usage

    if has_bathymetry:
        score = round(min(0.95, 0.65 + locality_bonus), 2)
        usage = (
            "Review for surveyed/published riverbed morphology and cross-section references."
            if is_local_basin
            else "Non-local river morphology reference only."
        )
        return RELEVANCE_RIVER_MORPHOLOGY, score, usage

    if has_flood_history:
        score = round(min(0.90, 0.60 + locality_bonus), 2)
        usage = (
            "Review for historical flood extent observations; verify provenance before validation use."
            if is_local_basin
            else "Non-local flood history reference only."
        )
        return RELEVANCE_FLOOD_HISTORY, score, usage

    if has_reservoir_eng:
        score = round(min(0.85, 0.55 + locality_bonus), 2)
        usage = (
            "Review for Mettur/Stanley Reservoir engineering, storage, and spillway context."
            if is_local_basin
            else "General reservoir engineering reference only."
        )
        return RELEVANCE_RESERVOIR_ENGINEERING, score, usage

    if has_hydrology_obs:
        score = round(min(0.80, 0.50 + locality_bonus), 2)
        usage = (
            "Review for inflow/outflow/gauge references; verify raw source before calibration use."
            if is_local_basin
            else "Non-local hydrology reference only."
        )
        return RELEVANCE_HYDROLOGICAL_OBS, score, usage

    if has_catchment:
        score = round(min(0.70, 0.40 + locality_bonus), 2)
        usage = (
            "Catchment rainfall/land-cover reference; verify resolution and datum before use."
            if is_local_basin
            else "Non-local catchment/roughness reference only."
        )
        return RELEVANCE_CATCHMENT_LANDCOVER, score, usage

    return (
        RELEVANCE_UNRELATED_NONLOCAL,
        0.10 if not is_local_basin else 0.15,
        "Low hydraulic relevance; exclude from modelling and validation counts.",
    )


def extract_publication_metadata(
    *,
    title: str,
    abstract: str = "",
    doi: str | None = None,
    authors: list[str] | None = None,
    publication_year: int | None = None,
    venue: str | None = None,
    original_url: str | None = None,
    raw_html_or_text: str | None = None,
    licence: str | None = None,
    target_basin: str = "Cauvery",
) -> PublicationExtraction:
    """Build a structured :class:`PublicationExtraction` from publication text."""
    combined = f"{title}\n{abstract}"
    if raw_html_or_text:
        combined = f"{combined}\n{raw_html_or_text}"

    author_list = list(authors) if authors else []
    location, river_basin, is_local, basin_flag = classify_basin_locality(
        combined, target_basin=target_basin
    )
    methods = extract_methodologies(combined)
    measurements = extract_measurements(f"{title}\n{abstract}")
    uncertainty = extract_uncertainty_mentions(f"{title}\n{abstract}")
    data_availability = extract_data_availability(f"{title}\n{abstract}")
    rel_cat, rel_score, rec_usage = classify_publication_relevance(
        title=title,
        abstract=abstract,
        venue=venue,
        is_local_basin=is_local,
        methodology=methods,
    )

    tables: list[dict[str, Any]] = []
    if raw_html_or_text:
        tables.extend(extract_html_tables(raw_html_or_text))
        tables.extend(extract_markdown_tables(raw_html_or_text))

    author_str = ", ".join(author_list[:3])
    if len(author_list) > 3:
        author_str += " et al."
    year_str = f" ({publication_year})" if publication_year else ""
    venue_str = f" {venue}." if venue else ""
    doi_str = f" DOI: {doi}" if doi else ""
    citation = f"{author_str}{year_str}. {title}.{venue_str}{doi_str}".strip()

    return PublicationExtraction(
        doi=doi,
        title=title,
        authors=author_list,
        publication_year=publication_year,
        venue=venue,
        citation=citation,
        study_location=location,
        river_basin=river_basin,
        is_local_basin=is_local,
        basin_flag=basin_flag,
        methodology=methods,
        measurements=measurements,
        uncertainty_mentions=uncertainty,
        extracted_tables=tables,
        original_url=original_url,
        data_availability=data_availability,
        licence=licence,
        relevance_category=rel_cat,
        hydraulic_relevance_score=rel_score,
        recommended_usage=rec_usage,
    )
