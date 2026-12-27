"""Centralised configuration management for DamSafe.

Configuration is built from environment variables with sensible defaults.
No machine-specific executable paths are hard-coded; engine locations are
discovered at runtime through :func:`damsafe.core.paths` and environment
variables.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class DamSafeConfig:
    """Application-wide configuration.

    All fields are read from environment variables where present, otherwise
    defaults are used.  The configuration is intentionally immutable so that
    runtime state cannot be accidentally mutated.
    """

    project_name: str = "DamSafe"
    version: str = "0.1.0"
    log_level: str = "INFO"
    log_format: str = "%(asctime)s %(levelname)s %(name)s: %(message)s"
    data_dir: Path = field(default_factory=lambda: Path("data"))
    models_dir: Path = field(default_factory=lambda: Path("models"))
    outputs_dir: Path = field(default_factory=lambda: Path("outputs"))
    docs_dir: Path = field(default_factory=lambda: Path("docs"))
    scripts_dir: Path = field(default_factory=lambda: Path("scripts"))
    dualsphysics_executable: str | None = None
    delft3d_executable: str | None = None
    cpu_only: bool = True
    max_ram_gb: int = 8
    sequential_engines: bool = True

    @classmethod
    def from_env(cls) -> DamSafeConfig:
        """Build configuration from environment variables.

        Environment variables recognised:

        * ``DAMSAFE_LOG_LEVEL`` — logging level (default ``INFO``)
        * ``DAMSAFE_DATA_DIR`` — data directory (default ``data``)
        * ``DAMSAFE_MODELS_DIR`` — models directory (default ``models``)
        * ``DAMSAFE_OUTPUTS_DIR`` — outputs directory (default ``outputs``)
        * ``DAMSAFE_DUALSPHYSICS_EXECUTABLE`` — DualSPHysics executable path
        * ``DAMSAFE_DELFT3D_EXECUTABLE`` — Delft3D FM executable path
        * ``DAMSAFE_CPU_ONLY`` — force CPU-only execution (default ``true``)
        * ``DAMSAFE_MAX_RAM_GB`` — maximum RAM in GB (default ``8``)
        """
        return cls(
            log_level=os.environ.get("DAMSAFE_LOG_LEVEL", "INFO"),
            data_dir=Path(os.environ.get("DAMSAFE_DATA_DIR", "data")),
            models_dir=Path(os.environ.get("DAMSAFE_MODELS_DIR", "models")),
            outputs_dir=Path(os.environ.get("DAMSAFE_OUTPUTS_DIR", "outputs")),
            docs_dir=Path(os.environ.get("DAMSAFE_DOCS_DIR", "docs")),
            scripts_dir=Path(os.environ.get("DAMSAFE_SCRIPTS_DIR", "scripts")),
            dualsphysics_executable=os.environ.get(
                "DAMSAFE_DUALSPHYSICS_EXECUTABLE"
            ),
            delft3d_executable=os.environ.get("DAMSAFE_DELFT3D_EXECUTABLE"),
            cpu_only=os.environ.get("DAMSAFE_CPU_ONLY", "true").lower() == "true",
            max_ram_gb=int(os.environ.get("DAMSAFE_MAX_RAM_GB", "8")),
            sequential_engines=True,
        )


def load_config() -> DamSafeConfig:
    """Load the application configuration from the environment.

    Returns:
        A frozen :class:`DamSafeConfig` instance.
    """
    return DamSafeConfig.from_env()
