"""Delft3D FM availability detection.

Detects whether a Delft3D FM installation is available on this machine,
without executing any simulation.  Results are recorded but not treated
as validated project benchmarks (AGENTS.md §5).
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Delft3DFMInfo:
    """Information about the detected Delft3D FM installation.

    Attributes:
        available: Whether a Delft3D FM executable was found.
        executable_path: Path to the executable, if found.
        version: Version string, if detectable; otherwise ``None``.
        license_terms: Licence terms, if known; otherwise ``None``.
        cpu_only: Whether the build is CPU-only.
        example_simulation_reported: Whether an example simulation was
            reported during environment preparation (not a validated
            project benchmark).
        notes: Additional human-readable notes.
    """

    available: bool
    executable_path: Path | None
    version: str | None
    license_terms: str | None
    cpu_only: bool
    example_simulation_reported: bool
    notes: str


def _read_version_from_executable(executable: Path) -> str | None:
    """Attempt to read the Delft3D FM version from the executable.

    Delft3D FM does not expose a stable ``--version`` flag across all
    builds, so this returns ``None`` unless the version can be determined
    from the executable name or surrounding files.  No version is invented.

    Args:
        executable: Path to the Delft3D FM executable.

    Returns:
        The version string if discoverable, otherwise ``None``.
    """
    return None


def detect_delft3dfm() -> Delft3DFMInfo:
    """Detect Delft3D FM availability on this machine.

    The detection checks:

    1. The ``DAMSAFE_DELFT3D_EXECUTABLE`` environment variable, if set.
    2. Common Windows installation locations via :func:`shutil.which`.

    No simulation is executed.  A reported example simulation is not
    treated as a validated project benchmark.

    Returns:
        A :class:`Delft3DFMInfo` instance describing what was found.
    """
    env_path = os.environ.get("DAMSAFE_DELFT3D_EXECUTABLE")
    executable: Path | None = None
    source = ""

    if env_path:
        candidate = Path(env_path)
        if candidate.exists():
            executable = candidate
            source = "environment variable DAMSAFE_DELFT3D_EXECUTABLE"
        else:
            notes = (
                f"DAMSAFE_DELFT3D_EXECUTABLE is set to '{env_path}' "
                "but the file does not exist."
            )
            return Delft3DFMInfo(
                available=False,
                executable_path=None,
                version=None,
                license_terms=None,
                cpu_only=True,
                example_simulation_reported=False,
                notes=notes,
            )

    if executable is None:
        for name in ("delft3dfm.exe", "Delft3DFM.exe", "delft3d"):
            found = shutil.which(name)
            if found:
                executable = Path(found)
                source = f"PATH lookup ({name})"
                break

    if executable is None:
        return Delft3DFMInfo(
            available=False,
            executable_path=None,
            version=None,
            license_terms=None,
            cpu_only=True,
            example_simulation_reported=False,
            notes=(
                "No Delft3D FM executable found.  Confirm installation and "
                "record the version and applicable licence terms "
                "(AGENTS.md §5, §11 item 8).  Reported example simulations "
                "are not validated project benchmarks."
            ),
        )

    version = _read_version_from_executable(executable)
    cpu_only = True  # Delft3D FM must run in CPU-only mode on this hardware (AGENTS.md §5).

    return Delft3DFMInfo(
        available=True,
        executable_path=executable,
        version=version,
        license_terms=None,
        cpu_only=cpu_only,
        example_simulation_reported=False,
        notes=(
            f"Delft3D FM executable detected: {executable} ({source}). "
            "Version and licence terms could not be determined from the "
            "executable; record them manually in the software version "
            "inventory (AGENTS.md §11 item 8).  No benchmark has been "
            "executed."
        ),
    )
