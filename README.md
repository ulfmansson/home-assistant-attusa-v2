# home-assistant-attusa-v2 — Energy-cost optimizer

AppDaemon-based Python control system that lowers the electricity cost at
**Rönnebrödsvägen 113** (Lerum, SE) by shifting flexible loads to the cheapest
hours on a **full delivered-cost** basis (Tibber spot + E.ON transfer + energy
tax + VAT − export compensation) and onto free solar surplus.

> Full design & rationale: [plan](.claude/plans/) / see commit history.
> Battery arbitrage is **out of scope** (hardware not working).

## What it controls
| Lever | Devices | Key entities |
|-------|---------|--------------|
| EV charging | Easee "Attusa" (`EH163949`), Fiat 500e, Kia EV6 | *Easee integration (to add)*, `sensor.ev6_state_of_charge`, `sensor.500e_state_of_charge` |
| Heat pump / hot water | Nibe via myUplink | `select.ulf_mansson_op_mode`, `select.ulf_mansson_hot_water_boost`, `number.ulf_mansson_offset` |
| Away ("borta") heating | Nibe room setpoints + Uponor zones + Shelly BLU TRVs | `input_boolean.away`, `number.ulf_mansson_set_point_value_heating[_2]`, `climate.*` (Uponor), `climate.shellyblutrv_*` |
| Pool heating | Nibe + relay | `switch.ulf_mansson_pool_activated`, `switch.smart_implant_6`, `sensor.ulf_mansson_pool_temperature` |
| Pool filter pump | HELTUN "Poolpump" Quinto (speed) + iAquaLink | `switch.relay_switch_quinto_2..5`, `switch.filter_pump`, `switch.production` |
| Cost visibility | GoodWe, Tibber, all metered plugs | Energy Dashboard + `utility_meter` + cost sensors |

## Layout
```
apps/energyopt/lib/   pure-Python, unit-tested (no HA): cost_model, price_schedule,
                      price_source, solar, ha (AppDaemon adapter w/ dry-run guard)
apps/energyopt/       ev_charging.py, heat_pool.py, away_heat.py (AppDaemon apps — thin adapters)
apps/apps.yaml        AppDaemon app registry + per-app config (entities, tariff, limits)
apps/tests/           pytest suite for the library
ha/packages/          energy_cost.yaml — utility_meter + cost template sensors
ha/energy_dashboard.md  Energy Dashboard (.storage/energy) mapping
```

## Develop & test (local, no HA needed)
```bash
python3 -m venv .venv
.venv/bin/pip install --trusted-host pypi.org --trusted-host files.pythonhosted.org pytest pyyaml
.venv/bin/python -m pytest      # all logic is offline-testable
```

## Deploy to the Pi
AppDaemon apps live in `/addon_configs/a0d7b954_appdaemon/apps/` (root-owned;
write with `sudo` over SSH). Every actuating app starts in **`dry_run: true`** —
it logs intended actions without commanding any device. Flip per-app to live only
after reviewing the logs. A manual-override `input_boolean` per app acts as a kill
switch.

## Safety model
1. `dry_run` default → observe in AppDaemon logs for 24–48 h.
2. Comfort guardrails (min pool temp, hot-water/legionella floor, away mode).
   - **Away heating band:** while `input_boolean.away` ("Borta") is on, hold a
     floor of 13 °C (never below) and bank heat up to 17 °C only in the cheapest
     hours / on solar surplus, capped by `input_number.max_price_electricity`
     (compared against the raw Nord Pool **spot** price, no tax/grid/VAT).
     Pre-away setpoints are snapshotted and restored on return. Drives Nibe
     (room setpoints), Uponor zones and Shelly TRVs — all via `apps.yaml`.
     The per-room low-temperature alarm automations still watch the house.
3. Don't fight existing controllers: disable Tibber smart-charging on the Easee
   charger; coexist with Nibe "Smart Price Adaption".

## Status / open items
- ✅ Core library + tests.
- ⏳ Tariff figures (E.ON transfer, energy tax, export comp) — **confirm before trusting cost numbers**.
- ⏳ Hourly price feed — Nordpool SE3 integration *or* Tibber personal API token.
- ⏳ Easee integration + credentials (for EV control).
- ⏳ AppDaemon apps, HA energy package, dashboard, deploy.
