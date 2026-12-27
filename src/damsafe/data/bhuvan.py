"""NRSC Bhuvan CartoDEM acquisition, safe ingestion, and tracking workflow.

Uses ONLY the official NRSC Bhuvan data-download portal:
https://bhuvan-app3.nrsc.gov.in/data/download/

Governance and security rules:
- Never invents undocumented or private download API endpoints.
- Never collects, stores, or automates Bhuvan credentials.
- Never bypasses authentication, CAPTCHAs, access controls, or the NRSC
  limit of 10 CartoDEM downloads per day.
- Never modifies or overwrites original downloaded archives or raw rasters.
- Never assumes a horizontal CRS or vertical datum for imported DEMs.
"""

from __future__ import annotations

import datetime
import json
import math
import shutil
import stat
import webbrowser
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from damsafe.core.constants import PROVENANCE_ESTIMATED, is_valid_provenance
from damsafe.core.logging import get_logger
from damsafe.core.paths import DATA_METADATA_DIR, DATA_RAW_DIR
from damsafe.data.metadata import calculate_sha256
from damsafe.data.registry import DatasetRegistry
from damsafe.data.terrain_quality import (
    DEFAULT_BLOCK_SIZE,
    TerrainQualityReport,
    assess_terrain_dem,
)

logger = get_logger(__name__)

#: Official NRSC Bhuvan data download portal URL (authenticated interactive download).
BHUVAN_PORTAL_URL: str = "https://bhuvan-app3.nrsc.gov.in/data/download/"

#: Official Bhuvan dataset metadata constants.
BHUVAN_CATEGORY: str = "Project"
BHUVAN_PRODUCT: str = "CartoDEM Version-3 R1"
BHUVAN_RESOLUTION_ARCSEC: float = 1.0
BHUVAN_APPROX_RESOLUTION_M: float = 32.0
BHUVAN_DAILY_DOWNLOAD_LIMIT: int = 10
BHUVAN_AOI_CRS: str = "EPSG:4326"

#: Supported archive and raster extensions for incoming Bhuvan downloads.
SUPPORTED_ARCHIVE_EXTENSIONS: frozenset[str] = frozenset({".zip"})
SUPPORTED_RASTER_EXTENSIONS: frozenset[str] = frozenset(
    {".tif", ".tiff", ".img", ".asc", ".hgt"}
)

#: Safe extraction limits tuned for an 8 GB RAM Windows laptop.
MAX_UNCOMPRESSED_BYTES: int = 1024 * 1024 * 1024  # 1 GiB per archive
MAX_COMPRESSION_RATIO: float = 100.0
MAX_ARCHIVE_MEMBERS: int = 200

#: Default project directories for Bhuvan CartoDEM workflow.
DEFAULT_BHUVAN_RAW_DIR: Path = DATA_RAW_DIR / "dem" / "bhuvan"
DEFAULT_BHUVAN_INCOMING_DIR: Path = DEFAULT_BHUVAN_RAW_DIR / "incoming"
DEFAULT_BHUVAN_ARCHIVES_DIR: Path = DEFAULT_BHUVAN_RAW_DIR / "archives"
DEFAULT_BHUVAN_EXTRACTED_DIR: Path = DEFAULT_BHUVAN_RAW_DIR / "extracted"
DEFAULT_BHUVAN_METADATA_DIR: Path = DATA_METADATA_DIR / "bhuvan"

#: Standard filenames inside ``data/metadata/bhuvan/``.
AOI_MANIFEST_FILENAME: str = "aoi_manifest.json"
QUOTA_LEDGER_FILENAME: str = "download_quota.json"


def _now_iso() -> str:
    """Return current UTC timestamp in ISO 8601 format."""
    return datetime.datetime.now(datetime.UTC).isoformat()


def _today_iso() -> str:
    """Return current local date in ISO 8601 YYYY-MM-DD format."""
    return datetime.date.today().isoformat()


@dataclass(frozen=True)
class BoundingBox:
    """Geographic bounding box in EPSG:4326 degrees.

    Attributes:
        west: Minimum longitude (-180 to 180).
        south: Minimum latitude (-90 to 90).
        east: Maximum longitude (-180 to 180, > west).
        north: Maximum latitude (-90 to 90, > south).
    """

    west: float
    south: float
    east: float
    north: float

    def __post_init__(self) -> None:
        for name, val in (
            ("west", self.west),
            ("south", self.south),
            ("east", self.east),
            ("north", self.north),
        ):
            if not math.isfinite(val):
                raise ValueError(f"Bounding box '{name}' must be finite: got {val}")
        if not (-180.0 <= self.west <= 180.0 and -180.0 <= self.east <= 180.0):
            raise ValueError(
                f"Longitude bounds must be within [-180, 180]: "
                f"west={self.west}, east={self.east}"
            )
        if not (-90.0 <= self.south <= 90.0 and -90.0 <= self.north <= 90.0):
            raise ValueError(
                f"Latitude bounds must be within [-90, 90]: "
                f"south={self.south}, north={self.north}"
            )
        if self.west >= self.east:
            raise ValueError(
                f"west ({self.west}) must be strictly less than east ({self.east})"
            )
        if self.south >= self.north:
            raise ValueError(
                f"south ({self.south}) must be strictly less than north ({self.north})"
            )

    def to_dict(self) -> dict[str, float]:
        """Serialize bounding box to a JSON-compatible dict."""
        return {
            "west": self.west,
            "south": self.south,
            "east": self.east,
            "north": self.north,
        }


#: Initial exploratory AOI for Mettur Dam and downstream Cauvery River (EPSG:4326).
#: Explicitly NOT assumed to be the final hydraulic simulation domain.
INITIAL_METTUR_AOI: BoundingBox = BoundingBox(
    west=77.70,
    south=11.70,
    east=77.95,
    north=11.90,
)


@dataclass(frozen=True)
class AOIManifest:
    """Machine-readable AOI and tile-planning manifest for Bhuvan CartoDEM."""

    aoi_name: str
    crs: str
    bounds: dict[str, float]
    portal_url: str
    category: str
    product: str
    resolution_arcsec: float
    approx_resolution_m: float
    daily_download_limit: int
    selected_tiles: list[str] = field(default_factory=list)
    tile_metadata: dict[str, dict[str, Any]] = field(default_factory=dict)
    is_final_simulation_domain: bool = False
    created_timestamp: str = field(default_factory=_now_iso)
    notes: str = (
        "Initial exploratory AOI for Mettur Dam and downstream Cauvery River. "
        "Not assumed to be the final hydraulic simulation domain. "
        "Download tiles interactively via the official Bhuvan portal."
    )

    def to_dict(self) -> dict[str, Any]:
        """Serialize manifest to a JSON-compatible dict."""
        return asdict(self)

    def to_json(self, indent: int = 2) -> str:
        """Serialize manifest to a formatted JSON string."""
        return json.dumps(self.to_dict(), indent=indent)


def generate_aoi_manifest(
    bbox: BoundingBox | None = None,
    *,
    aoi_name: str = "mettur_cauvery_initial",
    selected_tiles: list[str] | None = None,
    tile_metadata: dict[str, dict[str, Any]] | None = None,
) -> AOIManifest:
    """Create a validated Bhuvan CartoDEM AOI manifest.

    Args:
        bbox: Geographic bounding box in EPSG:4326. Defaults to
            :data:`INITIAL_METTUR_AOI`.
        aoi_name: Descriptive identifier for this AOI.
        selected_tiles: Optional user-supplied Bhuvan tile identifiers.
        tile_metadata: Optional per-tile metadata supplied by the user.

    Returns:
        A validated :class:`AOIManifest`.
    """
    target_bbox = bbox if bbox is not None else INITIAL_METTUR_AOI
    tiles = list(selected_tiles) if selected_tiles else []
    tile_meta = dict(tile_metadata) if tile_metadata else {}
    return AOIManifest(
        aoi_name=aoi_name,
        crs=BHUVAN_AOI_CRS,
        bounds=target_bbox.to_dict(),
        portal_url=BHUVAN_PORTAL_URL,
        category=BHUVAN_CATEGORY,
        product=BHUVAN_PRODUCT,
        resolution_arcsec=BHUVAN_RESOLUTION_ARCSEC,
        approx_resolution_m=BHUVAN_APPROX_RESOLUTION_M,
        daily_download_limit=BHUVAN_DAILY_DOWNLOAD_LIMIT,
        selected_tiles=tiles,
        tile_metadata=tile_meta,
    )


def save_aoi_manifest(
    manifest: AOIManifest,
    output_path: Path | None = None,
) -> Path:
    """Write an :class:`AOIManifest` JSON file to disk."""
    target = (
        Path(output_path)
        if output_path is not None
        else DEFAULT_BHUVAN_METADATA_DIR / AOI_MANIFEST_FILENAME
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(manifest.to_json(indent=2), encoding="utf-8")
    logger.info("Saved Bhuvan AOI manifest: %s", target)
    return target


def open_bhuvan_portal() -> bool:
    """Open the official NRSC Bhuvan portal in the user's default browser.

    Does not collect credentials, bypass authentication, or interact with
    undocumented endpoints.

    Returns:
        ``True`` if the browser launch call succeeded, ``False`` otherwise.
    """
    return bool(webbrowser.open(BHUVAN_PORTAL_URL))


class DownloadQuotaTracker:
    """Tracks daily Bhuvan CartoDEM downloads against the 10/day NRSC limit."""

    def __init__(
        self,
        ledger_path: Path | None = None,
        daily_limit: int = BHUVAN_DAILY_DOWNLOAD_LIMIT,
    ) -> None:
        if daily_limit <= 0:
            raise ValueError(f"daily_limit must be positive: got {daily_limit}")
        self.ledger_path = (
            Path(ledger_path)
            if ledger_path is not None
            else DEFAULT_BHUVAN_METADATA_DIR / QUOTA_LEDGER_FILENAME
        )
        self.daily_limit = daily_limit
        self._data: dict[str, list[dict[str, str]]] = self._load()

    def _load(self) -> dict[str, list[dict[str, str]]]:
        if not self.ledger_path.exists():
            return {}
        try:
            loaded = json.loads(self.ledger_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Could not read quota ledger %s: %s", self.ledger_path, exc)
            return {}
        if isinstance(loaded, dict):
            return loaded
        return {}

    def _save(self) -> None:
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        self.ledger_path.write_text(json.dumps(self._data, indent=2), encoding="utf-8")

    def count_for_date(self, date_str: str | None = None) -> int:
        """Return number of recorded downloads for *date_str* (default today)."""
        day = date_str or _today_iso()
        return len(self._data.get(day, []))

    def remaining_for_date(self, date_str: str | None = None) -> int:
        """Return remaining allowed downloads for *date_str* (clamped at 0)."""
        return max(0, self.daily_limit - self.count_for_date(date_str))

    def record_download(
        self,
        filename: str,
        sha256_checksum: str,
        date_str: str | None = None,
    ) -> int:
        """Record a completed download for quota tracking (deduplicated by SHA-256)."""
        day = date_str or _today_iso()
        entries = self._data.setdefault(day, [])
        for entry in entries:
            if entry.get("sha256_checksum") == sha256_checksum:
                return len(entries)
        entries.append(
            {
                "filename": filename,
                "sha256_checksum": sha256_checksum,
                "recorded_at": _now_iso(),
            }
        )
        self._save()
        return len(entries)


def inspect_zip_safely(
    archive_path: Path,
    *,
    max_uncompressed_bytes: int = MAX_UNCOMPRESSED_BYTES,
    max_compression_ratio: float = MAX_COMPRESSION_RATIO,
    max_members: int = MAX_ARCHIVE_MEMBERS,
) -> list[zipfile.ZipInfo]:
    """Validate a ZIP archive for corruption, path traversal, symlinks, and bombs.

    Raises:
        FileNotFoundError: If *archive_path* does not exist.
        ValueError: If the archive is invalid, corrupt, or fails safety checks.
    """
    path = Path(archive_path)
    if not path.exists():
        raise FileNotFoundError(f"Archive not found: {path}")
    if not zipfile.is_zipfile(path):
        raise ValueError(f"Not a valid ZIP archive: {path.name}")

    compressed_size = max(1, path.stat().st_size)
    safe_members: list[zipfile.ZipInfo] = []
    total_uncompressed = 0

    try:
        with zipfile.ZipFile(path, "r") as zf:
            bad_member = zf.testzip()
            if bad_member is not None:
                raise ValueError(
                    f"Corrupted member '{bad_member}' in ZIP archive {path.name}"
                )
            infos = zf.infolist()
            if len(infos) > max_members:
                raise ValueError(
                    f"Archive {path.name} has too many entries "
                    f"({len(infos)} > {max_members})"
                )

            for info in infos:
                # Reject symlinks encoded in Unix external attributes.
                unix_mode = info.external_attr >> 16
                if stat.S_ISLNK(unix_mode):
                    raise ValueError(
                        f"Archive {path.name} contains disallowed symlink: {info.filename}"
                    )

                member_path = Path(info.filename)
                if member_path.is_absolute() or ".." in member_path.parts:
                    raise ValueError(
                        f"Archive {path.name} contains unsafe path: {info.filename}"
                    )
                if member_path.drive:
                    raise ValueError(
                        f"Archive {path.name} contains drive-qualified path: {info.filename}"
                    )

                total_uncompressed += max(0, info.file_size)
                if total_uncompressed > max_uncompressed_bytes:
                    raise ValueError(
                        f"Archive {path.name} exceeds uncompressed size limit "
                        f"({total_uncompressed} > {max_uncompressed_bytes} bytes)"
                    )
                safe_members.append(info)
    except zipfile.BadZipFile as exc:
        raise ValueError(f"Corrupted ZIP archive {path.name}: {exc}") from exc

    ratio = total_uncompressed / compressed_size
    if ratio > max_compression_ratio:
        raise ValueError(
            f"Archive {path.name} exceeds safe compression ratio "
            f"({ratio:.1f}x > {max_compression_ratio:.1f}x)"
        )

    return safe_members


def extract_zip_safely(archive_path: Path, destination_dir: Path) -> list[Path]:
    """Safely extract validated ZIP members into *destination_dir*.

    Never overwrites existing files.
    """
    members = inspect_zip_safely(archive_path)
    dest_root = destination_dir.resolve()
    dest_root.mkdir(parents=True, exist_ok=True)
    extracted: list[Path] = []

    with zipfile.ZipFile(archive_path, "r") as zf:
        for info in members:
            if info.is_dir():
                continue
            target = (dest_root / info.filename).resolve()
            if not target.is_relative_to(dest_root):
                raise ValueError(
                    f"Unsafe extraction path escaped destination: {info.filename}"
                )
            if target.exists():
                raise FileExistsError(
                    f"Refusing to overwrite existing extracted file: {target}"
                )
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)
            extracted.append(target)

    return extracted


def _copy_preserving_source(source: Path, dest_dir: Path) -> Path:
    """Copy *source* into *dest_dir* without overwriting existing files."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = dest_dir / source.name
    if target.exists():
        stem = source.stem
        suffix = source.suffix
        checksum_prefix = calculate_sha256(source)[:12]
        target = dest_dir / f"{stem}_{checksum_prefix}{suffix}"
    if target.exists():
        return target
    shutil.copy2(source, target)
    return target


@dataclass(frozen=True)
class BhuvanImportItem:
    """Outcome record for a single incoming Bhuvan file."""

    source_file: str
    status: str  # imported | duplicate | rejected
    sha256_checksum: str | None = None
    archived_path: str | None = None
    extracted_dems: list[str] = field(default_factory=list)
    registered_dataset_ids: list[str] = field(default_factory=list)
    assessment_reports: list[str] = field(default_factory=list)
    notes: str = ""


@dataclass(frozen=True)
class BhuvanImportSummary:
    """Summary of scanning and importing Bhuvan incoming downloads."""

    incoming_dir: str
    items: list[BhuvanImportItem]
    imported_count: int
    duplicate_count: int
    rejected_count: int
    quota_used_today: int
    quota_remaining_today: int


def import_bhuvan_incoming(
    *,
    incoming_dir: Path | None = None,
    archive_dir: Path | None = None,
    extract_dir: Path | None = None,
    metadata_dir: Path | None = None,
    registry: DatasetRegistry | None = None,
    provenance: str = PROVENANCE_ESTIMATED,
    download_date: str | None = None,
    run_assessment: bool = False,
) -> BhuvanImportSummary:
    """Scan ``incoming/`` and safely ingest official Bhuvan CartoDEM files.

    - Original incoming files are NEVER modified or deleted.
    - Archives are copied to *archive_dir* and extracted to *extract_dir*.
    - Duplicate files (matching SHA-256) are detected and skipped cleanly.
    - Valid GeoTIFF DEMs are registered in *registry* without inventing
      horizontal CRS or vertical datum.
    - Optionally runs :func:`assess_terrain_dem` and saves JSON reports
      under *metadata_dir*.
    """
    if not is_valid_provenance(provenance):
        raise ValueError(
            f"Invalid provenance '{provenance}'. "
            "Must be one of: surveyed, estimated, interpolated"
        )

    in_dir = Path(incoming_dir) if incoming_dir else DEFAULT_BHUVAN_INCOMING_DIR
    arc_dir = Path(archive_dir) if archive_dir else DEFAULT_BHUVAN_ARCHIVES_DIR
    ext_dir = Path(extract_dir) if extract_dir else DEFAULT_BHUVAN_EXTRACTED_DIR
    meta_dir = Path(metadata_dir) if metadata_dir else DEFAULT_BHUVAN_METADATA_DIR
    reg = registry if registry is not None else DatasetRegistry()
    quota = DownloadQuotaTracker(ledger_path=meta_dir / QUOTA_LEDGER_FILENAME)

    in_dir.mkdir(parents=True, exist_ok=True)
    items: list[BhuvanImportItem] = []

    candidates = sorted(p for p in in_dir.iterdir() if p.is_file())
    for src_path in candidates:
        suffix = src_path.suffix.lower()
        if (
            suffix not in SUPPORTED_ARCHIVE_EXTENSIONS
            and suffix not in SUPPORTED_RASTER_EXTENSIONS
        ):
            items.append(
                BhuvanImportItem(
                    source_file=str(src_path),
                    status="rejected",
                    notes=f"Unsupported file extension '{suffix}'.",
                )
            )
            continue

        checksum = calculate_sha256(src_path)

        # Duplicate check against already-registered checksum.
        existing = reg.find_by_checksum(checksum)
        if existing is not None:
            items.append(
                BhuvanImportItem(
                    source_file=str(src_path),
                    status="duplicate",
                    sha256_checksum=checksum,
                    registered_dataset_ids=[existing.dataset_id],
                    notes=f"Already registered as {existing.dataset_id}.",
                )
            )
            continue

        # Also check archive directory for exact checksum duplicate.
        archive_dup = False
        if arc_dir.exists():
            for existing_arc in arc_dir.iterdir():
                if existing_arc.is_file() and calculate_sha256(existing_arc) == checksum:
                    archive_dup = True
                    break
        if archive_dup:
            items.append(
                BhuvanImportItem(
                    source_file=str(src_path),
                    status="duplicate",
                    sha256_checksum=checksum,
                    notes="Archive with identical SHA-256 already preserved.",
                )
            )
            continue

        dem_files: list[Path] = []
        archived_path: Path | None = None

        if suffix in SUPPORTED_ARCHIVE_EXTENSIONS:
            try:
                inspect_zip_safely(src_path)
            except (FileNotFoundError, ValueError) as exc:
                items.append(
                    BhuvanImportItem(
                        source_file=str(src_path),
                        status="rejected",
                        sha256_checksum=checksum,
                        notes=str(exc),
                    )
                )
                continue

            archived_path = _copy_preserving_source(src_path, arc_dir)
            target_subdir = ext_dir / f"{src_path.stem}_{checksum[:12]}"
            try:
                extracted = extract_zip_safely(archived_path, target_subdir)
            except (ValueError, FileExistsError) as exc:
                items.append(
                    BhuvanImportItem(
                        source_file=str(src_path),
                        status="rejected",
                        sha256_checksum=checksum,
                        archived_path=str(archived_path),
                        notes=f"Extraction failed: {exc}",
                    )
                )
                continue

            dem_files = [
                p for p in extracted if p.suffix.lower() in SUPPORTED_RASTER_EXTENSIONS
            ]
            if not dem_files:
                items.append(
                    BhuvanImportItem(
                        source_file=str(src_path),
                        status="rejected",
                        sha256_checksum=checksum,
                        archived_path=str(archived_path),
                        notes="ZIP archive contains no supported DEM raster files.",
                    )
                )
                continue
        else:
            archived_path = _copy_preserving_source(src_path, arc_dir)
            dem_files = [archived_path]

        registered_ids: list[str] = []
        report_paths: list[str] = []
        valid_dem_paths: list[str] = []
        rejection_notes: list[str] = []

        for dem_path in dem_files:
            report: TerrainQualityReport = assess_terrain_dem(
                dem_path,
                provenance=provenance,
            )
            if not report.is_valid_geotiff:
                rejection_notes.append(
                    f"{dem_path.name}: {'; '.join(report.issues) or 'invalid raster'}"
                )
                continue

            valid_dem_paths.append(str(dem_path))
            meta = reg.register(
                file_path=dem_path,
                data_category="dem",
                provenance=provenance,
                dataset_name=f"Bhuvan CartoDEM - {dem_path.stem}",
                original_source=f"NRSC Bhuvan ({BHUVAN_CATEGORY} / {BHUVAN_PRODUCT})",
                source_url=BHUVAN_PORTAL_URL,
                acquisition_date=download_date or _today_iso(),
                horizontal_crs=report.crs,
                vertical_datum=None,  # Never assumed!
                spatial_resolution_m=(
                    BHUVAN_APPROX_RESOLUTION_M
                    if report.crs_is_geographic
                    else (
                        abs(report.pixel_resolution_x)
                        if report.pixel_resolution_x is not None
                        else None
                    )
                ),
                spatial_bounds=report.bounds,
                measurement_units=None,
                verification_status="unverified",
            )
            registered_ids.append(meta.dataset_id)

            if run_assessment:
                meta_dir.mkdir(parents=True, exist_ok=True)
                report_file = (
                    meta_dir / f"{dem_path.stem}_{report.sha256_checksum[:12]}_quality.json"
                )
                report_file.write_text(report.to_json(indent=2), encoding="utf-8")
                report_paths.append(str(report_file))

        if not valid_dem_paths:
            items.append(
                BhuvanImportItem(
                    source_file=str(src_path),
                    status="rejected",
                    sha256_checksum=checksum,
                    archived_path=str(archived_path) if archived_path else None,
                    notes="; ".join(rejection_notes) or "No valid DEM rasters found.",
                )
            )
            continue

        quota.record_download(
            filename=src_path.name,
            sha256_checksum=checksum,
            date_str=download_date or _today_iso(),
        )
        items.append(
            BhuvanImportItem(
                source_file=str(src_path),
                status="imported",
                sha256_checksum=checksum,
                archived_path=str(archived_path) if archived_path else None,
                extracted_dems=valid_dem_paths,
                registered_dataset_ids=registered_ids,
                assessment_reports=report_paths,
                notes="; ".join(rejection_notes) if rejection_notes else "Imported successfully.",
            )
        )

    day = download_date or _today_iso()
    return BhuvanImportSummary(
        incoming_dir=str(in_dir),
        items=items,
        imported_count=sum(1 for i in items if i.status == "imported"),
        duplicate_count=sum(1 for i in items if i.status == "duplicate"),
        rejected_count=sum(1 for i in items if i.status == "rejected"),
        quota_used_today=quota.count_for_date(day),
        quota_remaining_today=quota.remaining_for_date(day),
    )


def assess_imported_bhuvan_dems(
    *,
    extract_dir: Path | None = None,
    archive_dir: Path | None = None,
    report_dir: Path | None = None,
    provenance: str = PROVENANCE_ESTIMATED,
    vertical_datum: str | None = None,
    block_size: int = DEFAULT_BLOCK_SIZE,
) -> list[tuple[TerrainQualityReport, Path]]:
    """Run :func:`assess_terrain_dem` on imported Bhuvan DEM rasters."""
    ext_dir = Path(extract_dir) if extract_dir else DEFAULT_BHUVAN_EXTRACTED_DIR
    arc_dir = Path(archive_dir) if archive_dir else DEFAULT_BHUVAN_ARCHIVES_DIR
    rep_dir = Path(report_dir) if report_dir else DEFAULT_BHUVAN_METADATA_DIR
    rep_dir.mkdir(parents=True, exist_ok=True)

    dem_paths: list[Path] = []
    for base in (ext_dir, arc_dir):
        if base.exists():
            dem_paths.extend(
                sorted(
                    p
                    for p in base.rglob("*")
                    if p.is_file() and p.suffix.lower() in SUPPORTED_RASTER_EXTENSIONS
                )
            )

    results: list[tuple[TerrainQualityReport, Path]] = []
    seen_checksums: set[str] = set()
    for dem_path in dem_paths:
        checksum = calculate_sha256(dem_path)
        if checksum in seen_checksums:
            continue
        seen_checksums.add(checksum)

        report = assess_terrain_dem(
            dem_path,
            provenance=provenance,
            vertical_datum=vertical_datum,
            block_size=block_size,
        )
        out_path = rep_dir / f"{dem_path.stem}_{checksum[:12]}_quality.json"
        out_path.write_text(report.to_json(indent=2), encoding="utf-8")
        results.append((report, out_path))

    return results


def get_bhuvan_status(
    *,
    incoming_dir: Path | None = None,
    archive_dir: Path | None = None,
    extract_dir: Path | None = None,
    metadata_dir: Path | None = None,
) -> dict[str, Any]:
    """Return a status summary of the local Bhuvan CartoDEM workspace."""
    in_dir = Path(incoming_dir) if incoming_dir else DEFAULT_BHUVAN_INCOMING_DIR
    arc_dir = Path(archive_dir) if archive_dir else DEFAULT_BHUVAN_ARCHIVES_DIR
    ext_dir = Path(extract_dir) if extract_dir else DEFAULT_BHUVAN_EXTRACTED_DIR
    meta_dir = Path(metadata_dir) if metadata_dir else DEFAULT_BHUVAN_METADATA_DIR

    manifest_path = meta_dir / AOI_MANIFEST_FILENAME
    quota = DownloadQuotaTracker(ledger_path=meta_dir / QUOTA_LEDGER_FILENAME)
    today = _today_iso()

    incoming_files = sorted(p.name for p in in_dir.iterdir() if p.is_file()) if in_dir.exists() else []
    archive_files = sorted(p.name for p in arc_dir.iterdir() if p.is_file()) if arc_dir.exists() else []
    extracted_dems = (
        sorted(
            str(p.relative_to(ext_dir))
            for p in ext_dir.rglob("*")
            if p.is_file() and p.suffix.lower() in SUPPORTED_RASTER_EXTENSIONS
        )
        if ext_dir.exists()
        else []
    )
    reports = (
        sorted(p.name for p in meta_dir.glob("*_quality.json"))
        if meta_dir.exists()
        else []
    )

    return {
        "portal_url": BHUVAN_PORTAL_URL,
        "product": BHUVAN_PRODUCT,
        "category": BHUVAN_CATEGORY,
        "aoi_manifest_exists": manifest_path.exists(),
        "aoi_manifest_path": str(manifest_path),
        "daily_limit": BHUVAN_DAILY_DOWNLOAD_LIMIT,
        "quota_date": today,
        "quota_used_today": quota.count_for_date(today),
        "quota_remaining_today": quota.remaining_for_date(today),
        "incoming_dir": str(in_dir),
        "incoming_count": len(incoming_files),
        "incoming_files": incoming_files,
        "archive_count": len(archive_files),
        "extracted_dem_count": len(extracted_dems),
        "extracted_dems": extracted_dems,
        "quality_report_count": len(reports),
        "quality_reports": reports,
    }


__all__ = [
    "AOI_MANIFEST_FILENAME",
    "BHUVAN_AOI_CRS",
    "BHUVAN_APPROX_RESOLUTION_M",
    "BHUVAN_CATEGORY",
    "BHUVAN_DAILY_DOWNLOAD_LIMIT",
    "BHUVAN_PORTAL_URL",
    "BHUVAN_PRODUCT",
    "BHUVAN_RESOLUTION_ARCSEC",
    "DEFAULT_BHUVAN_ARCHIVES_DIR",
    "DEFAULT_BHUVAN_EXTRACTED_DIR",
    "DEFAULT_BHUVAN_INCOMING_DIR",
    "DEFAULT_BHUVAN_METADATA_DIR",
    "INITIAL_METTUR_AOI",
    "MAX_ARCHIVE_MEMBERS",
    "MAX_COMPRESSION_RATIO",
    "MAX_UNCOMPRESSED_BYTES",
    "QUOTA_LEDGER_FILENAME",
    "SUPPORTED_ARCHIVE_EXTENSIONS",
    "SUPPORTED_RASTER_EXTENSIONS",
    "AOIManifest",
    "BhuvanImportItem",
    "BhuvanImportSummary",
    "BoundingBox",
    "DownloadQuotaTracker",
    "assess_imported_bhuvan_dems",
    "extract_zip_safely",
    "generate_aoi_manifest",
    "get_bhuvan_status",
    "import_bhuvan_incoming",
    "inspect_zip_safely",
    "open_bhuvan_portal",
    "save_aoi_manifest",
]
