"""Config flow for EcoFlow STREAM Control."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    ALL_SOURCES,
    CONF_DEVICE_ID,
    CONF_ENTITIES,
    CONF_PRICE_ENTITY,
    DOMAIN,
    REQUIRED_SOURCES,
)
from .sources import candidate_devices

PRICE_SELECTOR = selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor"))


class StreamControlConfigFlow(ConfigFlow, domain=DOMAIN):
    """Pick the STREAM of the official integration and, optionally, a price sensor."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        devices = candidate_devices(self.hass)
        if not devices:
            return await self.async_step_manual()

        if user_input is not None:
            device_id = user_input[CONF_DEVICE_ID]
            return self.async_create_entry(
                title=devices.get(device_id, "EcoFlow STREAM"),
                data={CONF_DEVICE_ID: device_id},
                options=_options(user_input),
            )

        schema = vol.Schema(
            {
                vol.Required(CONF_DEVICE_ID, default=next(iter(devices))): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=[
                            selector.SelectOptionDict(value=device_id, label=name)
                            for device_id, name in devices.items()
                        ],
                        mode=selector.SelectSelectorMode.DROPDOWN,
                    )
                ),
                vol.Optional(CONF_PRICE_ENTITY): PRICE_SELECTOR,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema)

    async def async_step_manual(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """No STREAM recognised: let the user pick the entities."""
        if user_input is not None:
            return self.async_create_entry(
                title="EcoFlow STREAM",
                data={CONF_ENTITIES: {key: user_input.get(key) for key in ALL_SOURCES}},
                options=_options(user_input),
            )

        fields: dict[Any, Any] = {}
        for key, (domain, _offset) in ALL_SOURCES.items():
            marker = vol.Required(key) if key in REQUIRED_SOURCES else vol.Optional(key)
            fields[marker] = selector.EntitySelector(selector.EntitySelectorConfig(domain=domain))
        fields[vol.Optional(CONF_PRICE_ENTITY)] = PRICE_SELECTOR
        return self.async_show_form(step_id="manual", data_schema=vol.Schema(fields))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return StreamControlOptionsFlow()


class StreamControlOptionsFlow(OptionsFlow):
    """Change the price sensor."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=_options(user_input))
        schema = vol.Schema({vol.Optional(CONF_PRICE_ENTITY): PRICE_SELECTOR})
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(schema, self.config_entry.options),
        )


def _options(user_input: dict[str, Any]) -> dict[str, Any]:
    price = user_input.get(CONF_PRICE_ENTITY)
    return {CONF_PRICE_ENTITY: price} if price else {}
