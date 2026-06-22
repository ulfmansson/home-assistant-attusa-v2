"""AppDaemon app: publish the full *delivered* electricity price as HA sensors.

Reads the Nordpool (SE3) hourly price sensor, runs each hour through the
:class:`DeliveredCostModel`, and publishes:

* ``sensor.energyopt_import_price``  — current delivered import cost (SEK/kWh)
* ``sensor.energyopt_export_price``  — current delivered export revenue (SEK/kWh)

with the full upcoming delivered curve in attributes (``raw_today`` style) so the
Energy Dashboard and the control apps can consume one consistent price source.

This app only *creates sensors* — it never commands a device — so it is safe to
run live (it ignores the dry_run flag).
"""

from __future__ import annotations

from datetime import datetime

from appdaemon.plugins.hass.hassapi import Hass  # provided by the AppDaemon add-on

from energyopt.lib.cost_model import DeliveredCostModel
from energyopt.lib.price_schedule import PriceSlot
from energyopt.lib.price_source import parse_price_sensor, upcoming


class PricePublisher(Hass):
    def initialize(self) -> None:
        self.price_sensor: str = self.args["price_sensor"]
        # Nord Pool get_prices_for_date returns SEK/MWh -> scale to SEK/kWh.
        self.price_scale: float = float(self.args.get("price_scale", 1.0))
        self.cost = DeliveredCostModel.from_dict(self.args.get("tariff"))
        self.import_entity = self.args.get("import_price_entity", "sensor.energyopt_import_price")
        self.export_entity = self.args.get("export_price_entity", "sensor.energyopt_export_price")

        self.listen_state(self._on_change, self.price_sensor, attribute="all")
        self.run_every(self._tick, "now+5", 5 * 60)  # refresh every 5 min as the hour rolls
        self.log(f"PricePublisher init; source={self.price_sensor}")
        self._update()

    # -- triggers ----------------------------------------------------------
    def _on_change(self, entity, attribute, old, new, **kwargs) -> None:
        self._update()

    def _tick(self, **kwargs) -> None:
        self._update()

    # -- core --------------------------------------------------------------
    def _update(self) -> None:
        attrs = self.get_state(self.price_sensor, attribute="all")
        raw = (attrs or {}).get("attributes", {})
        slots = parse_price_sensor(raw)
        if not slots:
            self.log(f"No hourly prices on {self.price_sensor}; is Nordpool set up?", level="WARNING")
            return

        if self.price_scale != 1.0:
            slots = [PriceSlot(start=s.start, price=s.price * self.price_scale, duration_h=s.duration_h)
                     for s in slots]

        now = self.get_now()  # tz-aware datetime
        future = upcoming(slots, now) or slots
        current = future[0]

        import_now = round(self.cost.import_price(current.price), 4)
        export_now = round(self.cost.export_price(current.price), 4)

        import_curve = [
            {"start": s.start.isoformat(), "price": round(self.cost.import_price(s.price), 4),
             "duration_h": s.duration_h}
            for s in future
        ]
        export_curve = [
            {"start": s.start.isoformat(), "price": round(self.cost.export_price(s.price), 4),
             "duration_h": s.duration_h}
            for s in future
        ]

        self.set_state(
            self.import_entity,
            state=import_now,
            attributes={
                "unit_of_measurement": "SEK/kWh",
                "friendly_name": "Delivered import price",
                "icon": "mdi:transmission-tower-import",
                "device_class": "monetary",
                "source": self.price_sensor,
                "raw_today": import_curve,
            },
        )
        self.set_state(
            self.export_entity,
            state=export_now,
            attributes={
                "unit_of_measurement": "SEK/kWh",
                "friendly_name": "Delivered export price",
                "icon": "mdi:transmission-tower-export",
                "device_class": "monetary",
                "source": self.price_sensor,
                "raw_today": export_curve,
            },
        )
        self.log(f"Prices updated: import={import_now} export={export_now} SEK/kWh ({len(future)}h)")

    # Fallback for AppDaemon versions where get_now() is unavailable.
    def get_now(self) -> datetime:  # type: ignore[override]
        try:
            return super().get_now()
        except Exception:
            return datetime.now().astimezone()
