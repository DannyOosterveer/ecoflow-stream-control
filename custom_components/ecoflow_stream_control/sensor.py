"""Sensors: the active step, the target power and the price plan."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import StreamConfigEntry, planning
from .const import STATUS_DISABLED, STATUS_UNAVAILABLE
from .entity import StreamEntity
from .logic import STEPS


async def async_setup_entry(
    hass: HomeAssistant, entry: StreamConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    controller = entry.runtime_data
    async_add_entities(
        [
            ActiveStepSensor(controller, "sensor", "active_step"),
            TargetPowerSensor(controller, "sensor", "target_power"),
            ScheduleSensor(controller, "sensor", "schedule"),
        ]
    )


class ActiveStepSensor(StreamEntity, SensorEntity):
    """What the battery is told to do right now."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [*STEPS, STATUS_DISABLED]

    @property
    def available(self) -> bool:
        return self.controller.status != STATUS_UNAVAILABLE

    @property
    def native_value(self) -> str:
        return self.controller.status


class TargetPowerSensor(StreamEntity, SensorEntity):
    """The target this integration last decided on (+ charge, - discharge)."""

    _attr_device_class = SensorDeviceClass.POWER
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 0

    @property
    def available(self) -> bool:
        return self.controller.decision is not None

    @property
    def native_value(self) -> int | None:
        decision = self.controller.decision
        return decision.target if decision else None


class ScheduleSensor(StreamEntity, SensorEntity):
    """The price plan. State: what the current quarter is."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [planning.KIND_NORMAL, planning.KIND_CHEAP, planning.KIND_EXPENSIVE]
    # The quarter lists are large and change daily; keep them out of the database.
    _unrecorded_attributes = frozenset({"today", "tomorrow"})

    @property
    def available(self) -> bool:
        return self.controller.current_slot is not None

    @property
    def native_value(self) -> str | None:
        slot = self.controller.current_slot
        return slot.kind if slot else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        controller = self.controller
        now = dt_util.utcnow()
        today = dt_util.now().date()
        tomorrow = today.fromordinal(today.toordinal() + 1)

        def day(which) -> list[dict[str, Any]]:
            return [slot.as_dict() for slot in controller.schedule.get(which, [])]

        def upcoming(kind: str) -> str | None:
            start = planning.next_start(controller.schedule, now, kind)
            return dt_util.as_local(start).isoformat() if start else None

        slot = controller.current_slot
        return {
            "price": slot.price if slot else None,
            "next_cheap": upcoming(planning.KIND_CHEAP),
            "next_expensive": upcoming(planning.KIND_EXPENSIVE),
            "today": day(today),
            "tomorrow": day(tomorrow),
        }
