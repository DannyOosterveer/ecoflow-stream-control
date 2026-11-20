"""Constants for EcoFlow STREAM Control."""

from __future__ import annotations

from homeassistant.const import Platform

DOMAIN = "ecoflow_stream_control"
OFFICIAL_DOMAIN = "ha_ecoflow_official"

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]

CONF_DEVICE_ID = "device_id"
CONF_ENTITIES = "entities"
CONF_PRICE_ENTITY = "price_entity"

# Entities of the official integration this integration reads and writes.
SRC_CONTROL_POINT = "control_point"
SRC_TARGET = "target"
SRC_DISCHARGE_LIMIT = "discharge_limit"
SRC_CHARGE_LIMIT = "charge_limit"
SRC_GRID_POWER = "grid_power"
SRC_BATTERY_POWER = "battery_power"
SRC_CHARGE_CAPACITY = "charge_capacity"
SRC_DISCHARGE_CAPACITY = "discharge_capacity"
SRC_INVERTER_TARGET = "inverter_target"

# The official integration ends every unique_id with the Modbus register offset.
# That is the only stable way to recognise an entity: names differ per language.
REQUIRED_SOURCES: dict[str, tuple[str, int]] = {
    SRC_CONTROL_POINT: ("select", 0x1610),
    SRC_TARGET: ("number", 0x1611),
    SRC_DISCHARGE_LIMIT: ("number", 0x1602),
    SRC_CHARGE_LIMIT: ("number", 0x1600),
    SRC_GRID_POWER: ("sensor", 0x0208),
    SRC_BATTERY_POWER: ("sensor", 0x020C),
}
OPTIONAL_SOURCES: dict[str, tuple[str, int]] = {
    SRC_CHARGE_CAPACITY: ("sensor", 0x1400),
    SRC_DISCHARGE_CAPACITY: ("sensor", 0x1401),
    SRC_INVERTER_TARGET: ("number", 0x1613),
}
ALL_SOURCES = {**REQUIRED_SOURCES, **OPTIONAL_SOURCES}

# Settings kept by the controller.
SET_ENABLED = "enabled"
SET_MODE = "mode"
SET_CHARGE_POWER = "charge_power"
SET_DISCHARGE_POWER = "discharge_power"
SET_HOUSE_LIMIT = "house_limit"
SET_CHEAP_QUARTERS = "cheap_quarters"
SET_EXPENSIVE_QUARTERS = "expensive_quarters"

DEFAULT_SETTINGS = {
    SET_ENABLED: False,
    SET_MODE: "ecoflow",
    SET_CHARGE_POWER: 500,
    SET_DISCHARGE_POWER: 800,
    SET_HOUSE_LIMIT: 0,
    SET_CHEAP_QUARTERS: 8,
    SET_EXPENSIVE_QUARTERS: 8,
}

STATUS_DISABLED = "disabled"
STATUS_UNAVAILABLE = "unavailable"

# The STREAM needs 15-20 s to reach a target; adjusting more often is pointless.
UPDATE_INTERVAL_SECONDS = 30
