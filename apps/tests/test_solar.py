from energyopt.lib.solar import amps_available, is_surplus, surplus_w


def test_surplus_w():
    assert surplus_w(4733, 2160) == 2573
    assert surplus_w(500, 2000) == -1500


def test_is_surplus_threshold():
    assert is_surplus(4000, 2000, threshold_w=1000)
    assert not is_surplus(4000, 3500, threshold_w=1000)


def test_amps_available_clamps_to_max():
    # huge surplus -> clamped to max_a
    assert amps_available(20000, phases=3, voltage=230, max_a=16) == 16.0


def test_amps_available_below_min_returns_zero():
    # ~1000 W over 3*230 ~= 1.45 A, below 6 A minimum
    assert amps_available(1000, phases=3, voltage=230, min_a=6) == 0.0


def test_amps_available_single_phase():
    amps = amps_available(3680, phases=1, voltage=230, min_a=6, max_a=16)
    assert amps == 16.0  # 3680/230 = 16 A exactly


def test_amps_available_no_surplus():
    assert amps_available(-500) == 0.0
