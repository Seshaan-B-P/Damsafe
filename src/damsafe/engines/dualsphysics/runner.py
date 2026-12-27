"""DualSPHysics simulation runner stub.

This module defines the interface for executing DualSPHysics simulations.
No simulation is executed here — the runner validates inputs and records
intent.  Actual execution requires a verified DualSPHysics installation
and is deferred until after hardware benchmarking (AGENTS.md §4, §9).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from damsafe.core.constants import MAX_PARTICLE_COUNT_NOT_SET


@dataclass(frozen=True)
class SPHSimulationRequest:
    """A request to run a DualSPHysics SPH simulation.

    Attributes:
        case_file: Path to the DualSPHysics case definition file.
        output_dir: Directory for simulation output.
        particle_spacing: Particle spacing in metres (must be justified;
            no predefined limit — established via benchmarking).
        smoothing_length: Smoothing length in metres.
        max_particles: Maximum particle count (``-1`` means not set;
            must be established via benchmarking).
        cpu_only: Whether to force CPU-only execution.
    """

    case_file: Path
    output_dir: Path
    particle_spacing: float
    smoothing_length: float
    max_particles: int = MAX_PARTICLE_COUNT_NOT_SET
    cpu_only: bool = True


@dataclass(frozen=True)
class SPHSimulationResult:
    """The result of a (planned) SPH simulation.

    Attributes:
        request: The original request.
        executed: Whether the simulation was executed (always ``False``
            in this foundation release — no simulations are run yet).
        output_files: Paths to generated output files (empty until
            executed).
        notes: Human-readable notes.
    """

    request: SPHSimulationRequest
    executed: bool
    output_files: tuple[Path, ...]
    notes: str


def run_sph_simulation(request: SPHSimulationRequest) -> SPHSimulationResult:
    """Validate and record an SPH simulation request without executing.

    DualSPHysics is a genuine hydrodynamic solver; results must never be
    smoothed, faked, or replaced by ML predictions (AGENTS.md §1, §4).
    No simulation is executed in this release.

    Args:
        request: The simulation request to validate.

    Returns:
        An :class:`SPHSimulationResult` with ``executed=False``.
    """
    if not request.case_file.exists():
        raise FileNotFoundError(f"SPH case file not found: {request.case_file}")

    if request.particle_spacing <= 0:
        raise ValueError("particle_spacing must be positive")

    if request.smoothing_length <= 0:
        raise ValueError("smoothing_length must be positive")

    if request.max_particles != MAX_PARTICLE_COUNT_NOT_SET and request.max_particles <= 0:
        raise ValueError("max_particles must be positive or -1 (not set)")

    return SPHSimulationResult(
        request=request,
        executed=False,
        output_files=(),
        notes=(
            "SPH simulation not executed.  DualSPHysics execution requires a "
            "verified Windows CPU installation and target-hardware benchmarking "
            "to establish maximum feasible particle count (AGENTS.md §4, §9)."
        ),
    )
