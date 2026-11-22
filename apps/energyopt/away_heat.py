"""AppDaemon app: cost-optimised space heating while the house is empty ("borta").

When ``input_boolean.away`` ("Borta") is on, the house only needs to stay inside a
loose comfort band — a floor it must never drop below (default 13 °C) and a ceiling
we heat up to only to bank cheap/free energy (default 17 °C). The app drives *all
three* heat subsystems to one band setpoint:

* **Nibe** heat pump — the room-sensor setpoints of both climate systems
  (``number.ulf_mansson_set_point_value_heating`` / ``…_2``); room-sensor control is
  enabled on this installation, so the pump regulates supply temp to hit them.
* **Uponor** Smatrix floor-heating zones — ``climate.*`` ``set_temperature``.
* **Shelly** BLU TRV radiators — ``climate.shellyblutrv_*`` ``set_temperature``.

Strategy (see :mod:`energyopt.lib.comfort`): hold the floor by default and raise to
the ceiling only during the day's cheapest hours (``cheapest_for_duration``) or on
solar surplus — never above the floor when the current delivered price exceeds the
``price_cap`` ceiling (reuses ``input_number.max_price_electricity``). This shifts
the unavoidable heating into cheap/free windows and coasts on thermal mass.

On the away→home transition the pre-away setpoints are restored from a snapshot taken
when away turned on (persisted in the status sensor's attributes so it survives an
AppDaemon reload). Defaults to ``dry_run: true`` and honours an override kill switch,
exactly like the other optimizer apps.
"""

from __future__ import annotations

from energyopt.heat_pool import EnergyOptApp
from energyopt.lib.comfort import should_warm, target_setpoint
from energyopt.lib.price_schedule import cheapest_for_duration, is_active_now
from energyopt.lib.solar import is_surplus


class AwayHeat(EnergyOptApp):
    """Drive Nibe + Uponor + Shelly to a cost-optimised band while away."""

    def initialize(self) -> None:
        self.away_boolean: str = self.args.get("away_boolean", "input_boolean.away")
        self.floor_setpoint: float = float(self.args.get("floor_setpoint", 13.0))
        self.ceiling_setpoint: float = float(self.args.get("ceiling_setpoint", 17.0))
        self.warm_hours: float = float(self.args.get("warm_hours", 6))
        # Absolute price ceiling: an input_number in öre/kWh -> SEK/kWh via scale.
        self.max_price_entity: str | None = self.args.get(
            "max_price_entity", "input_number.max_price_electricity"
        )
        self.max_price_scale: float = float(self.args.get("max_price_scale", 0.01))
        # Price the ceiling is compared against: the raw Nord Pool SPOT price
        # (no energy tax / grid fee / VAT), so a cap set in "spot öre/kWh" means
        # what the user expects. The cheapest-hours ranking still uses the
        # delivered curve on price_entity (same ordering, so it's unaffected).
        self.cap_price_entity: str = self.args.get(
            "cap_price_entity", "sensor.nord_pool_se3_current_price"
        )
        # Nibe room setpoints (number.*) and Uponor/Shelly thermostats (climate.*).
        self.nibe_setpoints: list[str] = list(self.args.get("nibe_setpoints", []))
        self.climate_targets: list[str] = list(self.args.get("climate_targets", []))
        self.status_key = "away_heat"

        self._snapshot: dict[str, float] = {}
        self._applied_target: float | None = None

        super().initialize()  # sets up price listener + periodic recompute, calls recompute()

        # React immediately to the away toggle (edge-capture the snapshot).
        self.listen_state(self._on_away_change, self.away_boolean)
        self._recover_snapshot()

    # -- target entities ---------------------------------------------------
    def _all_targets(self) -> list[str]:
        return self.nibe_setpoints + self.climate_targets

    def _read_setpoint(self, entity: str) -> float | None:
        if entity.startswith("number."):
            return self.ha.get_float(entity)
        if entity.startswith("climate."):
            try:
                return float(self.get_state(entity, attribute="temperature"))
            except (TypeError, ValueError):
                return None
        return None

    def _write_setpoint(self, entity: str, value: float) -> None:
        if entity.startswith("number."):
            self.ha.set_number(entity, value)
        elif entity.startswith("climate."):
            self.ha.set_hvac_mode(entity, "heat")  # ensure a zone that was off resumes
            self.ha.set_temperature(entity, value)

    # -- snapshot / restore ------------------------------------------------
    def _capture_snapshot(self) -> None:
        """Remember each target's current setpoint so we can restore it on return."""
        snap: dict[str, float] = {}
        for entity in self._all_targets():
            value = self._read_setpoint(entity)
            if value is not None:
                snap[entity] = value
        if snap:
            self._snapshot = snap
            self.log(f"AwayHeat: captured pre-away snapshot {snap}")

    def _recover_snapshot(self) -> None:
        """Re-read a persisted snapshot after an AppDaemon reload (if still away)."""
        if self._snapshot or not self.ha.is_on(self.away_boolean):
            return
        st = self.get_state(f"sensor.energyopt_{self.status_key}_status", attribute="all")
        snap = (st or {}).get("attributes", {}).get("snapshot") if st else None
        if isinstance(snap, dict) and snap:
            try:
                self._snapshot = {k: float(v) for k, v in snap.items()}
                self.log(f"AwayHeat: recovered snapshot from status sensor {self._snapshot}")
            except (TypeError, ValueError):
                pass

    def _restore_snapshot(self) -> None:
        if not self._snapshot:
            return
        for entity, value in self._snapshot.items():
            self._write_setpoint(entity, value)
        self.log(f"AwayHeat: restored pre-away setpoints {self._snapshot}")
        self._snapshot = {}
        self._applied_target = None

    # -- triggers ----------------------------------------------------------
    def _on_away_change(self, entity, attribute, old, new, **kwargs) -> None:
        if str(new).lower() == "on" and str(old).lower() != "on":
            self._capture_snapshot()  # capture BEFORE we lower anything
        self.recompute()

    # -- core --------------------------------------------------------------
    def recompute(self) -> None:
        if self.disabled():
            self.publish_status("override", False)
            return

        if not self.ha.is_on(self.away_boolean):
            self._restore_snapshot()
            self.publish_status("home", False)
            return

        # Away: make sure we have a snapshot (edge may have been missed on reload).
        if not self._snapshot:
            self._capture_snapshot()

        curve = self.price_curve()
        price = self.ha.get_float(self.price_entity)          # delivered, for display
        spot = self.ha.get_float(self.cap_price_entity)       # raw spot, for the cap veto
        cap_raw = self.ha.get_float(self.max_price_entity) if self.max_price_entity else None
        cap = cap_raw * self.max_price_scale if cap_raw is not None else None
        surplus = is_surplus(
            self.ha.get_float(self.pv_entity, 0.0) or 0.0,
            self.ha.get_float(self.house_entity, 0.0) or 0.0,
            self.surplus_threshold_w,
        )

        scheduled_hours: list[int] = []
        scheduled_active = False
        if curve:
            scheduled = cheapest_for_duration(curve, self.warm_hours)
            scheduled_hours = [s.start.hour for s in scheduled]
            scheduled_active = is_active_now(scheduled, self.now())

        warm = should_warm(scheduled_active, surplus, spot, cap)
        target = target_setpoint(self.floor_setpoint, self.ceiling_setpoint, warm)

        if not curve and not surplus:
            status = "no_price"  # no price signal -> safe floor, still command it
        else:
            status = "away_warm" if warm else "away_floor"

        self.publish_status(
            status,
            blocked_price=(status == "away_floor"),
            target=target,
            warm=warm,
            price=price,
            spot=spot,
            cap=cap,
            surplus=surplus,
            floor=self.floor_setpoint,
            ceiling=self.ceiling_setpoint,
            scheduled_hours=scheduled_hours,
            snapshot=self._snapshot,
        )
        self.log(
            f"AwayHeat: away=on warm={warm} target={target} spot={spot} cap={cap} "
            f"delivered={price} surplus={surplus} scheduled={scheduled_hours} ({status})"
        )
        self._apply(target)

    def _apply(self, target: float) -> None:
        if target == self._applied_target:
            return  # setpoint unchanged — avoid spamming service calls
        for entity in self._all_targets():
            self._write_setpoint(entity, target)
        self._applied_target = target
