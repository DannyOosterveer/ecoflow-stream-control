"""Find the entities of the official EcoFlow integration without relying on names."""

from __future__ import annotations

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .const import ALL_SOURCES, OFFICIAL_DOMAIN, REQUIRED_SOURCES


def _offset(unique_id: str) -> int | None:
    try:
        return int(unique_id.rsplit("-", 1)[1], 16)
    except (IndexError, ValueError):
        return None


@callback
def find_sources(hass: HomeAssistant, device_id: str) -> dict[str, str]:
    """Return {source key: entity_id} for one device of the official integration."""
    registry = er.async_get(hass)
    by_offset: dict[tuple[str, int], str] = {}
    for entry in er.async_entries_for_device(registry, device_id):
        if entry.platform != OFFICIAL_DOMAIN:
            continue
        offset = _offset(entry.unique_id)
        if offset is not None:
            by_offset[(entry.domain, offset)] = entry.entity_id
    return {key: by_offset[ref] for key, ref in ALL_SOURCES.items() if ref in by_offset}


def missing_sources(sources: dict[str, str]) -> list[str]:
    """Return the required source keys that were not found."""
    return [key for key in REQUIRED_SOURCES if not sources.get(key)]


@callback
def candidate_devices(hass: HomeAssistant) -> dict[str, str]:
    """Return {device_id: name} of devices that have every required entity."""
    registry = dr.async_get(hass)
    found: dict[str, str] = {}
    for device in registry.devices.values():
        if not any(identifier[0] == OFFICIAL_DOMAIN for identifier in device.identifiers):
            continue
        if not missing_sources(find_sources(hass, device.id)):
            found[device.id] = device.name_by_user or device.name or device.id
    return found
