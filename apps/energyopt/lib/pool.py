"""Pool filter-pump speed logic (pure, testable).

The filter pump still runs its required daily turnover hours no matter what — a
pool left un-circulated goes stagnant even with nobody home. What changes is the
*speed*:

* Normally the pump idles at ``default_speed`` (the lowest relay) and only boosts
  to ``solar_speed`` while there is solar surplus to soak up.
* While the house is empty ("borta") we skip that boost entirely and hold the
  lowest speed: nobody is swimming, so there is no reason to turn the water over
  faster than the minimum, and the surplus is better banked elsewhere.
"""

from __future__ import annotations


def pump_speed(
    surplus: bool,
    default_speed: str,
    solar_speed: str,
    away: bool = False,
) -> str:
    """Pick the pump speed.

    Returns ``default_speed`` (the lowest) whenever the house is away, or when
    there is no solar surplus to bank. Only a surplus *and* someone home boosts
    to ``solar_speed``.
    """
    if away:
        return default_speed
    return solar_speed if surplus else default_speed
