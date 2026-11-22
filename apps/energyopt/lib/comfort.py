"""Comfort-band logic for away/holiday cost optimisation (pure, testable).

While the house is empty ("borta"), we don't need normal comfort — only a
temperature *band*. The floor (e.g. 13 °C) is the lowest acceptable indoor
temperature and is held whenever heating is expensive; the ceiling (e.g. 17 °C)
is the most we ever bother heating to, used to *bank cheap/free energy* into the
building's thermal mass during the cheapest hours or on solar surplus so the
house can then coast through expensive hours.

This module decides nothing about Home Assistant: the AppDaemon app feeds it the
already-computed "is this one of today's cheapest hours" flag (from
:func:`~energyopt.lib.price_schedule.cheapest_for_duration` +
:func:`~energyopt.lib.price_schedule.is_active_now`), the current delivered price,
an absolute price ceiling and a solar-surplus flag. Everything is SEK/kWh and °C.
"""

from __future__ import annotations


def should_warm(
    scheduled_active: bool,
    surplus: bool,
    price: float | None,
    price_cap: float | None,
) -> bool:
    """Decide whether to heat toward the ceiling (vs. hold the floor).

    Precedence:

    1. **Solar surplus** → always warm: the energy is free, bank it.
    2. **Absolute price ceiling** → if the current delivered price is above
       ``price_cap`` we never heat past the floor, even in a "cheapest" hour
       (guards a uniformly expensive day where the cheapest hour is still dear).
    3. Otherwise warm only during the pre-selected cheapest hours
       (``scheduled_active``).

    A missing price (``None``) means we have no price signal, so the cap cannot
    veto; we fall back to the schedule flag.
    """
    if surplus:
        return True
    if price_cap is not None and price is not None and price > price_cap:
        return False
    return scheduled_active


def target_setpoint(floor: float, ceiling: float, warm: bool) -> float:
    """Ceiling when banking cheap heat, otherwise the comfort floor.

    ``ceiling`` is clamped up to ``floor`` so a mis-configured band (ceiling
    below floor) can never command a setpoint under the safety floor.
    """
    return max(floor, ceiling) if warm else floor
