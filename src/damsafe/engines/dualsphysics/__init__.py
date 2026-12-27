"""DualSPHysics SPH engine integration.

Provides near-field dam-break wave propagation, free-surface behaviour,
dry-bed wetting, and inundation mapping.  CPU-only execution; no CUDA.
"""

from damsafe.engines.dualsphysics.detector import (
    DualSPHysicsInfo,
    detect_dualsphysics,
)

__all__ = ["DualSPHysicsInfo", "detect_dualsphysics"]
