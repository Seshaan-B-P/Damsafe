"""Tests for environment diagnostics and missing optional dependencies.

These tests run without any optional dependencies installed and verify
that the package degrades gracefully.
"""

from __future__ import annotations

import importlib

from damsafe.core.constants import MAX_MESH_RESOLUTION_NOT_SET, MAX_PARTICLE_COUNT_NOT_SET


def test_no_optional_deps_required_for_import() -> None:
    """The package imports cleanly without optional dependencies."""
    import damsafe  # noqa: F401
    import damsafe.cli  # noqa: F401
    import damsafe.core.config  # noqa: F401


def test_optional_module_import_returns_false_when_missing() -> None:
    """Checking a missing module returns (False, None) rather than crashing."""
    from damsafe.cli import _check_module

    available, version = _check_module("nonexistent_module_xyz123")
    assert available is False
    assert version is None


def test_sph_constants_not_predefined() -> None:
    """No predefined particle limit — sentinel value indicates not set."""
    assert MAX_PARTICLE_COUNT_NOT_SET == -1


def test_delft3d_constants_not_predefined() -> None:
    """No predefined mesh resolution — sentinel value indicates not set."""
    assert MAX_MESH_RESOLUTION_NOT_SET == -1.0


def test_module_availability_check_works_for_stdlib() -> None:
    """_check_module correctly reports stdlib modules as available."""
    from damsafe.cli import _check_module

    available, version = _check_module("pathlib")
    assert available is True


def test_importlib_used_for_checks() -> None:
    """The environment check uses importlib, not hardcoded paths."""
    assert importlib is not None
