"""Tests that all package modules can be imported.

These tests use only standard-library modules and the package's own
modules; they do not require optional GIS or numerical dependencies.
"""

from __future__ import annotations

import importlib

import pytest

MODULES = [
    "damsafe",
    "damsafe.cli",
    "damsafe.core",
    "damsafe.core.config",
    "damsafe.core.constants",
    "damsafe.core.logging",
    "damsafe.core.paths",
    "damsafe.data",
    "damsafe.data.ingestion",
    "damsafe.preprocessing",
    "damsafe.preprocessing.crs",
    "damsafe.engines",
    "damsafe.engines.dualsphysics",
    "damsafe.engines.dualsphysics.detector",
    "damsafe.engines.dualsphysics.runner",
    "damsafe.engines.delft3d",
    "damsafe.engines.delft3d.detector",
    "damsafe.engines.delft3d.runner",
    "damsafe.postprocessing",
    "damsafe.postprocessing.maps",
    "damsafe.validation",
    "damsafe.validation.metrics",
    "damsafe.export",
    "damsafe.export.shp",
    "damsafe.export.kml",
]


@pytest.mark.parametrize("module_name", MODULES)
def test_module_imports(module_name: str) -> None:
    """Each package module must be importable without optional deps."""
    importlib.import_module(module_name)


def test_package_version_is_string() -> None:
    """The package exposes a string version."""
    import damsafe

    assert isinstance(damsafe.__version__, str)
    assert damsafe.__version__ == "0.1.0"
