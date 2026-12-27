"""Derived hydraulic channel geometry traceable to source cross-section surveys.

Category: ``channel_geometry`` (derived hydraulic geometry — NEVER labelled
``surveyed``).
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any

from damsafe.research.cross_sections import CrossSectionProfile
from damsafe.research.models import PROVENANCE_INTERPOLATED


@dataclass(frozen=True)
class DerivedChannelGeometry:
    """Hydraulic section properties derived from a source cross-section profile."""

    section_id: str
    water_surface_elevation_m: float
    total_profile_width_m: float
    top_width_m: float
    flow_area_m2: float
    wetted_perimeter_m: float
    hydraulic_radius_m: float
    max_depth_m: float
    source_section_dedup_key: str
    source_raw_sha256: str
    source_provenance_class: str
    provenance_class: str = PROVENANCE_INTERPOLATED
    derivation_method: str = "trapezoidal_rule_from_cross_section"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def derive_channel_geometry(
    profile: CrossSectionProfile,
    water_surface_elevation_m: float,
) -> DerivedChannelGeometry:
    """Compute hydraulic geometry at *water_surface_elevation_m* from *profile*.

    Raises:
        ValueError: If stationing is non-monotonic or water level is at/below bed.
    """
    if not profile.is_monotonic_stationing:
        raise ValueError(
            f"Cannot derive channel geometry for '{profile.section_id}': "
            "stationing must be strictly monotonic."
        )
    if not math.isfinite(water_surface_elevation_m):
        raise ValueError("water_surface_elevation_m must be finite.")

    pts = profile.points
    area = 0.0
    wetted = 0.0
    top_width = 0.0
    max_depth = 0.0

    for i in range(len(pts) - 1):
        x0, z0 = pts[i].station_m, pts[i].bed_elevation_m
        x1, z1 = pts[i + 1].station_m, pts[i + 1].bed_elevation_m
        d0 = water_surface_elevation_m - z0
        d1 = water_surface_elevation_m - z1
        dx = x1 - x0
        if dx <= 0:
            continue

        max_depth = max(max_depth, d0, d1)
        if d0 <= 0 and d1 <= 0:
            continue
        if d0 >= 0 and d1 >= 0:
            area += 0.5 * (d0 + d1) * dx
            wetted += math.hypot(dx, z1 - z0)
            top_width += dx
        else:
            # Linear crossing where water surface intersects bank slope.
            frac = d0 / (d0 - d1)
            sub_dx = dx * frac if d0 > 0 else dx * (1.0 - frac)
            sub_dz = (z1 - z0) * (sub_dx / dx)
            sub_d = max(d0, d1)
            area += 0.5 * sub_d * sub_dx
            wetted += math.hypot(sub_dx, sub_dz)
            top_width += sub_dx

    if area <= 0.0 or wetted <= 0.0:
        raise ValueError(
            f"Water-surface elevation {water_surface_elevation_m} m is at or below "
            f"minimum bed elevation for section '{profile.section_id}'."
        )

    total_profile_width = round(pts[-1].station_m - pts[0].station_m, 6)
    return DerivedChannelGeometry(
        section_id=profile.section_id,
        water_surface_elevation_m=water_surface_elevation_m,
        total_profile_width_m=total_profile_width,
        top_width_m=round(top_width, 6),
        flow_area_m2=round(area, 6),
        wetted_perimeter_m=round(wetted, 6),
        hydraulic_radius_m=round(area / wetted, 6),
        max_depth_m=round(max_depth, 6),
        source_section_dedup_key=profile.dedup_key,
        source_raw_sha256=profile.raw_sha256,
        source_provenance_class=profile.provenance_class,
    )
