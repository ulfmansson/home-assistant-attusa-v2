import pytest

from energyopt.lib.cost_model import DeliveredCostModel, TariffConfig, ORE


def test_import_price_default_sweden_assumptions():
    # spot incl VAT; add energy tax + grid, each with VAT on top.
    cfg = TariffConfig(
        grid_transfer=26.45 * ORE,
        energy_tax=54.90 * ORE,
        vat_rate=0.25,
        spot_includes_vat=True,
        spot_includes_energy_tax=False,
        spot_includes_grid=False,
    )
    m = DeliveredCostModel(cfg)
    spot = 0.50  # SEK/kWh, incl VAT
    expected = 0.50 + (0.2645 + 0.5490) * 1.25
    assert m.import_price(spot) == pytest.approx(expected, abs=1e-9)


def test_import_price_when_spot_excludes_vat():
    cfg = TariffConfig(spot_includes_vat=False, grid_transfer=0.25, energy_tax=0.50, vat_rate=0.25)
    m = DeliveredCostModel(cfg)
    # everything excl VAT, VAT applied to the whole sum
    expected = (0.40 + 0.25 + 0.50) * 1.25
    assert m.import_price(0.40) == pytest.approx(expected, abs=1e-9)


def test_import_price_when_tibber_already_includes_everything():
    cfg = TariffConfig(
        spot_includes_vat=True,
        spot_includes_energy_tax=True,
        spot_includes_grid=True,
    )
    m = DeliveredCostModel(cfg)
    assert m.import_price(1.10) == pytest.approx(1.10, abs=1e-9)


def test_export_price_microproducer():
    cfg = TariffConfig(
        vat_rate=0.25,
        spot_includes_vat=True,
        export_tax_reduction=0.60,
        export_grid_benefit=0.05,
        export_spot_uplift=0.0,
    )
    m = DeliveredCostModel(cfg)
    spot_incvat = 0.50
    expected = (0.50 / 1.25) + 0.60 + 0.05
    assert m.export_price(spot_incvat) == pytest.approx(expected, abs=1e-9)


def test_import_always_above_export_at_same_spot():
    m = DeliveredCostModel()
    for spot in (0.10, 0.50, 1.20):
        assert m.import_price(spot) > m.export_price(spot)


def test_from_dict_accepts_ore_keys():
    m = DeliveredCostModel.from_dict({"grid_transfer_ore": 30.0, "energy_tax_ore": 55.0})
    assert m.cfg.grid_transfer == pytest.approx(0.30)
    assert m.cfg.energy_tax == pytest.approx(0.55)


def test_from_dict_empty_is_default():
    assert DeliveredCostModel.from_dict(None).cfg == TariffConfig()


def test_invalid_vat_rejected():
    with pytest.raises(ValueError):
        TariffConfig(vat_rate=1.5)
