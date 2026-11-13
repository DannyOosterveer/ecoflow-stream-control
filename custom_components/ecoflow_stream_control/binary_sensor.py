"""Binary sensors: is this quarter cheap or expensive."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import StreamConfigEntry
from .entity import StreamEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: StreamConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    controller = entry.runtime_data
    async_add_entities(
        [PeriodSensor(controller, "cheap_period"), PeriodSensor(controller, "expensive_period")]
    )


class PeriodSensor(StreamEntity, BinarySensorEntity):
    def __init__(self, controller, key: str) -> None:
        super().__init__(controller, "binary_sensor", key)
        self._cheap = key == "cheap_period"

    @property
    def available(self) -> bool:
        return self.controller.current_slot is not None

    @property
    def is_on(self) -> bool:
        return self.controller.cheap if self._cheap else self.controller.expensive
