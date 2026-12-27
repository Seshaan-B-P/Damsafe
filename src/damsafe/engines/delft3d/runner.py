"""Delft3D FM simulation runner stub.

Defines the interface for executing Delft3D FM flexible mesh simulations.
No simulation is executed here — the runner validates inputs and records
intent.  Actual execution requires a verified Delft3D FM installation
and memory-benchmarking on 8 GB RAM (AGENTS.md §5, §9).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from damsafe.core.constants import MAX_MESH_RESOLUTION_NOT_SET


@dataclass(frozen=True)
class Delft3DFMRequest:
    """A request to run a Delft3D FM simulation.

    Attributes:
        mesh_file: Path to the flexible mesh file.
        bathymetry_file: Path to the bathymetry file (surveyed or
            interpolated, with provenance tag).
        output_dir: Directory for simulation output.
        mannings_n: Manning's n roughness value (must be sourced from
            literature or field data; AGENTS.md §5).
        max_cells: Maximum mesh cells (``-1`` means not set; must be
            established via benchmarking).
        cpu_only: Whether to force CPU-only execution.
    """

    mesh_file: Path
    bathymetry_file: Path
    output_dir: Path
    mannings_n: float
    max_cells: int = MAX_MESH_RESOLUTION_NOT_SET
    cpu_only: bool = True


@dataclass(frozen=True)
class Delft3DFMResult:
    """The result of a (planned) Delft3D FM simulation.

    Attributes:
        request: The original request.
        executed: Whether the simulation was executed (always ``False``
            in this foundation release — no simulations are run yet).
        output_files: Paths to generated output files (empty until
            executed).
        notes: Human-readable notes.
    """

    request: Delft3DFMRequest
    executed: bool
    output_files: tuple[Path, ...]
    notes: str


def run_delft3dfm(request: Delft3DFMRequest) -> Delft3DFMResult:
    """Validate and record a Delft3D FM simulation request without executing.

    Delft3D FM results are genuine hydrodynamic output, not ML predictions
    (AGENTS.md §1, §5).  No simulation is executed in this release.

    Args:
        request: The simulation request to validate.

    Returns:
        A :class:`Delft3DFMResult` with ``executed=False``.
    """
    if not request.mesh_file.exists():
        raise FileNotFoundError(f"Delft3D FM mesh file not found: {request.mesh_file}")

    if not request.bathymetry_file.exists():
        raise FileNotFoundError(f"Bathymetry file not found: {request.bathymetry_file}")

    if request.mannings_n <= 0:
        raise ValueError("mannings_n must be positive")

    if request.max_cells != MAX_MESH_RESOLUTION_NOT_SET and request.max_cells <= 0:
        raise ValueError("max_cells must be positive or -1 (not set)")

    return Delft3DFMResult(
        request=request,
        executed=False,
        output_files=(),
        notes=(
            "Delft3D FM simulation not executed.  Execution requires a "
            "verified installation, licence confirmation, and memory "
            "benchmarking on 8 GB RAM (AGENTS.md §5, §9)."
        ),
    )
