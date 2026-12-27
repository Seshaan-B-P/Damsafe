"""Named, documented scientific constants.

No magic numbers are used anywhere in the codebase; every scientific
constant is defined here with its value, unit, and source documentation.
"""

from __future__ import annotations

#: Standard acceleration due to gravity, in metres per second squared.
#: Source: ISO 80000-3:2019 / standard gravity.
GRAVITY: float = 9.80665

#: Density of pure water at 4 °C, in kilograms per cubic metre.
WATER_DENSITY: float = 1000.0

#: Default horizontal CRS candidate for Tamil Nadu — UTM zone 43N (EPSG:32643).
#: Note: Mettur Dam at ~77.7°E lies at the edge of zone 43N; the correct
#: zone must be verified per dataset (AGENTS.md §6).
DEFAULT_CRS_EPSG: int = 32643

#: Default vertical datum placeholder — must be confirmed per dataset.
DEFAULT_VERTICAL_DATUM: str = "EGM96"

#: Provenance tag values as required by AGENTS.md §1 and §6.
PROVENANCE_SURVEYED: str = "surveyed"
PROVENANCE_ESTIMATED: str = "estimated"
PROVENANCE_INTERPOLATED: str = "interpolated"

#: Valid provenance tags.
VALID_PROVENANCE_TAGS: frozenset[str] = frozenset(
    {
        PROVENANCE_SURVEYED,
        PROVENANCE_ESTIMATED,
        PROVENANCE_INTERPOLATED,
    }
)

#: Default maximum feasible particle count — not predefined; must be
#: established via benchmarking on target hardware (AGENTS.md §4).
MAX_PARTICLE_COUNT_NOT_SET: int = -1

#: Default maximum feasible mesh resolution — not predefined; must be
#: established via benchmarking on target hardware (AGENTS.md §5).
MAX_MESH_RESOLUTION_NOT_SET: float = -1.0


def is_valid_provenance(tag: str) -> bool:
    """Return ``True`` if *tag* is a recognised provenance tag.

    Args:
        tag: The provenance tag to validate.

    Returns:
        ``True`` if the tag is one of ``surveyed``, ``estimated``,
        or ``interpolated``; ``False`` otherwise.
    """
    return tag in VALID_PROVENANCE_TAGS
