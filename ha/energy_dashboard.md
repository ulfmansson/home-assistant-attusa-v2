# Energy Dashboard setup — Rönnebrödsvägen 113

The HA Energy Dashboard is **not configured** yet (`.storage/energy` absent). Set it
up via the UI (**Settings → Dashboards → Energy**) — that's safer than hand-editing
`.storage/energy`. Map it as below.

## Prerequisites
1. Install the **Nordpool** integration (HACS), price area **SE3**, currency SEK.
   Note its sensor id and set `price_sensor:` in `apps/apps.yaml`.
2. Deploy & start the AppDaemon apps so `sensor.energyopt_import_price` /
   `sensor.energyopt_export_price` exist (delivered cost incl. transfer + tax + VAT).
3. Enable packages + add `ha/packages/energy_cost.yaml` (utility meters, overrides).

## Grid
- **Grid consumption:** `sensor.goodwe_meter_total_energy_import`
  - Cost → *Use an entity with current price* → `sensor.energyopt_import_price`
- **Return to grid:** `sensor.goodwe_meter_total_energy_export`
  - Compensation → *Use an entity with current price* → `sensor.energyopt_export_price`

## Solar
- **Solar production:** `sensor.goodwe_total_pv_generation`

## Battery (monitor only — arbitrage out of scope)
- **Energy going in to the battery:** `sensor.goodwe_total_battery_charge`
- **Energy coming out of the battery:** `sensor.goodwe_total_battery_discharge`

## Individual devices (kWh, total_increasing)
Add the ones that matter for cost visibility:
- Pool pump → `sensor.pool_pump_energy` (from the integration sensor in the package)
- Heat pump → *(myUplink kWh sensor if available — verify; otherwise add an
  `integration` sensor over its power)*
- EV charger "Attusa" → *(Tibber-controlled; add its kWh sensor if exposed)*
- Shelly plugs → `sensor.shellyplugsg3_*_total_energy`, `sensor.shellyplug_s_*_energy`
- Z-Wave sockets → `sensor.socket_and_energy_meter_electric_consumption_kwh`, etc.

## Verify
After a day, the dashboard's grid cost should track within a few % of Tibber's own
`sensor.tibber_pulse_ronnebrodsvagen_113_accumulated_cost`. If it diverges, revisit
the tariff figures in `apps/apps.yaml` (`_tariff` anchor).
