"""ESRI Shapefile export stub.

Defines the interface for exporting inundation results to ESRI
Shapefiles (.shp).  Actual export requires optional GIS dependencies
(GDAL, GeoPandas, Shapely) when available.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class SHPExportResult:
    """Result of a planned SHP export.

    Attributes:
        output_path: Intended output path for the Shapefile.
        exported: Whether the export was performed (always ``False``
            in this foundation release — export requires GIS dependencies).
        notes: Human-readable notes.
    """

    output_path: Path
    exported: bool
    notes: str


def export_to_shp(source_path: Path, output_path: Path) -> SHPExportResult:
    """Plan an export to ESRI Shapefile without performing it.

    SHP/KML export functionality is planned but not yet implemented
    (Phase 3, AGENTS.md §1).

    Args:
        source_path: Path to the source inundation product.
        output_path: Intended output path for the Shapefile.

    Returns:
        An :class:`SHPExportResult` with ``exported=False``.
    """
    if not source_path.exists():
        raise FileNotFoundError(f"Source file not found: {source_path}")

    return SHPExportResult(
        output_path=output_path,
        exported=False,
        notes=(
            "SHP export not implemented yet.  Export to ESRI Shapefile "
            "requires optional GIS dependencies (GDAL, GeoPandas, Shapely) "
            "and is scheduled for Phase 3 (docs/04-data-management/README.md §8)."
        ),
    )
