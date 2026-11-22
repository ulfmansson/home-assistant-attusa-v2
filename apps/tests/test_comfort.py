from energyopt.lib.comfort import should_warm, target_setpoint


def test_solar_surplus_always_warms():
    # Free energy beats everything, even an over-cap price in an off-peak hour.
    assert should_warm(scheduled_active=False, surplus=True, price=9.99, price_cap=1.5)


def test_price_cap_vetoes_a_cheapest_hour():
    # Even a "cheapest" hour is skipped when the absolute price is above the cap.
    assert not should_warm(scheduled_active=True, surplus=False, price=2.0, price_cap=1.51)


def test_warms_in_cheapest_hour_under_cap():
    assert should_warm(scheduled_active=True, surplus=False, price=0.8, price_cap=1.51)


def test_holds_floor_outside_cheapest_hours():
    assert not should_warm(scheduled_active=False, surplus=False, price=0.8, price_cap=1.51)


def test_missing_price_falls_back_to_schedule():
    # No price signal -> cap cannot veto; follow the cheap-hours schedule.
    assert should_warm(scheduled_active=True, surplus=False, price=None, price_cap=1.51)
    assert not should_warm(scheduled_active=False, surplus=False, price=None, price_cap=1.51)


def test_no_cap_configured_follows_schedule():
    assert should_warm(scheduled_active=True, surplus=False, price=99.0, price_cap=None)


def test_target_setpoint_band():
    assert target_setpoint(13.0, 17.0, warm=True) == 17.0
    assert target_setpoint(13.0, 17.0, warm=False) == 13.0


def test_target_never_below_floor_even_if_band_inverted():
    # A mis-configured ceiling < floor must never command below the safety floor.
    assert target_setpoint(13.0, 10.0, warm=True) == 13.0
    assert target_setpoint(13.0, 10.0, warm=False) == 13.0
