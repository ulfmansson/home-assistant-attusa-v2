"""Solar-surplus helpers (GoodWe PV vs house consumption).

Pure functions so the "should this load run on free solar?" decision is testable.
"""

from __future__ import annotations


def surplus_w(pv_power_w: float, house_consumption_w: float) -> float:
    """Instantaneous spare PV power after the house's own load (W).

    Positive = exporting / spare solar available for a flexible load.
    """
    return pv_power_w - house_consumption_w


def is_surplus(pv_power_w: float, house_consumption_w: float, threshold_w: float = 0.0) -> bool:
    """True when spare solar exceeds ``threshold_w`` (a margin to avoid flapping)."""
    return surplus_w(pv_power_w, house_consumption_w) >= threshold_w


def amps_available(
    surplus_power_w: float,
    *,
    phases: int = 3,
    voltage: float = 230.0,
    min_a: float = 6.0,
    max_a: float = 16.0,
) -> float:
    """Charge current (A) that the current solar surplus can sustain.

    Returns 0.0 if the surplus cannot reach the charger's minimum current
    (most EVSEs cannot charge below ~6 A). Otherwise clamps to [min_a, max_a].
    """
    if surplus_power_w <= 0 or phases < 1 or voltage <= 0:
        return 0.0
    amps = surplus_power_w / (phases * voltage)
    if amps < min_a:
        return 0.0
    return min(amps, max_a)
