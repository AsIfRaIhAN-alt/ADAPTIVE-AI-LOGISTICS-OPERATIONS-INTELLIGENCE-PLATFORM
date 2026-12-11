"""Organizational Memory (FR13, UC-06).

After a user confirms a decision, the ratio between the final quantity and the
recommended quantity is blended into a per-item adjustment factor with an
exponential moving average. The factor is applied only after MIN_DECISIONS
confirmed decisions, so one unusual decision cannot change the plan.
"""
from __future__ import annotations

MIN_DECISIONS = 5
ALPHA = 0.3            # weight of the newest decision
RATIO_LIMITS = (0.2, 3.0)


def update_factor(factor: float, decisions: int, recommended: float, final: float) -> tuple[float, int]:
    """Return the new (factor, decision count) after one confirmed decision."""
    if recommended <= 0:
        return factor, decisions  # nothing to learn from a zero recommendation
    ratio = min(max(final / recommended, RATIO_LIMITS[0]), RATIO_LIMITS[1])
    new_factor = ratio if decisions == 0 else (1 - ALPHA) * factor + ALPHA * ratio
    return round(new_factor, 4), decisions + 1


def is_applied(decisions: int) -> bool:
    return decisions >= MIN_DECISIONS
