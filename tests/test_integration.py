"""The integration inside Home Assistant, with a stand-in for the official EcoFlow integration."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_component import DATA_INSTANCES
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.ecoflow_stream_control import logic
from custom_components.ecoflow_stream_control.const import DOMAIN, OFFICIAL_DOMAIN

SYSTEM_KEY = "stream-system:temporary:TESTSERIAL"
# Dutch names, as the official integration creates them on a Dutch Home Assistant.
OFFICIAL = {
    ("select", 0x1610): ("select.ecoflow_stream_system_s3_regelpunt", "0"),
    ("number", 0x1611): ("number.ecoflow_stream_system_s3_batterij_doelvermogen", "0"),
    ("number", 0x1602): ("number.ecoflow_stream_system_s3_batterij_ontlaadvermogenlimiet", "2617"),
    ("number", 0x1600): ("number.ecoflow_stream_system_s3_batterij_laadvermogenlimiet", "2500"),
    ("sensor", 0x0208): ("sensor.ecoflow_stream_system_s2_systeemnetvermogen", "450"),
    ("sensor", 0x020C): ("sensor.ecoflow_stream_system_s2_systeembatterijvermogen", "0"),
    ("sensor", 0x1400): ("sensor.ecoflow_stream_system_s3_batterij_laadcapaciteit", "2500"),
    ("sensor", 0x1401): ("sensor.ecoflow_stream_system_s3_batterij_ontlaadcapaciteit", "2686"),
}
CONTROL_POINT = OFFICIAL[("select", 0x1610)][0]
TARGET = OFFICIAL[("number", 0x1611)][0]
DISCHARGE_LIMIT = OFFICIAL[("number", 0x1602)][0]
GRID = OFFICIAL[("sensor", 0x0208)][0]
PRICE = "sensor.price"

MODE = "select.ecoflow_stream_control_mode"
ENABLED = "switch.ecoflow_stream_control_enabled"


@pytest.fixture
def official(hass: HomeAssistant) -> str:
    """Create the device and entities the official integration would provide."""
    source = MockConfigEntry(domain=OFFICIAL_DOMAIN)
    source.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=source.entry_id,
        identifiers={(OFFICIAL_DOMAIN, SYSTEM_KEY)},
        name="EcoFLow STREAM System",
    )
    registry = er.async_get(hass)
    for (domain, offset), (entity_id, state) in OFFICIAL.items():
        registry.async_get_or_create(
            domain,
            OFFICIAL_DOMAIN,
            f"{SYSTEM_KEY}-{offset:04X}",
            suggested_object_id=entity_id.split(".")[1],
            config_entry=source,
            device_id=device.id,
        )
        hass.states.async_set(entity_id, state)
    return device.id


@pytest.fixture
def writes(hass: HomeAssistant):
    """Collect the writes to the STREAM and mirror them in the states, without waiting."""
    log: list[tuple[str, object]] = []

    async def setup() -> list:
        async def record(call):
            entity_id = call.data["entity_id"]
            value = call.data.get("option", call.data.get("value"))
            if DOMAIN in entity_id:
                # Our own entity: this stand-in replaced the real service, so pass it on.
                entity = hass.data[DATA_INSTANCES][call.domain].get_entity(entity_id)
                if call.domain == "select":
                    await entity.async_select_option(value)
                else:
                    await entity.async_set_native_value(value)
                return
            log.append((entity_id, value))
            old = hass.states.get(entity_id)
            hass.states.async_set(entity_id, str(value), old.attributes if old else None)

        hass.services.async_register("select", "select_option", record)
        hass.services.async_register("number", "set_value", record)
        return log

    return setup


async def _setup(hass: HomeAssistant, device_id: str, price: str | None = None) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN, data={"device_id": device_id}, options={"price_entity": price} if price else {}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def _own(hass: HomeAssistant, service_domain: str, service: str, entity_id: str, **data) -> None:
    await hass.services.async_call(service_domain, service, {"entity_id": entity_id, **data}, blocking=True)
    await hass.async_block_till_done()


@pytest.fixture(autouse=True)
def no_waiting():
    """Skip the settle times between writes."""
    with (
        patch.object(logic, "SETTLE_AFTER_CONTROL_POINT", 0),
        patch.object(logic, "SETTLE_BEFORE_RELEASE", 0),
    ):
        yield


async def test_config_flow_finds_the_stream_by_register(hass: HomeAssistant, official: str):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "user"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"device_id": official, "price_entity": PRICE}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "EcoFLow STREAM System"
    assert result["data"] == {"device_id": official}
    assert result["options"] == {"price_entity": PRICE}


async def test_config_flow_falls_back_to_manual(hass: HomeAssistant):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "manual"


async def test_entity_ids_are_fixed_and_control_starts_off(hass: HomeAssistant, official: str, writes):
    log = await writes()
    await _setup(hass, official)
    expected = {
        MODE: "ecoflow",
        ENABLED: "off",
        "number.ecoflow_stream_control_charge_power": "500",
        "number.ecoflow_stream_control_discharge_power": "800",
        "number.ecoflow_stream_control_house_limit": "0",
        "number.ecoflow_stream_control_cheap_quarters": "8",
        "number.ecoflow_stream_control_expensive_quarters": "8",
        "sensor.ecoflow_stream_control_active_step": "disabled",
        "sensor.ecoflow_stream_control_target_power": "unavailable",
        "sensor.ecoflow_stream_control_schedule": "unavailable",
        "binary_sensor.ecoflow_stream_control_cheap_period": "unavailable",
        "binary_sensor.ecoflow_stream_control_expensive_period": "unavailable",
    }
    for entity_id, state in expected.items():
        assert hass.states.get(entity_id) is not None, entity_id
        assert hass.states.get(entity_id).state == state, entity_id
    assert log == []


async def test_nothing_is_written_while_control_is_off(hass: HomeAssistant, official: str, writes):
    await _setup(hass, official)
    log = await writes()
    await _own(hass, "select", "select_option", MODE, option="charge")
    assert hass.states.get(MODE).state == "charge"
    assert log == []


async def test_charge_writes_control_point_first(hass: HomeAssistant, official: str, writes):
    await _setup(hass, official)
    log = await writes()
    await _own(hass, "select", "select_option", MODE, option="charge")
    await _own(hass, "switch", "turn_on", ENABLED)
    assert log == [(CONTROL_POINT, "1"), (TARGET, 500)]
    assert hass.states.get("sensor.ecoflow_stream_control_active_step").state == "charge"
    assert hass.states.get("sensor.ecoflow_stream_control_target_power").state == "500"

    # A second pass changes nothing.
    log.clear()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
    await hass.async_block_till_done()
    assert log == []


async def test_follow_house_with_limit_then_back_to_ecoflow(hass: HomeAssistant, official: str, writes):
    await _setup(hass, official)
    log = await writes()
    await _own(hass, "switch", "turn_on", ENABLED)
    log.clear()
    await _own(hass, "number", "set_value", "number.ecoflow_stream_control_house_limit", value=400)
    await _own(hass, "select", "select_option", MODE, option="discharge_house")
    assert log == [(CONTROL_POINT, "1"), (TARGET, -1), (DISCHARGE_LIMIT, 400)]

    log.clear()
    await _own(hass, "select", "select_option", MODE, option="ecoflow")
    assert log == [(DISCHARGE_LIMIT, 2686), (TARGET, 0), (CONTROL_POINT, "0")]


async def test_named_control_point_options_of_official_1_3_2(hass: HomeAssistant, official: str, writes):
    """Since 1.3.2 the control point shows names instead of 0-4."""
    keys = list(logic.CONTROL_POINT_KEYS.values())
    hass.states.async_set(CONTROL_POINT, "none", {"options": keys})
    await _setup(hass, official)
    log = await writes()
    await _own(hass, "select", "select_option", MODE, option="charge")
    await _own(hass, "switch", "turn_on", ENABLED)
    assert log == [(CONTROL_POINT, "battery_point"), (TARGET, 500)]

    # "battery_point" is recognised as battery control: nothing is written again.
    log.clear()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=31))
    await hass.async_block_till_done()
    assert log == []

    await _own(hass, "select", "select_option", MODE, option="ecoflow")
    assert log[-1] == (CONTROL_POINT, "none")


async def test_idle_uses_the_inverter_control_point_when_offered(hass: HomeAssistant, official: str, writes):
    inverter = "number.ecoflow_stream_system_s3_omvormer_doelvermogen"
    registry = er.async_get(hass)
    control = registry.async_get(CONTROL_POINT)
    registry.async_get_or_create(
        "number", OFFICIAL_DOMAIN, f"{SYSTEM_KEY}-1613",
        suggested_object_id=inverter.split(".")[1],
        config_entry=hass.config_entries.async_get_entry(control.config_entry_id),
        device_id=official,
    )
    hass.states.async_set(inverter, "0")
    await _setup(hass, official)
    log = await writes()
    await _own(hass, "select", "select_option", MODE, option="idle")
    await _own(hass, "switch", "turn_on", ENABLED)
    assert log == [(CONTROL_POINT, "3"), (inverter, 0)]
    assert hass.states.get("sensor.ecoflow_stream_control_active_step").state == "idle"

    log.clear()
    await _own(hass, "select", "select_option", MODE, option="charge")
    assert log == [(CONTROL_POINT, "1"), (TARGET, 500)]


async def test_unavailable_stream_is_left_alone_and_picked_up_when_back(
    hass: HomeAssistant, official: str, writes
):
    hass.states.async_set(CONTROL_POINT, "unavailable")
    await _setup(hass, official)
    log = await writes()
    await _own(hass, "select", "select_option", MODE, option="idle")
    await _own(hass, "switch", "turn_on", ENABLED)
    assert log == []
    assert hass.states.get("sensor.ecoflow_stream_control_active_step").state == "unavailable"

    hass.states.async_set(CONTROL_POINT, "0")
    await hass.async_block_till_done()
    assert log == [(CONTROL_POINT, "1"), (TARGET, -1), (DISCHARGE_LIMIT, 10)]


async def test_dynamic_mode_follows_the_price_plan(hass: HomeAssistant, official: str, writes, freezer):
    start = dt_util.now().replace(hour=12, minute=0, second=5, microsecond=0)
    freezer.move_to(start)
    day = start.replace(hour=0, second=0)
    prices = [
        {"start": (day + timedelta(minutes=15 * i)).isoformat(),
         "end": (day + timedelta(minutes=15 * (i + 1))).isoformat(),
         "value": 20.0}
        for i in range(96)
    ]
    prices[48]["value"] = 5.0   # 12:00 cheap
    prices[49]["value"] = 40.0  # 12:15 expensive
    hass.states.async_set(PRICE, "5.0", {"raw_today": prices, "raw_tomorrow": []})

    await _setup(hass, official, PRICE)
    log = await writes()
    await _own(hass, "number", "set_value", "number.ecoflow_stream_control_cheap_quarters", value=1)
    await _own(hass, "number", "set_value", "number.ecoflow_stream_control_expensive_quarters", value=1)
    await _own(hass, "select", "select_option", MODE, option="dynamic_trade")
    await _own(hass, "switch", "turn_on", ENABLED)

    assert hass.states.get("binary_sensor.ecoflow_stream_control_cheap_period").state == "on"
    schedule = hass.states.get("sensor.ecoflow_stream_control_schedule")
    assert schedule.state == "cheap"
    assert schedule.attributes["price"] == 5.0
    assert len(schedule.attributes["today"]) == 96
    assert schedule.attributes["today"][49]["kind"] == "expensive"
    assert schedule.attributes["next_expensive"].startswith(day.strftime("%Y-%m-%dT12:15"))
    assert log == [(CONTROL_POINT, "1"), (TARGET, 500)]

    log.clear()
    freezer.move_to(start.replace(minute=15, second=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.ecoflow_stream_control_active_step").state == "grid"
    assert log == [(TARGET, -800)]

    log.clear()
    freezer.move_to(start.replace(minute=30, second=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.ecoflow_stream_control_active_step").state == "idle"
    assert log == [(DISCHARGE_LIMIT, 10), (TARGET, -1)]


async def test_settings_survive_a_reload(hass: HomeAssistant, official: str, writes):
    entry = await _setup(hass, official)
    await writes()
    await _own(hass, "select", "select_option", MODE, option="smart")
    await _own(hass, "number", "set_value", "number.ecoflow_stream_control_charge_power", value=1200)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=5))
    await hass.async_block_till_done()
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(MODE).state == "smart"
    assert hass.states.get("number.ecoflow_stream_control_charge_power").state == "1200"


async def test_setup_waits_when_entities_are_missing(hass: HomeAssistant):
    entry = MockConfigEntry(domain=DOMAIN, data={"device_id": "does-not-exist"})
    entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_manual_flow_stores_the_chosen_entities(hass: HomeAssistant):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    chosen = {
        "control_point": CONTROL_POINT,
        "target": TARGET,
        "discharge_limit": DISCHARGE_LIMIT,
        "charge_limit": OFFICIAL[("number", 0x1600)][0],
        "grid_power": GRID,
        "battery_power": OFFICIAL[("sensor", 0x020C)][0],
    }
    result = await hass.config_entries.flow.async_configure(result["flow_id"], chosen)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["entities"] == {**chosen, "charge_capacity": None, "discharge_capacity": None, "inverter_target": None}
    assert result["options"] == {}


async def test_options_flow_changes_the_price_sensor(hass: HomeAssistant, official: str):
    entry = await _setup(hass, official)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"price_entity": PRICE})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options == {"price_entity": PRICE}
    assert entry.runtime_data.price_entity == PRICE


async def test_switching_control_off_does_not_leave_a_low_discharge_limit(
    hass: HomeAssistant, official: str, writes
):
    await _setup(hass, official)
    log = await writes()
    await _own(hass, "select", "select_option", MODE, option="idle")
    await _own(hass, "switch", "turn_on", ENABLED)
    assert hass.states.get(DISCHARGE_LIMIT).state == "10"

    log.clear()
    await _own(hass, "switch", "turn_off", ENABLED)
    assert log == [(DISCHARGE_LIMIT, 2686)]
    assert hass.states.get("sensor.ecoflow_stream_control_active_step").state == "disabled"
