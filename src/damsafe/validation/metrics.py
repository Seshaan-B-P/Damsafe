"""Validation metric types.

Error metrics (RMSE, Nash–Sutcliffe efficiency, bias) are computed only
against real observed data (AGENTS.md §7).  If no observed data exists,
this is stated clearly and no measurements are invented.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ValidationMetrics:
    """Validation metrics computed against real observations.

    All fields are optional — if no observed data is available, the
    absence is recorded rather than fabricating values.

    Attributes:
        rmse: Root mean square error against observations (if available).
        nash_sutcliffe_efficiency: Nash–Sutcliffe efficiency (if available).
        bias: Bias against observations (if available).
        observations_available: Whether real observed data was available.
        observation_source: Source of the observed data (if available).
        notes: Human-readable notes.
    """

    rmse: float | None = None
    nash_sutcliffe_efficiency: float | None = None
    bias: float | None = None
    observations_available: bool = False
    observation_source: str | None = None
    notes: str = ""

    @classmethod
    def no_observations(cls, reason: str) -> ValidationMetrics:
        """Return metrics indicating no observed data is available.

        Args:
            reason: Explanation of why no observations are available.

        Returns:
            A :class:`ValidationMetrics` with all numeric fields ``None``.
        """
        return cls(
            observations_available=False,
            notes=(
                "No observed validation data available.  Error metrics "
                "(RMSE, Nash–Sutcliffe efficiency, bias) cannot be computed "
                "without real observations (AGENTS.md §7). "
                f"{reason}"
            ),
        )
