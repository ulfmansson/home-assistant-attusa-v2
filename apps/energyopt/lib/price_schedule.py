"""Pick the cheapest hours/windows to run a load, over a list of hourly prices.

Decoupled from Home Assistant: callers pass a list of :class:`PriceSlot` (built
from Tibber ``today``/``tomorrow`` price attributes or a Nordpool sensor) and the
*delivered* price (run them through :class:`~energyopt.lib.cost_model` first).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class PriceSlot:
    start: datetime
    price: float  # delivered SEK/kWh for this hour
    duration_h: float = 1.0


def hours_needed(energy_kwh: float, power_kw: float) -> int:
    """Whole hour-slots needed to deliver ``energy_kwh`` at ``power_kw``."""
    if power_kw <= 0:
        raise ValueError("power_kw must be > 0")
    if energy_kwh <= 0:
        return 0
    return math.ceil(energy_kwh / power_kw)


def _before(slots: list[PriceSlot], deadline: datetime | None) -> list[PriceSlot]:
    if deadline is None:
        return list(slots)
    return [s for s in slots if s.start < deadline]


def cheapest_slots(
    slots: list[PriceSlot],
    n: int,
    deadline: datetime | None = None,
) -> list[PriceSlot]:
    """The ``n`` cheapest slots (optionally before ``deadline``), in time order.

    Ties broken by earlier start so a load runs sooner when prices are equal.
    """
    candidates = _before(slots, deadline)
    if n <= 0 or not candidates:
        return []
    ranked = sorted(candidates, key=lambda s: (s.price, s.start))[:n]
    return sorted(ranked, key=lambda s: s.start)


def cheapest_for_duration(
    slots: list[PriceSlot],
    hours: float,
    deadline: datetime | None = None,
) -> list[PriceSlot]:
    """Cheapest set of slots whose total duration covers ``hours`` (time order).

    Duration-aware so it works with 15-min *or* 60-min price slots: it keeps
    adding the next-cheapest slot until the accumulated ``duration_h`` reaches
    ``hours``.
    """
    candidates = _before(slots, deadline)
    if hours <= 0 or not candidates:
        return []
    chosen: list[PriceSlot] = []
    total = 0.0
    for s in sorted(candidates, key=lambda s: (s.price, s.start)):
        if total >= hours:
            break
        chosen.append(s)
        total += s.duration_h
    return sorted(chosen, key=lambda s: s.start)


def cheapest_contiguous(
    slots: list[PriceSlot],
    n: int,
    deadline: datetime | None = None,
) -> list[PriceSlot]:
    """Cheapest contiguous block of ``n`` slots (lowest total price).

    Use for loads that should not start/stop repeatedly (e.g. a pump cycle).
    """
    candidates = sorted(_before(slots, deadline), key=lambda s: s.start)
    if n <= 0 or len(candidates) < n:
        return []
    best_i, best_sum = 0, math.inf
    for i in range(len(candidates) - n + 1):
        window = candidates[i : i + n]
        total = sum(s.price for s in window)
        if total < best_sum:
            best_sum, best_i = total, i
    return candidates[best_i : best_i + n]


def slots_below(
    slots: list[PriceSlot],
    threshold: float,
    deadline: datetime | None = None,
) -> list[PriceSlot]:
    """All slots at or below ``threshold`` SEK/kWh, in time order."""
    return sorted(
        (s for s in _before(slots, deadline) if s.price <= threshold),
        key=lambda s: s.start,
    )


def is_active_now(selected: list[PriceSlot], now: datetime) -> bool:
    """True if ``now`` falls inside one of the selected slots."""
    for s in selected:
        end = s.start.timestamp() + s.duration_h * 3600
        if s.start.timestamp() <= now.timestamp() < end:
            return True
    return False
