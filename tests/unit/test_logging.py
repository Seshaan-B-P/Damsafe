"""Tests for logging infrastructure."""

from __future__ import annotations

import logging

from damsafe.core.config import DamSafeConfig
from damsafe.core.logging import get_logger, setup_logging


def test_setup_logging_configures_root_logger() -> None:
    """setup_logging configures the damsafe root logger."""
    config = DamSafeConfig(log_level="DEBUG")
    setup_logging(config)
    logger = logging.getLogger("damsafe")
    assert logger.level == logging.DEBUG


def test_setup_logging_without_config_uses_load_config(monkeypatch) -> None:
    """setup_logging() with config=None loads configuration from env."""
    monkeypatch.setenv("DAMSAFE_LOG_LEVEL", "WARNING")
    setup_logging()
    logger = logging.getLogger("damsafe")
    assert logger.level == logging.WARNING


def test_setup_logging_level_override() -> None:
    """Explicit level argument overrides config log level."""
    config = DamSafeConfig(log_level="INFO")
    setup_logging(config=config, level="ERROR")
    logger = logging.getLogger("damsafe")
    assert logger.level == logging.ERROR


def test_setup_logging_does_not_duplicate_handlers() -> None:
    """Calling setup_logging repeatedly does not add duplicate handlers."""
    logger = logging.getLogger("damsafe")
    setup_logging(DamSafeConfig(log_level="INFO"))
    initial_count = len(logger.handlers)
    setup_logging(DamSafeConfig(log_level="DEBUG"))
    assert len(logger.handlers) == initial_count


def test_get_logger_returns_logger() -> None:
    """get_logger returns a logging.Logger with the damsafe namespace."""
    logger = get_logger("test_module")
    assert isinstance(logger, logging.Logger)
    assert logger.name == "damsafe.test_module"
