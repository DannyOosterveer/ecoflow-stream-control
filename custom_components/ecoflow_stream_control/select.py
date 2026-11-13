"""Select: the mode."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import StreamConfigEntry
from .const import SET_MODE
from .entity import StreamEntity
from .logic import MODES


async def async_setup_entry(
    hass: HomeAssistant, entry: StreamConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([ModeSelect(entry.runtime_data, "select", "mode")])


class ModeSelect(StreamEntity, SelectEntity):
    _attr_options = MODES

    @property
    def current_option(self) -> str:
        return self.controller.settings[SET_MODE]

    async def async_select_option(self, option: str) -> None:
        await self.controller.async_set(SET_MODE, option)
