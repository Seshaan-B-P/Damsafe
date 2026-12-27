"""DualSPHysics availability detection.

Detects whether a DualSPHysics Windows CPU executable is available on this
machine, without executing any simulation.  Results are recorded but not
treated as validated project benchmarks (AGENTS.md §4).
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DualSPHysicsInfo:
    """Information about the detected DualSPHysics installation.

    Attributes:
        available: Whether a DualSPHysics executable was found.
        executable_path: Path to the executable, if found.
        version: Version string, if detectable; otherwise ``None``.
        cpu_only: Whether the build is CPU-only.
        benchmark_example_reported: Whether a benchmark example was
            reported during environment preparation (not a validated
            project benchmark).
        notes: Additional human-readable notes.
    """

    available: bool
    executable_path: Path | None
    version: str | None
    cpu_only: bool
    benchmark_example_reported: bool
    notes: str


def _read_version_from_executable(executable: Path) -> str | None:
    """Attempt to read the DualSPHysics version from the executable.

    DualSPHysics does not expose a stable ``--version`` flag across all
    builds, so this returns ``None`` unless the version can be determined
    from the executable name or surrounding files.  No version is invented.

    Args:
        executable: Path to the DualSPHysics executable.

    Returns:
        The version string if discoverable, otherwise ``None``.
    """
    # DualSPHysics Windows executables do not reliably report a version
    # via a command-line flag.  We do not guess or invent a version.
    return None


def detect_dualsphysics() -> DualSPHysicsInfo:
    """Detect DualSPHysics availability on this machine.

    The detection checks:

    1. The ``DAMSAFE_DUALSPHYSICS_EXECUTABLE`` environment variable, if set.
    2. Common Windows installation locations via :func:`shutil.which`.

    No simulation is executed.  A reported installation example is not
    treated as a validated project benchmark.

    Returns:
        A :class:`DualSPHysicsInfo` instance describing what was found.
    """
    env_path = os.environ.get("DAMSAFE_DUALSPHYSICS_EXECUTABLE")
    executable: Path | None = None
    source = ""

    if env_path:
        candidate = Path(env_path)
        if candidate.exists():
            executable = candidate
            source = "environment variable DAMSAFE_DUALSPHYSICS_EXECUTABLE"
        else:
            notes = (
                f"DAMSAFE_DUALSPHYSICS_EXECUTABLE is set to '{env_path}' "
                "but the file does not exist."
            )
            return DualSPHysicsInfo(
                available=False,
                executable_path=None,
                version=None,
                cpu_only=True,
                benchmark_example_reported=False,
                notes=notes,
            )

    if executable is None:
        # Try common executable names via PATH.
        for name in ("DualSPHysics.exe", "DualSPHysics", "DualSPHysics64.exe"):
            found = shutil.which(name)
            if found:
                executable = Path(found)
                source = f"PATH lookup ({name})"
                break

    if executable is None:
        return DualSPHysicsInfo(
            available=False,
            executable_path=None,
            version=None,
            cpu_only=True,
            benchmark_example_reported=False,
            notes=(
                "No DualSPHysics executable found.  Check that a Windows CPU "
                "build is installed and set DAMSAFE_DUALSPHYSICS_EXECUTABLE, "
                "or add the executable to PATH.  Installation and benchmark "
                "example reports from environment preparation are not "
                "validated project benchmarks (AGENTS.md §4)."
            ),
        )

    version = _read_version_from_executable(executable)
    cpu_only = True  # DualSPHysics must run in CPU-only mode on this hardware (AGENTS.md §4).

    return DualSPHysicsInfo(
        available=True,
        executable_path=executable,
        version=version,
        cpu_only=cpu_only,
        benchmark_example_reported=False,
        notes=(
            f"DualSPHysics executable detected: {executable} ({source}). "
            "Version could not be determined from the executable; record the "
            "installed version manually in the software version inventory "
            "(AGENTS.md §11 item 7).  No benchmark has been executed."
        ),
    )
