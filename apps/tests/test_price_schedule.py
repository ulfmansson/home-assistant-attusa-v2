from datetime import datetime, timedelta

from energyopt.lib.price_schedule import (
    PriceSlot,
    cheapest_contiguous,
    cheapest_for_duration,
    cheapest_slots,
    hours_needed,
    is_active_now,
    slots_below,
)

BASE = datetime(2026, 6, 20, 0, 0, 0)


def make(prices):
    return [PriceSlot(start=BASE + timedelta(hours=i), price=p) for i, p in enumerate(prices)]


def test_hours_needed_rounds_up():
    assert hours_needed(10, 3.0) == 4  # 10/3 -> ceil 4
    assert hours_needed(0, 3.0) == 0
    assert hours_needed(6, 2.0) == 3


def test_cheapest_slots_picks_lowest_in_time_order():
    slots = make([1.0, 0.2, 0.5, 0.1, 0.9])
    chosen = cheapest_slots(slots, 2)
    assert [s.price for s in chosen] == [0.2, 0.1]  # returned in time order
    assert chosen[0].start < chosen[1].start


def test_cheapest_slots_respects_deadline():
    slots = make([0.9, 0.8, 0.1, 0.05])  # the two cheapest are after the deadline
    deadline = BASE + timedelta(hours=2)
    chosen = cheapest_slots(slots, 2, deadline=deadline)
    assert [s.price for s in chosen] == [0.9, 0.8]


def test_cheapest_slots_tie_prefers_earlier():
    slots = make([0.2, 0.2, 0.2])
    chosen = cheapest_slots(slots, 1)
    assert chosen[0].start == BASE


def test_cheapest_for_duration_60min_slots():
    slots = make([0.5, 0.1, 0.3, 0.05, 0.9])  # 1h slots
    chosen = cheapest_for_duration(slots, 2)  # need 2 hours
    assert sorted(s.price for s in chosen) == [0.05, 0.1]


def test_cheapest_for_duration_15min_slots():
    # eight 15-min slots = 2 hours total; ask for 1 hour -> 4 cheapest quarters
    slots = [
        PriceSlot(start=BASE + timedelta(minutes=15 * i), price=p, duration_h=0.25)
        for i, p in enumerate([0.9, 0.1, 0.2, 0.8, 0.05, 0.15, 0.7, 0.6])
    ]
    chosen = cheapest_for_duration(slots, 1.0)
    assert len(chosen) == 4  # 4 * 0.25h = 1h
    assert sorted(s.price for s in chosen) == [0.05, 0.1, 0.15, 0.2]


def test_cheapest_contiguous_minimizes_block_sum():
    slots = make([0.5, 0.1, 0.1, 0.9, 0.2, 0.2])
    chosen = cheapest_contiguous(slots, 2)
    assert [s.start.hour for s in chosen] == [1, 2]  # 0.1 + 0.1 is the cheapest pair


def test_cheapest_contiguous_too_few_slots():
    assert cheapest_contiguous(make([0.1]), 2) == []


def test_slots_below_threshold():
    slots = make([0.3, 0.1, 0.25, 0.05])
    chosen = slots_below(slots, 0.25)
    assert [s.price for s in chosen] == [0.1, 0.25, 0.05]


def test_is_active_now():
    chosen = make([0.1, 0.1])  # hours 0 and 1
    assert is_active_now(chosen, BASE + timedelta(minutes=30))
    assert is_active_now(chosen, BASE + timedelta(hours=1, minutes=59))
    assert not is_active_now(chosen, BASE + timedelta(hours=2, minutes=1))
