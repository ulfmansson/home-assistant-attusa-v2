"""Parse an hourly price curve out of a Home Assistant price-sensor's attributes.

The Tibber HA sensor only exposes summary stats (min/max/avg), not the hourly
curve, so the optimizer needs a feed that publishes per-hour prices. Two common
shapes are supported (auto-detected):

* **Nordpool** (HACS) — attributes ``raw_today`` / ``raw_tomorrow``: lists of
  ``{"start": iso, "end": iso, "value": <spot SEK/kWh, excl VAT/tax/grid>}``.
* **Tibber API** (``priceInfo``) — ``today`` / ``tomorrow``: lists of
  ``{"startsAt": iso, "total": <consumer price>}``.

Returns chronological :class:`PriceSlot`s whose ``price`` is the *raw* feed value
(spot for Nordpool, consumer total for Tibber). Run spot through
:class:`~energyopt.lib.cost_model.DeliveredCostModel` to get the delivered cost.
"""

from __future__ import annotations

from datetime import datetime

from .price_schedule import PriceSlot


def _parse_dt(value: str) -> datetime:
    # Accept trailing 'Z' (UTC) which older Pythons' fromisoformat rejects.
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    return datetime.fromisoformat(value)


def _duration_h(row: dict, start: datetime) -> float:
    end = row.get("end")
    if end:
        try:
            return max((_parse_dt(end) - start).total_seconds() / 3600.0, 0.0) or 1.0
        except (ValueError, TypeError):
            pass
    return 1.0


def parse_nordpool(attrs: dict) -> list[PriceSlot]:
    slots: list[PriceSlot] = []
    for key in ("raw_today", "raw_tomorrow"):
        for row in attrs.get(key) or []:
            # custom Nordpool uses "value"; HA-core get_prices_for_date uses "price"
            value = row.get("value", row.get("price"))
            if value is None:
                continue  # null for not-yet-published hours
            start = _parse_dt(row["start"])
            slots.append(PriceSlot(start=start, price=float(value), duration_h=_duration_h(row, start)))
    return sorted(slots, key=lambda s: s.start)


def parse_tibber(attrs: dict) -> list[PriceSlot]:
    slots: list[PriceSlot] = []
    for key in ("today", "tomorrow"):
        for row in attrs.get(key) or []:
            total = row.get("total")
            if total is None:
                continue
            slots.append(PriceSlot(start=_parse_dt(row["startsAt"]), price=float(total)))
    return sorted(slots, key=lambda s: s.start)


def parse_price_sensor(attrs: dict) -> list[PriceSlot]:
    """Auto-detect the feed shape and return chronological hourly slots."""
    if not attrs:
        return []
    if "raw_today" in attrs or "raw_tomorrow" in attrs:
        return parse_nordpool(attrs)
    if "today" in attrs or "tomorrow" in attrs:
        return parse_tibber(attrs)
    return []


def upcoming(slots: list[PriceSlot], now: datetime) -> list[PriceSlot]:
    """Slots whose hour has not fully passed yet (current + future)."""
    return [s for s in slots if s.start.timestamp() + s.duration_h * 3600 > now.timestamp()]
