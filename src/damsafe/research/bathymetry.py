"""Downstream Cauvery River bathymetry discovery, parsing, validation, and storage.

Category: ``river_bathymetry`` (measured submerged riverbed elevations ONLY).

Scientific safeguards:
- CartoDEM / spaceborne land-surface DEMs are NOT submerged riverbed bathymetry.
- Water-surface elevations are NEVER treated as riverbed elevations.
- Missing survey dates, vertical datums, CRS, and uncertainties stay ``None``
  (never inferred from retrieval time or assumed).
- Portal references use ``provenance_class="unverified_reference"`` and never
  count as empirical measurements.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import math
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
    ACCESS_AUTH_REQUIRED,
    ACCESS_MANUAL_APPROVAL,
    ACCESS_RESTRICTED,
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

#: Dedicated immutable raw storage directory for downstream bathymetry surveys.
DEFAULT_BATHYMETRY_DIR: Path = DATA_RAW_DIR / "bathymetry"

#: Exploratory downstream Mettur–Cauvery study reach bounds (EPSG:4326).
METTUR_DOWNSTREAM_BOUNDS_4326: dict[str, float] = {
    "west": 77.65,
    "south": 11.40,
    "east": 78.10,
    "north": 11.95,
}

#: Authoritative agencies investigated for Cauvery downstream bathymetry.
OFFICIAL_BATHYMETRY_SOURCES: tuple[dict[str, str], ...] = (
    {
        "source_id": "tn_wrd",
        "name": "Tamil Nadu WRD — Cauvery River Bathymetric Surveys",
        "url": "https://www.wrd.tn.gov.in/",
        "publisher": "Water Resources Department, Government of Tamil Nadu",
        "access_status": ACCESS_RESTRICTED,
        "blocker_reason": (
            "No public machine-readable endpoint exposes surveyed submerged "
            "Cauvery riverbed bathymetry downstream of Mettur Dam."
        ),
    },
    {
        "source_id": "cwc",
        "name": "Central Water Commission — River Survey & Hydrographic Records",
        "url": "https://cwc.gov.in/",
        "publisher": "Central Water Commission, Ministry of Jal Shakti, India",
        "access_status": ACCESS_MANUAL_APPROVAL,
        "blocker_reason": (
            "Surveyed hydrographic bathymetry records require manual portal "
            "access or official agency request."
        ),
    },
    {
        "source_id": "india_wris",
        "name": "India-WRIS — River Geometry & Hydrological Repository",
        "url": "https://indiawris.gov.in/wris/",
        "publisher": "CWC & NRSC (ISRO)",
        "access_status": ACCESS_AUTH_REQUIRED,
        "blocker_reason": (
            "Bulk downloads are session/CAPTCHA-gated via WebGIS; automated "
            "bypass is prohibited."
        ),
    },
)


def _to_metres(val: float | None, unit: str) -> float | None:
    if val is None:
        return None
    u = unit.lower().strip()
    if u in ("m", "metre", "metres", "meter", "meters"):
        return round(val, 6)
    if u in ("ft", "foot", "feet"):
        return round(val * FEET_TO_METRES, 6)
    return None


def _transform_to_4326(x: float, y: float, crs: str | None) -> tuple[float, float] | None:
    """Transform *(x, y)* from *crs* to EPSG:4326 using ``pyproj`` when available."""
    if not crs:
        return None
    if "4326" in crs:
        return x, y
    try:
        from pyproj import Transformer

        transformer = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
        lon, lat = transformer.transform(x, y)
        if math.isfinite(lon) and math.isfinite(lat):
            return float(lon), float(lat)
    except Exception:
        return None
    return None


def _is_in_study_reach(x: float, y: float, crs: str | None) -> bool:
    """Check whether *(x, y)* falls within the Mettur downstream reach in EPSG:4326."""
    coords = _transform_to_4326(x, y, crs)
    if coords is None:
        return False
    lon, lat = coords
    b = METTUR_DOWNSTREAM_BOUNDS_4326
    return b["west"] <= lon <= b["east"] and b["south"] <= lat <= b["north"]


def _detect_unit_from_header(header: str) -> str:
    h = header.lower()
    if any(t in h for t in ("(ft)", "feet", "foot", " ft")):
        return "feet"
    if any(t in h for t in ("(m)", "metre", "meter", " m")):
        return "metres"
    return "unknown"


@dataclass(frozen=True)
class BathymetryPoint:
    """Single measured riverbed sounding point (bed kept distinct from water surface)."""

    x: float
    y: float
    bed_elevation_raw: str
    bed_elevation_value: float
    bed_elevation_unit: str
    bed_elevation_m: float | None
    water_surface_elevation_m: float | None = None
    depth_m: float | None = None
    survey_date: str | None = None
    survey_method: str | None = None
    uncertainty_m: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class BathymetryDataset:
    """Validated downstream Cauvery bathymetry survey dataset."""

    title: str
    points: tuple[BathymetryPoint, ...]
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
    has_submerged_bed_measurements: bool
    is_derived_from_dsm: bool
    is_spatially_relevant: bool
    retrieved_at: str
    raw_sha256: str
    dedup_key: str

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["points"] = [p.to_dict() for p in self.points]
        data["point_count"] = len(self.points)
        return data


def _validate_coords(x: float, y: float, crs: str | None) -> bool:
    if not (math.isfinite(x) and math.isfinite(y)):
        return False
    if crs and "4326" in crs:
        return -180.0 <= x <= 180.0 and -90.0 <= y <= 90.0
    return True


def _match_col(headers: list[str], *keywords: str, exclude: tuple[str, ...] = ()) -> int | None:
    lowers = [h.lower().strip() for h in headers]
    for kw in keywords:
        for idx, h in enumerate(lowers):
            if exclude and any(ex in h for ex in exclude):
                continue
            if kw in h:
                return idx
    return None


def parse_bathymetry_csv(
    csv_text: str,
    *,
    title: str,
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
    is_derived_from_dsm: bool = False,
    raw_sha256: str | None = None,
    retrieved_at: str | None = None,
) -> tuple[BathymetryDataset | None, str]:
    """Parse surveyed submerged riverbed bathymetry points from CSV."""
    if is_derived_from_dsm:
        return (
            None,
            "Rejected: submerged bathymetry must NOT be derived from a land-surface DEM/DSM.",
        )
    if not csv_text or not csv_text.strip():
        return None, "Empty bathymetry CSV payload."

    rows = [r for r in csv.reader(io.StringIO(csv_text)) if any(c.strip() for c in r)]
    if len(rows) < 2:
        return None, "Bathymetry CSV has fewer than 2 rows."

    headers = [h.strip() for h in rows[0]]
    idx_x = _match_col(headers, "lon", "longitude", "easting", "x")
    idx_y = _match_col(headers, "lat", "latitude", "northing", "y")
    idx_bed = _match_col(
        headers,
        "bed_elevation",
        "bed elevation",
        "riverbed",
        "bed_level",
        "thalweg",
        "sounding_elev",
        exclude=("water", "wse", "surface"),
    )
    idx_wse = _match_col(headers, "water_surface", "water surface", "wse")
    idx_depth = _match_col(headers, "depth")
    idx_date = _match_col(headers, "survey_date", "date")

    if idx_x is None or idx_y is None:
        return None, "Bathymetry CSV missing required X/Y or lon/lat coordinate columns."
    if idx_bed is None:
        return (
            None,
            "Bathymetry CSV missing explicit riverbed elevation column "
            "(water-surface elevations are NOT riverbed bathymetry).",
        )

    bed_unit = _detect_unit_from_header(headers[idx_bed])
    wse_unit = _detect_unit_from_header(headers[idx_wse]) if idx_wse is not None else "unknown"
    depth_unit = _detect_unit_from_header(headers[idx_depth]) if idx_depth is not None else "unknown"

    points: list[BathymetryPoint] = []
    seen_coords: set[tuple[float, float, str | None]] = set()
    for row in rows[1:]:
        if max(idx_x, idx_y, idx_bed) >= len(row):
            continue
        x_val = parse_numeric_value(row[idx_x])
        y_val = parse_numeric_value(row[idx_y])
        bed_raw = row[idx_bed].strip()
        bed_val = parse_numeric_value(bed_raw)
        if x_val is None or y_val is None or bed_val is None:
            continue
        if not _validate_coords(x_val, y_val, crs):
            continue

        row_date = (
            parse_observation_date(row[idx_date])
            if (idx_date is not None and idx_date < len(row))
            else parse_observation_date(survey_date)
        )
        dedup = (round(x_val, 7), round(y_val, 7), row_date)
        if dedup in seen_coords:
            continue
        seen_coords.add(dedup)

        wse_m = (
            _to_metres(parse_numeric_value(row[idx_wse]), wse_unit)
            if (idx_wse is not None and idx_wse < len(row))
            else None
        )
        depth_m = (
            _to_metres(parse_numeric_value(row[idx_depth]), depth_unit)
            if (idx_depth is not None and idx_depth < len(row))
            else None
        )
        points.append(
            BathymetryPoint(
                x=x_val,
                y=y_val,
                bed_elevation_raw=bed_raw,
                bed_elevation_value=bed_val,
                bed_elevation_unit=bed_unit,
                bed_elevation_m=_to_metres(bed_val, bed_unit),
                water_surface_elevation_m=wse_m,
                depth_m=depth_m,
                survey_date=row_date,
                survey_method=survey_method,
                uncertainty_m=uncertainty_m,
            )
        )

    if not points:
        return None, "No valid submerged riverbed bathymetry points parsed from CSV."

    sha = raw_sha256 or hashlib.sha256(csv_text.encode("utf-8", errors="replace")).hexdigest()
    spatial_ok = any(_is_in_study_reach(p.x, p.y, crs) for p in points)
    prov = (
        provenance_class
        if provenance_class in (PROVENANCE_SURVEYED, PROVENANCE_INTERPOLATED)
        else PROVENANCE_INTERPOLATED
    )
    ds = BathymetryDataset(
        title=title,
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
        has_submerged_bed_measurements=True,
        is_derived_from_dsm=False,
        is_spatially_relevant=spatial_ok,
        retrieved_at=retrieved_at or now_iso(),
        raw_sha256=sha,
        dedup_key=f"{source_id}:bathymetry:{sha[:12]}",
    )
    return ds, "parsed_bathymetry"


def parse_bathymetry_geojson(
    geojson_text: str,
    *,
    title: str,
    source_id: str,
    source_url: str,
    publisher: str,
    licence: str = "unverified",
    vertical_datum: str | None = None,
    survey_date: str | None = None,
    survey_method: str | None = None,
    raw_sha256: str | None = None,
    retrieved_at: str | None = None,
) -> tuple[BathymetryDataset | None, str]:
    """Parse submerged riverbed soundings from a GeoJSON FeatureCollection."""
    try:
        payload = json.loads(geojson_text)
    except json.JSONDecodeError as exc:
        return None, f"Invalid GeoJSON payload: {exc}"
    if not isinstance(payload, dict) or payload.get("type") != "FeatureCollection":
        return None, "GeoJSON must be a FeatureCollection."

    crs = "EPSG:4326"
    features = payload.get("features", [])
    points: list[BathymetryPoint] = []
    for feat in features:
        if not isinstance(feat, dict):
            continue
        geom = feat.get("geometry") or {}
        if geom.get("type") != "Point":
            continue
        coords = geom.get("coordinates") or []
        if len(coords) < 2:
            continue
        lon, lat = float(coords[0]), float(coords[1])
        if not _validate_coords(lon, lat, crs):
            continue
        props = feat.get("properties") or {}
        bed_raw = props.get("bed_elevation_m") or props.get("bed_elevation")
        if bed_raw is None:
            continue
        bed_val = parse_numeric_value(str(bed_raw))
        if bed_val is None:
            continue
        unit = str(props.get("unit") or "metres")
        points.append(
            BathymetryPoint(
                x=lon,
                y=lat,
                bed_elevation_raw=str(bed_raw),
                bed_elevation_value=bed_val,
                bed_elevation_unit=unit,
                bed_elevation_m=_to_metres(bed_val, unit),
                water_surface_elevation_m=parse_numeric_value(
                    str(props["water_surface_elevation_m"])
                )
                if props.get("water_surface_elevation_m") is not None
                else None,
                survey_date=parse_observation_date(str(props.get("survey_date") or survey_date or "")),
                survey_method=str(props.get("survey_method") or survey_method or "") or None,
                uncertainty_m=parse_numeric_value(str(props["uncertainty_m"]))
                if props.get("uncertainty_m") is not None
                else None,
            )
        )

    if not points:
        return None, "No valid submerged riverbed Point features found in GeoJSON."

    sha = raw_sha256 or hashlib.sha256(geojson_text.encode("utf-8", errors="replace")).hexdigest()
    spatial_ok = any(_is_in_study_reach(p.x, p.y, crs) for p in points)
    return (
        BathymetryDataset(
            title=title,
            points=tuple(points),
            crs=crs,
            vertical_datum=vertical_datum,
            source_id=source_id,
            source_url=source_url,
            publisher=publisher,
            licence=licence,
            publication_date=None,
            survey_date=parse_observation_date(survey_date) if survey_date else None,
            survey_method=survey_method,
            uncertainty_m=None,
            provenance_class=PROVENANCE_SURVEYED,
            has_submerged_bed_measurements=True,
            is_derived_from_dsm=False,
            is_spatially_relevant=spatial_ok,
            retrieved_at=retrieved_at or now_iso(),
            raw_sha256=sha,
            dedup_key=f"{source_id}:bathymetry:{sha[:12]}",
        ),
        "parsed_bathymetry_geojson",
    )


def save_bathymetry_dataset(
    dataset: BathymetryDataset,
    *,
    raw_bytes: bytes,
    raw_ext: str = ".csv",
    output_dir: Path | None = None,
) -> tuple[Path, Path, bool]:
    """Save immutable raw bathymetry file and normalized JSON without overwriting."""
    target_dir = output_dir if output_dir is not None else DEFAULT_BATHYMETRY_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    ext = raw_ext if raw_ext.startswith(".") else f".{raw_ext}"

    for existing_json in sorted(target_dir.glob("*.json")):
        try:
            payload = json.loads(existing_json.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if payload.get("raw_sha256") == dataset.raw_sha256 or (
            payload.get("dedup_key") == dataset.dedup_key
        ):
            return existing_json, existing_json.with_suffix(ext), True

    stem = f"cauvery_bathymetry_{dataset.raw_sha256[:8]}"
    json_path = target_dir / f"{stem}.json"
    raw_path = target_dir / f"{stem}{ext}"
    if not raw_path.exists():
        raw_path.write_bytes(raw_bytes)
    if not json_path.exists():
        json_path.write_text(json.dumps(dataset.to_dict(), indent=2), encoding="utf-8")
    return json_path, raw_path, False


def _stable_id(key: str) -> str:
    return f"bathy_{hashlib.sha256(key.encode('utf-8')).hexdigest()[:12]}"


class CauveryBathymetryConnector:
    """Investigates official agencies for downstream Cauvery bathymetry surveys."""

    def __init__(
        self,
        source: SourceDefinition,
        http_client: SafeHTTPClient,
        *,
        candidate_urls: tuple[str, ...] = tuple(s["url"] for s in OFFICIAL_BATHYMETRY_SOURCES),
    ) -> None:
        self.source = source
        self.http_client = http_client
        self.candidate_urls = candidate_urls

    def discover(self, config: ResearchConfig) -> list[DiscoveredRecord]:
        """Report honest portal blockers when no public bathymetry survey API exists."""
        reasons: list[str] = []
        for url in self.candidate_urls:
            resp = self.http_client.request(url, method="GET")
            if resp.blocked:
                reasons.append(f"{url}: {resp.blocker_reason}")
            elif not (200 <= resp.status < 300):
                reasons.append(f"{url}: {resp.blocker_reason or f'HTTP {resp.status}'}")
            else:
                reasons.append(f"{url}: no structured submerged bathymetry dataset exposed")

        return [
            DiscoveredRecord(
                record_id=_stable_id(f"unavailable:{self.source.source_id}"),
                source_id=self.source.source_id,
                title=f"{self.source.name} (No Public Bathymetry Survey Acquired)",
                data_category="river_bathymetry",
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
                    "has_submerged_bed_measurements": False,
                },
            )
        ]
