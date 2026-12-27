"""Google Earth KML/KMZ export stub.

Defines the interface for exporting inundation results to KML/KMZ.
Actual export requires optional GIS dependencies when available.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class KMLExportResult:
    """Result of a planned KML export.

    Attributes:
        output_path: Intended output path for the KML/KMZ file.
        exported: Whether the export was performed (always ``False``
            in this foundation release).
        notes: Human-readable notes.
    """

    output_path: Path
    exported: bool
    notes: str


def export_to_kml(source_path: Path, output_path: Path) -> KMLExportResult:
    """Plan an export to Google Earth KML/KMZ without performing it.

    Args:
        source_path: Path to the source inundation product.
        output_path: Intended output path for the KML/KMZ file.

    Returns:
        A :class:`KMLExportResult` with ``exported=False``.
    """
    if not source_path.exists():
        raise FileNotFoundError(f"Source file not found: {source_path}")

    return KMLExportResult(
        output_path=output_path,
        exported=False,
        notes=(
            "KML/KMZ export not implemented yet.  Export requires optional "
            "GIS dependencies and is scheduled for Phase 3 "
            "(docs/04-data-management/README.md §8)."
        ),
    )
