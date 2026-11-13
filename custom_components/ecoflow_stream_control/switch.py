"""Switch: whether this integration controls the STREAM at all."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import StreamConfigEntry
from .const import SET_ENABLED
from .entity import StreamEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: StreamConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([EnabledSwitch(entry.runtime_data, "switch", "enabled")])


class EnabledSwitch(StreamEntity, SwitchEntity):
    """Off means: stop writing. The STREAM keeps its last target and control point.

    Only the discharge limit is put back at the device maximum on the way out.
    """

    @property
    def is_on(self) -> bool:
        return bool(self.controller.settings[SET_ENABLED])

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.controller.async_set(SET_ENABLED, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.controller.async_set(SET_ENABLED, False)
