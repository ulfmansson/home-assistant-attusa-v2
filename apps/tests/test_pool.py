from energyopt.lib.pool import pump_speed


def test_away_holds_lowest_even_on_surplus():
    # "Borta" on: ignore the solar boost, stay at the lowest speed.
    assert pump_speed(surplus=True, default_speed="low", solar_speed="high", away=True) == "low"


def test_away_holds_lowest_without_surplus():
    assert pump_speed(surplus=False, default_speed="low", solar_speed="high", away=True) == "low"


def test_home_boosts_to_solar_speed_on_surplus():
    assert pump_speed(surplus=True, default_speed="low", solar_speed="high", away=False) == "high"


def test_home_defaults_without_surplus():
    assert pump_speed(surplus=False, default_speed="low", solar_speed="high", away=False) == "low"


def test_away_defaults_false_keeps_old_behaviour():
    # Omitting `away` must behave exactly as before this feature existed.
    assert pump_speed(surplus=True, default_speed="low", solar_speed="high") == "high"
    assert pump_speed(surplus=False, default_speed="low", solar_speed="high") == "low"
