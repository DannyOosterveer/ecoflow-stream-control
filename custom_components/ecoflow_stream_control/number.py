"""Numbers: powers and the size of the price plan."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.const import UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import StreamConfigEntry
from .const import (
    SET_CHARGE_POWER,
    SET_CHEAP_QUARTERS,
    SET_DISCHARGE_POWER,
    SET_EXPENSIVE_QUARTERS,
    SET_HOUSE_LIMIT,
)
from .entity import StreamEntity


@dataclass(frozen=True, kw_only=True)
class StreamNumberDescription(NumberEntityDescription):
    power: bool = True


NUMBERS = [
    StreamNumberDescription(key=SET_CHARGE_POWER, native_min_value=100, native_max_value=2500, native_step=50),
    StreamNumberDescription(key=SET_DISCHARGE_POWER, native_min_value=100, native_max_value=2600, native_step=50),
    StreamNumberDescription(key=SET_HOUSE_LIMIT, native_min_value=0, native_max_value=2600, native_step=50),
    StreamNumberDescription(key=SET_CHEAP_QUARTERS, native_min_value=0, native_max_value=96, native_step=1, power=False),
    StreamNumberDescription(key=SET_EXPENSIVE_QUARTERS, native_min_value=0, native_max_value=96, native_step=1, power=False),
]


async def async_setup_entry(
    hass: HomeAssistant, entry: StreamConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities(SettingNumber(entry.runtime_data, description) for description in NUMBERS)


class SettingNumber(StreamEntity, NumberEntity):
    entity_description: StreamNumberDescription

    def __init__(self, controller, description: StreamNumberDescription) -> None:
        super().__init__(controller, "number", description.key)
        self.entity_description = description
        if description.power:
            self._attr_device_class = NumberDeviceClass.POWER
            self._attr_native_unit_of_measurement = UnitOfPower.WATT
            self._attr_mode = NumberMode.SLIDER
        else:
            self._attr_mode = NumberMode.BOX

    @property
    def native_value(self) -> float:
        return self.controller.settings[self.entity_description.key]

    async def async_set_native_value(self, value: float) -> None:
        await self.controller.async_set(self.entity_description.key, int(value))
