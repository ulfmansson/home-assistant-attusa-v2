"""Thin Home Assistant adapter used by the AppDaemon apps.

Wraps an AppDaemon ``Hass`` instance (duck-typed: anything exposing
``get_state``/``call_service``/``log``) and adds:

* safe float parsing of entity states (handles ``unknown``/``unavailable``),
* a ``dry_run`` guard so an app can compute and *log* its intended actions
  without actually commanding any device — the safe default for rollout.

No AppDaemon import here, so it stays unit-testable with a fake backend.
"""

from __future__ import annotations

from typing import Any

UNAVAILABLE = {None, "", "unknown", "unavailable", "none", "None"}


class HAAdapter:
    def __init__(self, app: Any, dry_run: bool = True) -> None:
        self.app = app
        self.dry_run = dry_run

    # -- reads -------------------------------------------------------------
    def get_state(self, entity_id: str, **kwargs: Any) -> Any:
        return self.app.get_state(entity_id, **kwargs)

    def get_float(self, entity_id: str, default: float | None = None) -> float | None:
        raw = self.app.get_state(entity_id)
        if isinstance(raw, str) and raw.strip() in UNAVAILABLE:
            return default
        if raw in UNAVAILABLE:
            return default
        try:
            return float(raw)
        except (TypeError, ValueError):
            return default

    def is_on(self, entity_id: str) -> bool:
        return str(self.app.get_state(entity_id)).lower() == "on"

    # -- writes (dry-run aware) -------------------------------------------
    def _log(self, msg: str) -> None:
        # AppDaemon's Hass.log; fall back to print for the fake backend.
        log = getattr(self.app, "log", None)
        (log or print)(msg)

    def call_service(self, service: str, **data: Any) -> None:
        if self.dry_run:
            self._log(f"[dry_run] call_service {service} {data}")
            return
        self.app.call_service(service, **data)

    def turn_on(self, entity_id: str, **data: Any) -> None:
        self.call_service("homeassistant/turn_on", entity_id=entity_id, **data)

    def turn_off(self, entity_id: str, **data: Any) -> None:
        self.call_service("homeassistant/turn_off", entity_id=entity_id, **data)

    def select_option(self, entity_id: str, option: str) -> None:
        self.call_service("select/select_option", entity_id=entity_id, option=option)

    def set_number(self, entity_id: str, value: float) -> None:
        self.call_service("number/set_value", entity_id=entity_id, value=value)

    def set_temperature(self, entity_id: str, value: float) -> None:
        self.call_service("climate/set_temperature", entity_id=entity_id, temperature=value)

    def set_hvac_mode(self, entity_id: str, mode: str) -> None:
        self.call_service("climate/set_hvac_mode", entity_id=entity_id, hvac_mode=mode)
