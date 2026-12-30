# EcoFlow STREAM Control

Modes for an EcoFlow STREAM home battery in Home Assistant: charge, follow the house, discharge to the grid, charge on solar surplus, zero on the meter, and trading on dynamic prices.

Nederlands: [README.nl.md](README.nl.md)

> Early version. The official EcoFlow integration is still young, so what it lets you do with a STREAM is limited for now. That is why we are releasing this. Some of these functions may find their way into the official integration later. What this gives you either way: more charging strategies and a good-looking dashboard.

![The dashboard: controls, live values, totals and the price plan for today](docs/dashboard.png)

## How it works

This integration does not talk to the battery. It sits on top of the [official EcoFlow integration](https://github.com/EcoFlow-oasis-official/ha-EcoFlow-official) (Modbus TCP) and writes to four of its entities: control point, battery target power, and the charge and discharge power limits. The STREAM serves one Modbus client at a time, so a second connection is not an option.

Every 30 seconds, and whenever you change a setting or a new price quarter starts, it works out what the battery should do and writes only the values that have to change.

## Requirements

- Home Assistant 2025.1 or newer.
- The official EcoFlow integration, **version 1.3.1 or newer**, with your STREAM added. Version 1.3.0 cannot add a STREAM. Version 1.3.2 or newer is recommended: according to EcoFlow's Modbus guide the battery stops a running command when it gets no heartbeat for 60 seconds, and 1.3.2 is the first version that sends one. EcoFlow STREAM Control works with 1.3.2 from version 0.1.2.
- For the dynamic modes: a price sensor that lists its prices in an attribute (see below).
- For the price charts on the dashboard: [apexcharts-card](https://github.com/RomRider/apexcharts-card).

## Installation

1. HACS > three dots > Custom repositories > add `https://github.com/DannyOosterveer/ecoflow-stream-control` as type Integration.
2. Install EcoFlow STREAM Control and restart Home Assistant.
3. Settings > Devices & services > Add integration > EcoFlow STREAM Control.
4. Choose your STREAM system. The entities are found by their Modbus register, so their names and your language do not matter. If no system is recognised you can pick the entities yourself.
5. Optionally choose a price sensor.
6. Pick a mode and switch on **Control active**. Until you do, nothing is written to the battery.

## Entities

The entity ids are fixed, in every language.

| Entity | What it does |
|---|---|
| `switch.ecoflow_stream_control_enabled` | Off: the battery keeps its last instruction and nothing more is written. Off after installation. |
| `select.ecoflow_stream_control_mode` | The mode. |
| `number.ecoflow_stream_control_charge_power` | Charge power, and the maximum when charging on surplus. |
| `number.ecoflow_stream_control_discharge_power` | Discharge power for discharging to the grid. |
| `number.ecoflow_stream_control_house_limit` | Maximum discharge power when following the house. 0 is no limit. |
| `number.ecoflow_stream_control_cheap_quarters` | Number of cheapest quarters per day. |
| `number.ecoflow_stream_control_expensive_quarters` | Number of most expensive quarters per day. |
| `sensor.ecoflow_stream_control_active_step` | What the battery is told to do right now. |
| `sensor.ecoflow_stream_control_target_power` | The target power that was decided on (+ charge, - discharge). |
| `sensor.ecoflow_stream_control_schedule` | Whether this quarter is normal, cheap or expensive. Attributes: `price`, `next_cheap`, `next_expensive`, `today`, `tomorrow`. |
| `binary_sensor.ecoflow_stream_control_cheap_period` | On in a cheap quarter. |
| `binary_sensor.ecoflow_stream_control_expensive_period` | On in an expensive quarter. |

## Modes

| Mode | Behaviour |
|---|---|
| EcoFlow itself | Hands control back to the EcoFlow app. |
| Idle | The battery does nothing. |
| Charge | Charges at the charge power. |
| Discharge (follow house) | Covers the home consumption without exporting. |
| Discharge to grid | Discharges at the discharge power and exports the surplus. |
| Charge on solar surplus | Charges only what would otherwise be exported. |
| Smart (zero on the meter) | Charges on surplus, otherwise covers the house. |
| Dynamic trading | Charge in cheap quarters, discharge to the grid in expensive ones, otherwise idle. |
| Dynamic trading + follow house | The same, but cover the house outside those quarters. |
| Dynamic + follow house | Charge in cheap quarters, otherwise cover the house. |
| Dynamic + house in expensive hours | Charge in cheap quarters, cover the house only in expensive quarters. |
| Dynamic + charge on solar surplus | Charge in cheap quarters, cover the house in expensive quarters, and in between charge on the solar surplus instead of exporting it. |

## Price plan

The cheapest N quarters per day are marked cheap and, from what is left, the most expensive N are marked expensive. The ranking runs over all known prices at once, so once tomorrow's prices are in, a cheap-looking late evening has to compete with the night after midnight and charging waits for the truly cheapest quarters. Hourly prices are split into four quarters.

The price sensor has to carry its prices in an attribute as a list of entries with a start time (`start`, `from`, `time`, `datetime`, `t`) and a price (`value`, `price`, `total_price_eur_kwh`, `electricity_price`). That covers the Nord Pool custom integration (`raw_today`, `raw_tomorrow`), ENTSO-e, Frank Energie, Frank Quarter Prices, Zonneplan and epexprijzen.nl. For Zonneplan pick `sensor.zonneplan_current_electricity_tariff`; its prices are in ten-millionths of a euro per kWh, which only affects the displayed price, not the ranking. Frank Quarter Prices keeps today and tomorrow in two sensors; pick `sensor.frank_prices_today`, which means tomorrow's quarters are planned from midnight. The Nord Pool integration that ships with Home Assistant has no such attribute and does not work directly.

## Dashboard

`dashboards/dashboard.en.yaml` and `dashboards/dashboard.nl.yaml` hold one view. Create a dashboard, open the raw configuration editor and paste the file. The entities of the official integration get their id from the Home Assistant language at the time they were created; pick the file that matches, or change the ids.

## What to know about the STREAM

Measured on a STREAM AC 5000, unless noted otherwise:

- Idle sets both the charge and the discharge power limit to 0. EcoFlow confirmed that this means "do nothing". With discharging blocked, a load on the AC output should be supplied from the grid. Measured on a STREAM AC 5000 (firmware 1.1.7.34): in Idle the battery stayed within 2 W during both export (~1400 W) and import (~2100 W) on the meter. The earlier Idle, the inverter control point at 0 W, was reported to feed a load on the AC output from the battery; that AC-output case has not been measured with the new Idle yet.
- On the battery control point, any negative target power, however small, means "cover the house": the battery discharges at least that much and more when the house asks for more, and does nothing when the meter shows export. Following the house is therefore a target of -1 W. A battery target of 0 W is not idle: with export on the meter the battery charges at full power.
- Export is capped by the grid feed-in limit in the EcoFlow app.
- A limit written as 0 blocks charging or discharging. Outside Idle the integration never leaves a limit at 0; "no limit" is the device maximum.
- Other batteries or solar behind the same meter count as export. Charge on solar surplus and Smart cannot tell them apart from surplus on the STREAM itself.
- The battery is slow: about 8 s before it reacts and 15 to 20 s to reach the target. Zero on the meter is therefore approximate.
- The house limit lowers the discharge power limit of the STREAM, and Idle sets both limits to 0. Switching **Control active** off puts both back at the device maximum; target power and control point are left as they are.

## License

MIT. Not affiliated with EcoFlow.
