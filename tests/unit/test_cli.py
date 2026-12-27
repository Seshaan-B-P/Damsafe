"""Tests for the DamSafe CLI.

Verifies --help, --version, subcommand help, and the doctor subcommand
without executing simulations or requiring optional dependencies.
"""

from __future__ import annotations

import pytest

from damsafe.cli import main


def test_help_exits_zero(capsys) -> None:
    """``--help`` exits with code 0 and prints usage."""
    with pytest.raises(SystemExit) as exc_info:
        main(["--help"])
    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert "usage:" in captured.out.lower()
    assert "doctor" in captured.out
    assert "data" in captured.out
    assert "preprocess" in captured.out
    assert "--version" in captured.out


def test_version_exits_zero(capsys) -> None:
    """``--version`` prints the version and exits with code 0."""
    assert main(["--version"]) == 0
    captured = capsys.readouterr()
    assert "DamSafe 0.1.0" in captured.out


def test_no_command_shows_help(capsys) -> None:
    """No subcommand shows help and exits with code 0."""
    assert main([]) == 0
    captured = capsys.readouterr()
    assert "doctor" in captured.out
    assert "--version" in captured.out


def test_data_help_exits_zero(capsys) -> None:
    """``data --help`` exits with code 0 and lists data subcommands."""
    with pytest.raises(SystemExit) as exc_info:
        main(["data", "--help"])
    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert "register" in captured.out
    assert "inspect" in captured.out
    assert "list" in captured.out


def test_preprocess_help_exits_zero(capsys) -> None:
    """``preprocess --help`` exits with code 0 and lists subcommands."""
    with pytest.raises(SystemExit) as exc_info:
        main(["preprocess", "--help"])
    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    assert "inspect-crs" in captured.out
    assert "reproject" in captured.out
    assert "clip" in captured.out
    assert "resample" in captured.out


def test_doctor_runs(capsys) -> None:
    """``doctor`` runs and produces a report without crashing."""
    assert main(["doctor"]) == 0
    captured = capsys.readouterr()
    assert "DamSafe — Environment Doctor Report" in captured.out
    assert "DualSPHysics" in captured.out or "dualsphysics" in captured.out.lower()
    assert "Delft3D FM" in captured.out or "delft3d" in captured.out.lower()
    assert "numpy" in captured.out.lower()
    assert "rasterio" in captured.out.lower()
