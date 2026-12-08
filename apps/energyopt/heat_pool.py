"""AppDaemon apps: shift heat-pump hot water and pool loads to cheap/solar hours.

Three independently-toggleable apps share :class:`EnergyOptApp`:

* :class:`PoolPump`   — run the filter pump its required daily hours in the
  cheapest slots, at higher speed during solar surplus (HELTUN Quinto relays).
* :class:`HotWaterBoost` — trigger a Nibe hot-water boost in a cheap window.
* :class:`PoolHeat`   — allow pool heating only when below target temp AND the
  hour is cheap / solar (respects the existing temperature-off automation).

Every app defaults to ``dry_run: true`` (logs intended actions, commands nothing)
and honours a manual-override ``input_boolean`` kill switch. All device entity ids,
the pump speed→relay mapping, hour counts and thresholds come from ``apps.yaml`` —
nothing device-specific is hard-coded here.
"""

from __future__ import annotations

from datetime import datetime

from appdaemon.plugins.hass.hassapi import Hass

from energyopt.lib.ha import HAAdapter
from energyopt.lib.pool import pump_speed
from energyopt.lib.price_schedule import (
    PriceSlot,
    cheapest_for_duration,
    is_active_now,
)
from energyopt.lib.solar import is_surplus, surplus_w


class EnergyOptApp(Hass):
    """Shared base: price curve, solar surplus, override + dry-run, periodic recompute."""

    def initialize(self) -> None:
        self.dry_run: bool = bool(self.args.get("dry_run", True))
        self.ha = HAAdapter(self, dry_run=self.dry_run)
        self.price_entity: str = self.args.get("price_entity", "sensor.energyopt_import_price")
        self.pv_entity: str = self.args.get("pv_entity", "sensor.goodwe_pv_power")
        self.house_entity: str = self.args.get("house_entity", "sensor.goodwe_house_consumption")
        self.override_boolean: str | None = self.args.get("override_boolean")
        self.surplus_threshold_w: float = float(self.args.get("surplus_threshold_w", 1500))

        self.listen_state(lambda *a, **k: self.recompute(), self.price_entity)
        interval = int(self.args.get("interval_minutes", 5)) * 60
        self.run_every(lambda **k: self.recompute(), "now+10", interval)
        self.log(f"{self.__class__.__name__} init (dry_run={self.dry_run})")
        self.recompute()

    # -- shared helpers ----------------------------------------------------
    def disabled(self) -> bool:
        return bool(self.override_boolean) and self.ha.is_on(self.override_boolean)

    def price_curve(self) -> list[PriceSlot]:
        """Delivered-price curve from the published price sensor's raw_today attr."""
        rows = self.get_state(self.price_entity, attribute="raw_today") or []
        slots: list[PriceSlot] = []
        for r in rows:
            try:
                start = datetime.fromisoformat(r["start"])
                slots.append(PriceSlot(start=start, price=float(r["price"]),
                                       duration_h=float(r.get("duration_h", 1.0))))
            except (KeyError, ValueError, TypeError):
                continue
        return slots

    def solar_surplus_w(self) -> float:
        pv = self.ha.get_float(self.pv_entity, 0.0) or 0.0
        house = self.ha.get_float(self.house_entity, 0.0) or 0.0
        return surplus_w(pv, house)

    def now(self) -> datetime:
        try:
            return self.get_now()
        except Exception:
            return datetime.now().astimezone()

    def publish_status(self, status: str, blocked_price: bool, **attrs: object) -> None:
        """Expose a status entity so 'blocked due to price' is graphable in HA.

        status ∈ {running, blocked_price, satisfied, holding, override, no_price}.
        Always writes the sensor (even in dry_run) — it reports intent, not action.
        """
        key = getattr(self, "status_key", None)
        if not key:
            return
        self.set_state(
            f"sensor.energyopt_{key}_status",
            state=status,
            attributes={
                "friendly_name": f"Energy opt: {key} status",
                "blocked_price": blocked_price,
                "dry_run": self.dry_run,
                "icon": "mdi:cash-lock" if blocked_price else "mdi:cash-check",
                **attrs,
            },
        )

    # subclasses implement
    def recompute(self) -> None:  # pragma: no cover - app glue
        raise NotImplementedError


class PoolPump(EnergyOptApp):
    """Run the filter pump its required daily hours in the cheapest slots."""

    def initialize(self) -> None:
        self.required_hours: int = int(self.args.get("required_hours", 8))
        # speed -> relay switch entity, e.g. {"low": "switch.relay_switch_quinto_2", ...}
        self.speeds: dict = self.args.get("speeds", {})
        self.solar_speed: str = self.args.get("solar_speed", "high")
        self.default_speed: str = self.args.get("default_speed", "low")
        self.interlock: str | None = self.args.get("interlock_entity")  # switch.filter_pump
        self.chlorinator: str | None = self.args.get("chlorinator_entity")  # switch.production
        # While "Borta" (away) is on, hold the lowest speed (no solar boost).
        self.away_boolean: str | None = self.args.get("away_boolean", "input_boolean.away")
        self.status_key = "pool_pump"
        super().initialize()
        if self.away_boolean:
            self.listen_state(lambda *a, **k: self.recompute(), self.away_boolean)

    def recompute(self) -> None:
        if self.disabled():
            self.publish_status("override", False)
            return
        curve = self.price_curve()
        if not curve:
            self.publish_status("no_price", False)
            self.log("PoolPump: no price curve yet", level="WARNING")
            return

        scheduled = cheapest_for_duration(curve, self.required_hours)
        run_now = is_active_now(scheduled, self.now())
        surplus = is_surplus(
            self.ha.get_float(self.pv_entity, 0.0) or 0.0,
            self.ha.get_float(self.house_entity, 0.0) or 0.0,
            self.surplus_threshold_w,
        )
        away = self.ha.is_on(self.away_boolean) if self.away_boolean else False
        speed = pump_speed(surplus, self.default_speed, self.solar_speed, away)

        self.publish_status(
            "running" if run_now else "blocked_price",
            blocked_price=not run_now,
            speed=speed if run_now else None,
            away=away,
            scheduled_hours=[s.start.hour for s in scheduled],
        )
        self.log(
            f"PoolPump: run_now={run_now} surplus={surplus} away={away} -> "
            f"{'ON@' + speed if run_now else 'OFF'} "
            f"(scheduled {[s.start.hour for s in scheduled]})"
        )
        self._apply(run_now, speed)

    def _apply(self, run_now: bool, speed: str) -> None:
        if self.interlock:
            (self.ha.turn_on if run_now else self.ha.turn_off)(self.interlock)
        for name, entity in self.speeds.items():
            want_on = run_now and name == speed
            (self.ha.turn_on if want_on else self.ha.turn_off)(entity)
        if self.chlorinator:  # chlorinate only while circulating
            (self.ha.turn_on if run_now else self.ha.turn_off)(self.chlorinator)


class HotWaterBoost(EnergyOptApp):
    """Trigger a Nibe hot-water boost during the cheapest window of the day."""

    def initialize(self) -> None:
        self.boost_select: str = self.args["boost_select"]  # select.ulf_mansson_hot_water_boost
        self.boost_option: str = self.args.get("boost_option", "on")
        self.idle_option: str = self.args.get("idle_option", "off")
        self.boost_hours: int = int(self.args.get("boost_hours", 1))
        # While away ("borta") there is no demand — never boost hot water.
        self.away_boolean: str | None = self.args.get("away_boolean")
        self.status_key = "hot_water"
        super().initialize()

    def recompute(self) -> None:
        if self.disabled():
            self.publish_status("override", False)
            return
        if self.away_boolean and self.ha.is_on(self.away_boolean):
            self.publish_status("away", blocked_price=False)
            self.log(f"HotWaterBoost: away -> no boost {self.boost_select}={self.idle_option}")
            self.ha.select_option(self.boost_select, self.idle_option)
            return
        curve = self.price_curve()
        if not curve:
            self.publish_status("no_price", False)
            return
        scheduled = cheapest_for_duration(curve, self.boost_hours)
        active = is_active_now(scheduled, self.now())
        option = self.boost_option if active else self.idle_option
        self.publish_status("running" if active else "blocked_price", blocked_price=not active)
        self.log(f"HotWaterBoost: {'BOOST' if active else 'idle'} -> {self.boost_select}={option}")
        self.ha.select_option(self.boost_select, option)


class PoolHeat(EnergyOptApp):
    """Heat the pool only when below the Nibe start temp AND price is under the cap.

    Temperature band comes from the heat pump itself: start (min) / stop (max)
    setpoints. Heating is allowed when the **current delivered import price** is at
    or below the configured cap (``input_number.max_price_electricity``, öre/kWh) —
    or whenever there is solar surplus (free energy), regardless of price.
    """

    def initialize(self) -> None:
        self.heat_switch: str = self.args["heat_switch"]  # switch.ulf_mansson_pool_activated
        self.temp_entity: str = self.args["temp_entity"]  # sensor.ulf_mansson_pool_temperature
        # Nibe pool setpoints: heat below `min`, stop above `max`
        self.min_temp_entity: str = self.args.get("min_temp_entity", "number.ulf_mansson_start_temp")
        self.max_temp_entity: str = self.args.get("max_temp_entity", "number.ulf_mansson_stop_temperature")
        self.min_temp_fallback: float = float(self.args.get("min_temp", 28.0))
        self.max_temp_fallback: float = float(self.args.get("max_temp", 30.0))
        # price cap: an input_number in öre/kWh -> SEK/kWh via max_price_scale
        self.max_price_entity: str = self.args.get("max_price_entity", "input_number.max_price_electricity")
        self.max_price_scale: float = float(self.args.get("max_price_scale", 0.01))
        self.status_key = "pool_heat"
        super().initialize()

    def recompute(self) -> None:
        if self.disabled():
            self.publish_status("override", False)
            return
        temp = self.ha.get_float(self.temp_entity)
        if temp is None:
            self.publish_status("no_price", False)
            return

        min_temp = self.ha.get_float(self.min_temp_entity, self.min_temp_fallback) or self.min_temp_fallback
        max_temp = self.ha.get_float(self.max_temp_entity, self.max_temp_fallback) or self.max_temp_fallback
        price = self.ha.get_float(self.price_entity)  # current delivered import SEK/kWh
        cap_raw = self.ha.get_float(self.max_price_entity)
        cap = cap_raw * self.max_price_scale if cap_raw is not None else None
        surplus = is_surplus(
            self.ha.get_float(self.pv_entity, 0.0) or 0.0,
            self.ha.get_float(self.house_entity, 0.0) or 0.0,
            self.surplus_threshold_w,
        )
        price_ok = surplus or (price is not None and cap is not None and price <= cap)

        if temp >= max_temp:
            want, status, blocked = False, "satisfied", False
        elif temp <= min_temp:
            want, status, blocked = (True, "running", False) if price_ok else (False, "blocked_price", True)
        else:  # dead-band between start and stop — hold, but yield if price too high
            holding = self.ha.is_on(self.heat_switch)
            if holding and not price_ok:
                want, status, blocked = False, "blocked_price", True
            else:
                want = holding
                status, blocked = ("running" if want else "holding"), False

        self.publish_status(
            status, blocked, temp=temp, min_temp=min_temp, max_temp=max_temp,
            price=price, cap=cap, surplus=surplus,
        )
        self.log(
            f"PoolHeat: temp={temp} [{min_temp},{max_temp}] price={price} cap={cap} "
            f"surplus={surplus} -> {'ON' if want else 'OFF'} ({status})"
        )
        (self.ha.turn_on if want else self.ha.turn_off)(self.heat_switch)
