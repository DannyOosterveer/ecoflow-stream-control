"""Build dashboards/dashboard.<language>.yaml.

The entities of this integration have fixed ids. The entities of the official
EcoFlow integration get their id from the Home Assistant language at the time
they were created, so there is one dashboard per language.

Run: python3 tools/build_dashboards.py
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEVICE = "EcoFLow STREAM System"  # device name used by the official integration

# key: (platform, {language: entity name in the official integration})
OFFICIAL = {
    "soc": ("sensor", {"nl": "S2. Systeem SOC", "en": "S2. System SOC"}),
    "battery_power": ("sensor", {"nl": "S2. Systeembatterijvermogen", "en": "S2. System battery power"}),
    "grid_power": ("sensor", {"nl": "S2. Systeemnetvermogen", "en": "S2. System grid power"}),
    "load_power": ("sensor", {"nl": "S2. Systeemverbruiksvermogen", "en": "S2. System consumption power"}),
    "pv_power": ("sensor", {"nl": "S2. Systeem-PV-vermogen", "en": "S2. System PV power"}),
    "charged": ("sensor", {"nl": "S4. Batterij laadenergie (totaal)", "en": "S4. Battery charge energy (total)"}),
    "discharged": ("sensor", {"nl": "S4. Batterij ontlaadenergie (totaal)", "en": "S4. Battery discharge energy (total)"}),
    "solar": ("sensor", {"nl": "S4. Zonne-energie (totaal)", "en": "S4. Solar energy (total)"}),
    "imported": ("sensor", {"nl": "S4. Net importenergie (totaal)", "en": "S4. Grid import energy (total)"}),
    "exported": ("sensor", {"nl": "S4. Net exportenergie (totaal)", "en": "S4. Grid export energy (total)"}),
    "consumed": ("sensor", {"nl": "S4. Huisverbruik (totaal)", "en": "S4. Home consumption (total)"}),
    "backup": ("number", {"nl": "S3. Backup reservepercentage", "en": "S3. Backup reserve ratio"}),
    "soc_min": ("number", {"nl": "S3. SOC ondergrens", "en": "S3. SOC lower limit"}),
    "soc_max": ("number", {"nl": "S3. SOC bovengrens", "en": "S3. SOC upper limit"}),
    "control_point": ("select", {"nl": "S3. Regelpunt", "en": "S3. Control point"}),
    "target": ("number", {"nl": "S3. Batterij doelvermogen", "en": "S3. Battery target power"}),
    "discharge_limit": ("number", {"nl": "S3. Batterij ontlaadvermogenlimiet", "en": "S3. Battery discharge power limit"}),
    "charge_limit": ("number", {"nl": "S3. Batterij laadvermogenlimiet", "en": "S3. Battery charge power limit"}),
    "faults": ("sensor", {"nl": "S1. Huidig aantal systeemstoringen", "en": "S1. Current system fault count"}),
}

TEXT = {
    "nl": {
        "intro": "Dashboard voor EcoFlow STREAM Control.\n# Tip: zet bij de vermogenssensoren van de officiële integratie de weergaveprecisie op 0\n# (entiteit > tandwiel > Weergaveprecisie), anders staat er 3,00 W.\n# Plakken: Instellingen > Dashboards > dashboard toevoegen > ⋮ > Ruwe configuratie-editor.\n# De entiteiten ecoflow_stream_system_* komen uit de officiële EcoFlow-integratie op een\n# Nederlandstalige Home Assistant. Heten ze bij jou anders, pas ze dan hier aan.\n# De prijsgrafieken hebben apexcharts-card nodig (HACS > Frontend).",
        "controls": "Bediening", "enabled": "Regeling actief", "mode": "Modus",
        "charge_power": "Laadvermogen", "discharge_power": "Ontlaadvermogen naar net", "house_limit": "Limiet bij huis volgen (0 = geen)",
        "now": "Nu", "battery": "Batterij", "power": "Laadvermogen", "grid": "Net (+ import)", "house": "Huisverbruik", "sun": "Zon",
        "step": "Actieve stap", "target_power": "Doelvermogen", "price_now": "Prijs nu",
        "totals": "Totalen", "charged": "Geladen", "discharged": "Ontladen", "imported": "Net import", "exported": "Net export",
        "plan_today": "Prijsplanning vandaag", "plan_tomorrow": "Prijsplanning morgen", "price": "Prijs", "plan_settings": "Planning instellen",
        "normal": "Normaal", "cheap": "Goedkoop", "expensive": "Duur",
        "is_cheap": "Nu goedkoop kwartier", "is_expensive": "Nu duur kwartier", "cheap_quarters": "Goedkope kwartieren per dag", "expensive_quarters": "Dure kwartieren per dag",
        "history": "Verloop 24 uur", "battery_pct": "Batterij %",
        "battery_settings": "Batterij-instellingen", "backup": "Backup-reserve", "soc_min": "SOC ondergrens", "soc_max": "SOC bovengrens",
        "help": "Uitleg modi", "tech": "Techniek", "control_point": "Regelpunt (0 = EcoFlow, 1 = batterij)", "device_target": "Doelvermogen apparaat",
        "discharge_limit": "Ontlaadlimiet apparaat", "charge_limit": "Laadlimiet apparaat", "faults": "Storingen",
        "explain": [
            "**EcoFlow zelf**: de app regelt (zelfconsumptie).",
            "**Stil**: de batterij doet niets.",
            "**Laden**: laadt op het ingestelde vermogen.",
            "**Ontladen (huis volgen)**: dekt het huisverbruik, zonder terugleveren.",
            "**Ontladen naar net**: ontlaadt op het ingestelde vermogen en levert het overschot terug.",
            "**Zon-overschot laden**: laadt alleen wat anders het net op gaat (bijsturing per 30 s, het laadvermogen is het maximum).",
            "**Slim (nul op de meter)**: laadt op overschot en dekt verder het huis.",
            "**Dynamisch handelen**: laden in goedkope kwartieren, naar het net ontladen in dure, anders stil.",
            "**Dynamisch handelen + huis volgen**: idem, maar buiten die kwartieren het huis dekken.",
            "**Dynamisch + huis volgen**: laden in goedkope kwartieren, verder het huis dekken.",
            "**Dynamisch + huis in dure uren**: laden in goedkope kwartieren, het huis alleen in dure kwartieren dekken.",
            "**Dynamisch + zonoverschot laden**: laden in goedkope kwartieren, het huis dekken in dure, en daartussen het zonoverschot in de batterij in plaats van naar het net.",
            "",
            "Staat **Regeling actief** uit, dan houdt de batterij zijn laatste opdracht en schrijft de integratie niets meer.",
        ],
    },
    "en": {
        "intro": "Dashboard for EcoFlow STREAM Control.\n# Tip: set the display precision of the power sensors of the official integration to 0\n# (entity > cog > Display precision), otherwise you get 3.00 W.\n# Paste: Settings > Dashboards > add dashboard > ⋮ > Raw configuration editor.\n# The ecoflow_stream_system_* entities come from the official EcoFlow integration on an\n# English Home Assistant. If yours are named differently, change them here.\n# The price charts need apexcharts-card (HACS > Frontend).",
        "controls": "Controls", "enabled": "Control active", "mode": "Mode",
        "charge_power": "Charge power", "discharge_power": "Discharge power to grid", "house_limit": "Limit when following house (0 = none)",
        "now": "Now", "battery": "Battery", "power": "Charging power", "grid": "Grid (+ import)", "house": "Home consumption", "sun": "Solar",
        "step": "Active step", "target_power": "Target power", "price_now": "Price now",
        "totals": "Totals", "charged": "Charged", "discharged": "Discharged", "imported": "Grid import", "exported": "Grid export",
        "plan_today": "Price plan today", "plan_tomorrow": "Price plan tomorrow", "price": "Price", "plan_settings": "Plan settings",
        "normal": "Normal", "cheap": "Cheap", "expensive": "Expensive",
        "is_cheap": "Cheap quarter now", "is_expensive": "Expensive quarter now", "cheap_quarters": "Cheap quarters per day", "expensive_quarters": "Expensive quarters per day",
        "history": "Last 24 hours", "battery_pct": "Battery %",
        "battery_settings": "Battery settings", "backup": "Backup reserve", "soc_min": "SOC lower limit", "soc_max": "SOC upper limit",
        "help": "Modes explained", "tech": "Technical", "control_point": "Control point (0 = EcoFlow, 1 = battery)", "device_target": "Device target power",
        "discharge_limit": "Device discharge limit", "charge_limit": "Device charge limit", "faults": "Faults",
        "explain": [
            "**EcoFlow itself**: the app is in control (self-consumption).",
            "**Idle**: the battery does nothing.",
            "**Charge**: charges at the set power.",
            "**Discharge (follow house)**: covers the home consumption, without exporting.",
            "**Discharge to grid**: discharges at the set power and exports the surplus.",
            "**Charge on solar surplus**: charges only what would otherwise be exported (adjusted every 30 s, the charge power is the maximum).",
            "**Smart (zero on the meter)**: charges on surplus and otherwise covers the house.",
            "**Dynamic trading**: charge in cheap quarters, discharge to the grid in expensive ones, otherwise idle.",
            "**Dynamic trading + follow house**: the same, but cover the house outside those quarters.",
            "**Dynamic + follow house**: charge in cheap quarters, otherwise cover the house.",
            "**Dynamic + house in expensive hours**: charge in cheap quarters, cover the house only in expensive quarters.",
            "**Dynamic + charge on solar surplus**: charge in cheap quarters, cover the house in expensive ones, and in between charge on the solar surplus instead of exporting it.",
            "",
            "With **Control active** off the battery keeps its last instruction and the integration writes nothing more.",
        ],
    },
}

TEMPLATE = """# @intro@
views:
  - title: EcoFlow STREAM
    path: stream
    icon: mdi:home-battery
    type: sections
    max_columns: 3
    sections:
      - type: grid
        cards:
          - type: heading
            heading: @controls@
            icon: mdi:tune
          - type: tile
            entity: switch.ecoflow_stream_control_enabled
            name: @enabled@
            grid_options: {columns: 12}
          - type: tile
            entity: select.ecoflow_stream_control_mode
            name: @mode@
            features:
              - type: select-options
            grid_options: {columns: 12}
          - type: entities
            entities:
              - entity: number.ecoflow_stream_control_charge_power
                name: @charge_power@
              - entity: number.ecoflow_stream_control_discharge_power
                name: @discharge_power@
              - entity: number.ecoflow_stream_control_house_limit
                name: "@house_limit@"
            grid_options: {columns: 12}
      - type: grid
        cards:
          - type: heading
            heading: @now@
            icon: mdi:flash
          - type: gauge
            entity: @e.soc@
            name: @battery@
            min: 0
            max: 100
            severity: {green: 40, yellow: 15, red: 0}
            grid_options: {columns: 6}
          - type: gauge
            entity: @e.battery_power@
            name: "@power@"
            min: -2700
            max: 2700
            needle: true
            segments:
              - from: -2700
                color: "#fb8c00"
              - from: -15
                color: "#9e9e9e"
              - from: 15
                color: "#43a047"
            grid_options: {columns: 6}
          - type: tile
            entity: @e.grid_power@
            name: "@grid@"
            icon: mdi:transmission-tower
            grid_options: {columns: 6}
          - type: tile
            entity: @e.load_power@
            name: @house@
            icon: mdi:home-lightning-bolt
            grid_options: {columns: 6}
          - type: tile
            entity: @e.pv_power@
            name: @sun@
            icon: mdi:solar-power
            grid_options: {columns: 6}
          - type: tile
            entity: sensor.ecoflow_stream_control_schedule
            name: @price_now@
            icon: mdi:cash
            state_content: [price, state]
            grid_options: {columns: 6}
          - type: tile
            entity: sensor.ecoflow_stream_control_active_step
            name: @step@
            grid_options: {columns: 6}
          - type: tile
            entity: sensor.ecoflow_stream_control_target_power
            name: @target_power@
            grid_options: {columns: 6}
      - type: grid
        cards:
          - type: heading
            heading: @totals@
            icon: mdi:counter
          - type: entities
            entities:
              - entity: @e.charged@
                name: @charged@
              - entity: @e.discharged@
                name: @discharged@
              - entity: @e.solar@
                name: @sun@
              - entity: @e.imported@
                name: @imported@
              - entity: @e.exported@
                name: @exported@
              - entity: @e.consumed@
                name: @house@
            grid_options: {columns: 12}
      - type: grid
        column_span: 2
        cards:
          - type: heading
            heading: "@plan_today@"
            icon: mdi:chart-bar
            grid_options: {columns: full}
@chart.today@
          - type: heading
            heading: @plan_tomorrow@
            icon: mdi:chart-bar
            grid_options: {columns: full}
@chart.tomorrow@
      - type: grid
        cards:
          - type: heading
            heading: @plan_settings@
            icon: mdi:calendar-clock
          - type: entities
            entities:
              - entity: binary_sensor.ecoflow_stream_control_cheap_period
                name: @is_cheap@
              - entity: binary_sensor.ecoflow_stream_control_expensive_period
                name: @is_expensive@
              - entity: number.ecoflow_stream_control_cheap_quarters
                name: @cheap_quarters@
              - entity: number.ecoflow_stream_control_expensive_quarters
                name: @expensive_quarters@
            grid_options: {columns: 12}
      - type: grid
        column_span: 2
        cards:
          - type: heading
            heading: @history@
            icon: mdi:chart-line
            grid_options: {columns: full}
          - type: history-graph
            hours_to_show: 24
            entities:
              - entity: @e.battery_power@
                name: @battery@
              - entity: @e.grid_power@
                name: "@grid@"
              - entity: @e.load_power@
                name: @house@
            grid_options: {columns: 12}
          - type: history-graph
            hours_to_show: 24
            entities:
              - entity: @e.soc@
                name: "@battery_pct@"
            grid_options: {columns: 12}
      - type: grid
        cards:
          - type: heading
            heading: @battery_settings@
            icon: mdi:battery-heart-variant
          - type: entities
            entities:
              - entity: @e.backup@
                name: @backup@
              - entity: @e.soc_min@
                name: @soc_min@
              - entity: @e.soc_max@
                name: @soc_max@
            grid_options: {columns: 12}
      - type: grid
        column_span: 2
        cards:
          - type: heading
            heading: @help@
            icon: mdi:help-circle-outline
            grid_options: {columns: full}
          - type: markdown
            content: |-
@explain@
            grid_options: {columns: full}
      - type: grid
        cards:
          - type: heading
            heading: @tech@
            icon: mdi:cog-outline
          - type: entities
            entities:
              - entity: @e.control_point@
                name: "@control_point@"
              - entity: @e.target@
                name: @device_target@
              - entity: @e.discharge_limit@
                name: @discharge_limit@
              - entity: @e.charge_limit@
                name: @charge_limit@
              - entity: @e.faults@
                name: @faults@
            grid_options: {columns: 12}
"""

# One bar per quarter: green is cheap, red is expensive, grey is ordinary.
# Quarters that have passed are faded, so the eye lands on what is still to come.
# The points are objects with their own colour. Keep the y-axis inside apex_config:
# a card-level 'yaxis' makes apexcharts-card compute the range itself, and that only
# works with [time, value] pairs.
CHART = """          - type: custom:apexcharts-card
            graph_span: 24h
            span:
              start: day@offset@
            update_interval: 5min
            now:
              show: @now_line@
            header:
              show: false
            apex_config:
              chart:
                height: 180px
              legend:
                show: false
              plotOptions:
                bar:
                  columnWidth: 85%
              tooltip:
                x:
                  format: HH:mm
              yaxis:
                - decimalsInFloat: 0
                  forceNiceScale: true
            series:
              - entity: sensor.ecoflow_stream_control_schedule
                name: @price@
                type: column
                float_precision: 3
                show:
                  in_header: false
                  legend_value: false
                data_generator: |
                  const now = Date.now();
                  const colors = { cheap: "46,125,50", expensive: "198,40,40", normal: "144,164,174" };
                  return (entity.attributes.@day@ || []).map((slot) => {
                    const past = new Date(slot.end).getTime() <= now;
                    return {
                      x: new Date(slot.start).getTime(),
                      y: slot.price,
                      fillColor: `rgba(${colors[slot.kind] || colors.normal},${past ? 0.3 : 1})`,
                    };
                  });
            grid_options: {columns: full}"""


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def fill(template: str, values: dict[str, str]) -> str:
    return re.sub(r"@([a-z_.]+)@", lambda match: values[match.group(1)], template)


def chart(day: str, text: dict) -> str:
    return fill(
        CHART,
        {
            "offset": "" if day == "today" else "\n              offset: +1d",
            "now_line": "true" if day == "today" else "false",
            "price": text["price"],
            "day": day,
        },
    )


def build(language: str) -> str:
    text = TEXT[language]
    values = {key: value for key, value in text.items() if isinstance(value, str)}
    for key, (platform, names) in OFFICIAL.items():
        values[f"e.{key}"] = f"{platform}.{slugify(DEVICE)}_{slugify(names[language])}"
    values["chart.today"] = chart("today", text)
    values["chart.tomorrow"] = chart("tomorrow", text)
    values["explain"] = "\n".join(("              " + line).rstrip() for line in text["explain"])
    return fill(TEMPLATE, values)


if __name__ == "__main__":
    for language in TEXT:
        path = ROOT / "dashboards" / f"dashboard.{language}.yaml"
        path.write_text(build(language), encoding="utf-8")
        print("written", path.relative_to(ROOT))
