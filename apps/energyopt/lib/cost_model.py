"""Full delivered electricity cost model (Sweden, Tibber + E.ON, Rönnebrödsvägen 113).

The Tibber price sensor (``sensor.ronnebrodsvagen_113_electricity_price``) reports
the *energy* part of the price. In the common Swedish Tibber setup that number is:

    Nordpool spot + Tibber surcharge, INCLUDING VAT, EXCLUDING energy tax and grid fee.

The true *delivered* cost a kWh actually costs you (or earns you, when exporting) is:

    import = energy + energy_tax + grid_transfer        (+ VAT on the tax/grid parts)
    export = spot(excl VAT) + tax_reduction + grid_benefit

All component values live in :class:`TariffConfig` and are overridden from
``apps.yaml`` so they can be corrected without touching code. Defaults below are
2026 ballpark figures for E.ON Energidistribution and MUST be confirmed by the user
before the numbers are trusted (see plan: "Research & confirm E.ON full-cost figures").

Everything is in **SEK/kWh** unless a name says otherwise.
"""

from __future__ import annotations

from dataclasses import dataclass

ORE = 0.01  # 1 öre = 0.01 SEK, for readable defaults


@dataclass(frozen=True)
class TariffConfig:
    # --- grid (E.ON Energidistribution), excl VAT ---
    grid_transfer: float = 26.45 * ORE  # överföringsavgift, öre/kWh -> SEK  (CONFIRM 2026)

    # --- energy tax (energiskatt), excl VAT ---
    energy_tax: float = 54.90 * ORE  # öre/kWh -> SEK  (CONFIRM 2026)

    # --- VAT (moms) ---
    vat_rate: float = 0.25

    # --- what the Tibber spot price already includes ---
    spot_includes_vat: bool = True
    spot_includes_energy_tax: bool = False
    spot_includes_grid: bool = False

    # --- export / micro-production compensation (what you RECEIVE) ---
    export_tax_reduction: float = 60.0 * ORE  # skattereduktion, 60 öre/kWh (within 30000 kWh/yr cap)
    export_grid_benefit: float = 5.0 * ORE  # nätnytta from E.ON (CONFIRM)
    export_spot_uplift: float = 0.0  # any extra öre Tibber adds on top of spot

    def __post_init__(self) -> None:
        if not 0 <= self.vat_rate < 1:
            raise ValueError(f"vat_rate out of range: {self.vat_rate}")


class DeliveredCostModel:
    """Convert a raw Tibber spot price into the full delivered import/export price."""

    def __init__(self, config: TariffConfig | None = None) -> None:
        self.cfg = config or TariffConfig()

    # -- helpers -----------------------------------------------------------
    def _spot_excl_vat(self, spot: float) -> float:
        c = self.cfg
        return spot / (1 + c.vat_rate) if c.spot_includes_vat else spot

    def _spot_incl_vat(self, spot: float) -> float:
        c = self.cfg
        return spot if c.spot_includes_vat else spot * (1 + c.vat_rate)

    # -- public API --------------------------------------------------------
    def import_price(self, spot: float) -> float:
        """Total cost per kWh consumed from the grid, incl. VAT (SEK/kWh)."""
        c = self.cfg
        energy_incvat = self._spot_incl_vat(spot)

        adders_exvat = 0.0
        if not c.spot_includes_energy_tax:
            adders_exvat += c.energy_tax
        if not c.spot_includes_grid:
            adders_exvat += c.grid_transfer

        return energy_incvat + adders_exvat * (1 + c.vat_rate)

    def export_price(self, spot: float) -> float:
        """Total revenue per kWh exported to the grid (SEK/kWh).

        Microproducers are not charged VAT on what they sell and receive the
        spot price plus the 60 öre tax reduction and the grid-benefit payment.
        """
        c = self.cfg
        spot_exvat = self._spot_excl_vat(spot)
        return spot_exvat + c.export_spot_uplift + c.export_tax_reduction + c.export_grid_benefit

    def import_prices(self, spots: list[float]) -> list[float]:
        return [self.import_price(s) for s in spots]

    @classmethod
    def from_dict(cls, data: dict | None) -> "DeliveredCostModel":
        """Build from an ``apps.yaml`` mapping (öre values accepted via *_ore keys)."""
        if not data:
            return cls()
        kwargs: dict = {}
        for field in (
            "grid_transfer",
            "energy_tax",
            "vat_rate",
            "spot_includes_vat",
            "spot_includes_energy_tax",
            "spot_includes_grid",
            "export_tax_reduction",
            "export_grid_benefit",
            "export_spot_uplift",
        ):
            if field in data:
                kwargs[field] = data[field]
            elif f"{field}_ore" in data:  # allow öre/kWh in config for readability
                kwargs[field] = float(data[f"{field}_ore"]) * ORE
        return cls(TariffConfig(**kwargs))
