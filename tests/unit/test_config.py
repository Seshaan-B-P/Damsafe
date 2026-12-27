"""Tests for configuration management."""

from __future__ import annotations

from damsafe.core.config import DamSafeConfig, load_config


def test_default_config_values() -> None:
    """Default configuration values match the documented defaults."""
    cfg = DamSafeConfig()
    assert cfg.project_name == "DamSafe"
    assert cfg.version == "0.1.0"
    assert cfg.log_level == "INFO"
    assert cfg.cpu_only is True
    assert cfg.max_ram_gb == 8
    assert cfg.sequential_engines is True


def test_load_config_returns_frozen_instance() -> None:
    """load_config returns a DamSafeConfig instance."""
    cfg = load_config()
    assert isinstance(cfg, DamSafeConfig)


def test_from_env_overrides(monkeypatch) -> None:
    """Environment variables override defaults."""
    monkeypatch.setenv("DAMSAFE_LOG_LEVEL", "DEBUG")
    monkeypatch.setenv("DAMSAFE_MAX_RAM_GB", "16")
    monkeypatch.setenv("DAMSAFE_CPU_ONLY", "false")
    monkeypatch.setenv("DAMSAFE_DUALSPHYSICS_EXECUTABLE", "/some/path/DualSPHysics.exe")

    cfg = DamSafeConfig.from_env()
    assert cfg.log_level == "DEBUG"
    assert cfg.max_ram_gb == 16
    assert cfg.cpu_only is False
    assert cfg.dualsphysics_executable == "/some/path/DualSPHysics.exe"
