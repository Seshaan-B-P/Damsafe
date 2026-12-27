"""Post-processing types and stubs.

Defines the data structures used when converting simulation outputs into
visualisation-ready products.  No raster or vector I/O is performed here
unless optional GIS dependencies are available.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class InundationProduct:
    """A single inundation mapping product.

    Attributes:
        kind: One of ``"flood_extent"``, ``"depth_raster"``,
            ``"velocity_vectors"``, ``"arrival_time_contours"``.
        path: Path to the generated product file.
        source_engine: One of ``"sph"`` or ``"delft3dfm"``.
        label: Human-readable label (always includes "simulated").
    """

    kind: str
    path: Path
    source_engine: str
    label: str

    def __post_init__(self) -> None:
        if not self.label.lower().endswith("simulated") and "simulated" not in self.label.lower():
            # Simulated outputs are never labelled as surveyed (AGENTS.md §1, §7).
            object.__setattr__(self, "label", f"{self.label} (simulated)")


@dataclass(frozen=True)
class PostProcessingResult:
    """The result of post-processing simulation outputs.

    Attributes:
        products: Generated inundation products.
        export_files: Paths to SHP/KML exports (empty until export runs).
        notes: Human-readable notes.
    """

    products: tuple[InundationProduct, ...]
    export_files: tuple[Path, ...]
    notes: str
