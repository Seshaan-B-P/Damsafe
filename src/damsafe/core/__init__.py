"""Core utilities, configuration, constants, logging, and path helpers."""

from damsafe.core.config import DamSafeConfig, load_config
from damsafe.core.constants import DEFAULT_CRS_EPSG, GRAVITY, WATER_DENSITY
from damsafe.core.logging import get_logger, setup_logging
from damsafe.core.paths import (
    DATA_DIR,
    DATA_METADATA_DIR,
    DATA_PROCESSED_DIR,
    DATA_RAW_DIR,
    DOCS_DIR,
    MODELS_DIR,
    OUTPUTS_DIR,
    PROJECT_ROOT,
    SCRIPTS_DIR,
    TESTS_DIR,
)

__all__ = [
    "DamSafeConfig",
    "load_config",
    "GRAVITY",
    "WATER_DENSITY",
    "DEFAULT_CRS_EPSG",
    "setup_logging",
    "get_logger",
    "PROJECT_ROOT",
    "DATA_DIR",
    "DATA_RAW_DIR",
    "DATA_PROCESSED_DIR",
    "DATA_METADATA_DIR",
    "MODELS_DIR",
    "OUTPUTS_DIR",
    "TESTS_DIR",
    "SCRIPTS_DIR",
    "DOCS_DIR",
]
