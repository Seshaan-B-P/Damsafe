"""Project path helpers using :mod:`pathlib`.

No hard-coded absolute paths are used.  All paths are resolved relative to
the project root (the directory containing this file's ancestors up to the
repository root) or via environment variables.
"""

from __future__ import annotations

import os
from pathlib import Path

#: Repository root — the directory that contains ``pyproject.toml``,
#: ``AGENTS.md``, ``README.md``, and ``.git``.
PROJECT_ROOT: Path = Path(__file__).resolve().parents[3]

#: Data directory (raw, processed, metadata).
DATA_DIR: Path = Path(os.environ.get("DAMSAFE_DATA_DIR", PROJECT_ROOT / "data"))

#: Raw datasets — never edited (AGENTS.md §2.1, §6).
DATA_RAW_DIR: Path = DATA_DIR / "raw"

#: Preprocessed copies — never raw originals (AGENTS.md §2.1).
DATA_PROCESSED_DIR: Path = DATA_DIR / "processed"

#: Version-controlled manifests, provenance, CRS, vertical datum records.
DATA_METADATA_DIR: Path = DATA_DIR / "metadata"

#: DualSPHysics and Delft3D FM model runs and benchmarks.
MODELS_DIR: Path = Path(
    os.environ.get("DAMSAFE_MODELS_DIR", PROJECT_ROOT / "models")
)

#: Generated simulation outputs (not tracked in Git).
OUTPUTS_DIR: Path = Path(
    os.environ.get("DAMSAFE_OUTPUTS_DIR", PROJECT_ROOT / "outputs")
)

#: Phase 1 documentation.
DOCS_DIR: Path = Path(os.environ.get("DAMSAFE_DOCS_DIR", PROJECT_ROOT / "docs"))

#: Helper scripts (not yet implemented).
SCRIPTS_DIR: Path = Path(os.environ.get("DAMSAFE_SCRIPTS_DIR", PROJECT_ROOT / "scripts"))

#: Unit and integration test directory.
TESTS_DIR: Path = Path(os.environ.get("DAMSAFE_TESTS_DIR", PROJECT_ROOT / "tests"))

#: SPH simulation artifacts (not tracked in Git).
OUTPUTS_SPH_DIR: Path = OUTPUTS_DIR / "sph"

#: Delft3D FM simulation artifacts (not tracked in Git).
OUTPUTS_DELFT3D_DIR: Path = OUTPUTS_DIR / "delft3d"

#: SPH vs Delft3D FM comparison outputs (not tracked in Git).
OUTPUTS_COMPARISON_DIR: Path = OUTPUTS_DIR / "comparison"

#: Exported SHP/KML GIS outputs (not tracked in Git).
OUTPUTS_GIS_DIR: Path = OUTPUTS_DIR / "gis"

#: DualSPHysics benchmark directory.
MODELS_DUALSPHYSICS_BENCHMARK_DIR: Path = MODELS_DIR / "dualsphysics" / "benchmark"

#: DualSPHysics Mettur Dam directory.
MODELS_DUALSPHYSICS_METTUR_DIR: Path = MODELS_DIR / "dualsphysics" / "mettur"

#: Delft3D FM benchmark directory.
MODELS_DELFT3D_BENCHMARK_DIR: Path = MODELS_DIR / "delft3d" / "benchmark"

#: Delft3D FM Mettur Dam directory.
MODELS_DELFT3D_METTUR_DIR: Path = MODELS_DIR / "delft3d" / "mettur"

__all__ = [
    "PROJECT_ROOT",
    "DATA_DIR",
    "DATA_RAW_DIR",
    "DATA_PROCESSED_DIR",
    "DATA_METADATA_DIR",
    "MODELS_DIR",
    "OUTPUTS_DIR",
    "DOCS_DIR",
    "SCRIPTS_DIR",
    "TESTS_DIR",
    "OUTPUTS_SPH_DIR",
    "OUTPUTS_DELFT3D_DIR",
    "OUTPUTS_COMPARISON_DIR",
    "OUTPUTS_GIS_DIR",
    "MODELS_DUALSPHYSICS_BENCHMARK_DIR",
    "MODELS_DUALSPHYSICS_METTUR_DIR",
    "MODELS_DELFT3D_BENCHMARK_DIR",
    "MODELS_DELFT3D_METTUR_DIR",
]
