"""Delft3D FM flexible mesh engine integration.

Provides reach-scale river routing, water-level computation, and
inundation-extent cross-validation against SPH.  CPU-only execution.
Licensing: simulation engines under AGPL/GPL/LGPL as applicable; GUI and
binary distribution terms may differ (AGENTS.md §5).
"""

from damsafe.engines.delft3d.detector import (
    Delft3DFMInfo,
    detect_delft3dfm,
)

__all__ = ["Delft3DFMInfo", "detect_delft3dfm"]
