"""EcoFlow STREAM Control: modes on top of the official EcoFlow integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.storage import Store

from .const import CONF_DEVICE_ID, CONF_ENTITIES, CONF_PRICE_ENTITY, DOMAIN, PLATFORMS
from .controller import STORAGE_VERSION, StreamController
from .sources import find_sources, missing_sources

type StreamConfigEntry = ConfigEntry[StreamController]


async def async_setup_entry(hass: HomeAssistant, entry: StreamConfigEntry) -> bool:
    """Set up from a config entry."""
    if device_id := entry.data.get(CONF_DEVICE_ID):
        sources = find_sources(hass, device_id)
    else:
        sources = {key: value for key, value in entry.data.get(CONF_ENTITIES, {}).items() if value}
    if missing := missing_sources(sources):
        raise ConfigEntryNotReady(
            f"Entities of the official EcoFlow integration not found: {', '.join(missing)}"
        )

    controller = StreamController(hass, entry, sources, entry.options.get(CONF_PRICE_ENTITY))
    await controller.async_load()
    entry.runtime_data = controller
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await controller.async_start()
    entry.async_on_unload(controller.async_stop)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def _async_reload(hass: HomeAssistant, entry: StreamConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: StreamConfigEntry) -> bool:
    """Unload. Nothing is written to the STREAM: it keeps its last instruction."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: StreamConfigEntry) -> None:
    """Remove the stored settings."""
    await Store(hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}").async_remove()
