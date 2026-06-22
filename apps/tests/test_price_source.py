from datetime import datetime, timezone

from energyopt.lib.price_source import (
    parse_nordpool,
    parse_price_sensor,
    parse_tibber,
    upcoming,
)

NORDPOOL = {
    "raw_today": [
        {"start": "2026-06-20T00:00:00+02:00", "end": "2026-06-20T01:00:00+02:00", "value": 0.31},
        {"start": "2026-06-20T01:00:00+02:00", "end": "2026-06-20T02:00:00+02:00", "value": 0.12},
    ],
    "raw_tomorrow": [
        {"start": "2026-06-21T00:00:00+02:00", "end": "2026-06-21T01:00:00+02:00", "value": None},
        {"start": "2026-06-21T01:00:00+02:00", "end": "2026-06-21T02:00:00+02:00", "value": 0.20},
    ],
}

TIBBER = {
    "today": [
        {"startsAt": "2026-06-20T00:00:00+02:00", "total": 0.95},
        {"startsAt": "2026-06-20T01:00:00+02:00", "total": 0.80},
    ],
}


def test_parse_nordpool_skips_nulls_and_sorts():
    slots = parse_nordpool(NORDPOOL)
    assert [s.price for s in slots] == [0.31, 0.12, 0.20]
    assert slots[0].start < slots[1].start < slots[2].start


def test_parse_tibber_uses_total():
    slots = parse_tibber(TIBBER)
    assert [s.price for s in slots] == [0.95, 0.80]


def test_autodetect():
    assert parse_price_sensor(NORDPOOL)[0].price == 0.31
    assert parse_price_sensor(TIBBER)[0].price == 0.95
    assert parse_price_sensor({}) == []
    assert parse_price_sensor({"max_price": 1.0}) == []  # Tibber summary-only sensor


def test_parse_nordpool_accepts_core_price_key():
    # HA-core nordpool.get_prices_for_date response shape uses "price", not "value"
    attrs = {
        "raw_today": [
            {"start": "2026-06-20T00:00:00+02:00", "end": "2026-06-20T01:00:00+02:00", "price": 0.42},
        ]
    }
    slots = parse_nordpool(attrs)
    assert [s.price for s in slots] == [0.42]


def test_handles_z_suffix():
    attrs = {"raw_today": [{"start": "2026-06-20T00:00:00Z", "value": 0.5}]}
    slots = parse_nordpool(attrs)
    assert slots[0].start == datetime(2026, 6, 20, 0, 0, tzinfo=timezone.utc)


def test_upcoming_filters_past_hours():
    slots = parse_nordpool(NORDPOOL)
    now = datetime(2026, 6, 20, 1, 30, tzinfo=timezone(__import__("datetime").timedelta(hours=2)))
    up = upcoming(slots, now)
    # 00:00 slot has fully passed; 01:00 (current) and tomorrow remain
    assert [s.price for s in up] == [0.12, 0.20]
