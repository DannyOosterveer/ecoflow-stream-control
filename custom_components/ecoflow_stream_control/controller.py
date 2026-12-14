"""Controller: reads the STREAM, decides, and writes only what has to change."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_time_change,
    async_track_time_interval,
)
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import logic, planning
from .const import (
    DEFAULT_SETTINGS,
    DOMAIN,
    SET_CHARGE_POWER,
    SET_CHEAP_QUARTERS,
    SET_DISCHARGE_POWER,
    SET_ENABLED,
    SET_EXPENSIVE_QUARTERS,
    SET_HOUSE_LIMIT,
    SET_MODE,
    SRC_BATTERY_POWER,
    SRC_CHARGE_CAPACITY,
    SRC_CHARGE_LIMIT,
    SRC_CONTROL_POINT,
    SRC_DISCHARGE_CAPACITY,
    SRC_DISCHARGE_LIMIT,
    SRC_GRID_POWER,
    SRC_TARGET,
    STATUS_DISABLED,
    STATUS_UNAVAILABLE,
    UPDATE_INTERVAL_SECONDS,
)

_LOGGER = logging.getLogger(__name__)
_INVALID = (STATE_UNAVAILABLE, STATE_UNKNOWN, "", None)
STORAGE_VERSION = 1


class StreamController:
    """Owns the settings, the price schedule and the control loop."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        sources: dict[str, str],
        price_entity: str | None,
    ) -> None:
        self.hass = hass
        self.entry = entry
        self.sources = sources
        self.price_entity = price_entity
        self.settings: dict[str, Any] = dict(DEFAULT_SETTINGS)
        self.status: str = STATUS_UNAVAILABLE
        self.decision: logic.Decision | None = None
        self.schedule: dict[date, list[planning.Slot]] = {}
        self.current_slot: planning.Slot | None = None
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}"
        )
        self._listeners: list[Callable[[], None]] = []
        self._unsubs: list[CALLBACK_TYPE] = []
        self._lock = asyncio.Lock()
        self._rerun = False

    # Settings

    async def async_load(self) -> None:
        """Load the stored settings."""
        stored = await self._store.async_load() or {}
        for key, default in DEFAULT_SETTINGS.items():
            value = stored.get(key, default)
            if key == SET_MODE and value not in logic.MODES:
                value = default
            self.settings[key] = value

    async def async_set(self, key: str, value: Any) -> None:
        """Change a setting, store it and act on it right away."""
        if self.settings.get(key) == value:
            return
        self.settings[key] = value
        await self._store.async_save(dict(self.settings))
        self._notify()
        if key == SET_ENABLED and not value:
            await self._async_release_limit()
        await self.async_run()

    async def _async_release_limit(self) -> None:
        """Control is switched off: do not leave a low or blocking limit behind.

        A house limit lowers the discharge limit of the STREAM and idle sets both limits
        to 0. Whoever takes over next would otherwise find a battery that does not move.
        """
        async with self._lock:
            limit = self._int(SRC_DISCHARGE_LIMIT)
            capacity = self._int(SRC_DISCHARGE_CAPACITY) or logic.DEFAULT_DISCHARGE_CAPACITY
            try:
                if limit is not None and capacity - limit > logic.LIMIT_TOLERANCE:
                    await self._async_execute(logic.ACTION_DISCHARGE_LIMIT, capacity)
            except Exception:  # noqa: BLE001 - switching off must always succeed
                _LOGGER.exception("Could not restore the discharge limit")
            if self._int(SRC_CHARGE_LIMIT) == 0:
                charge_capacity = self._int(SRC_CHARGE_CAPACITY) or logic.DEFAULT_CHARGE_CAPACITY
                try:
                    await self._async_execute(logic.ACTION_CHARGE_LIMIT, charge_capacity)
                except Exception:  # noqa: BLE001 - switching off must always succeed
                    _LOGGER.exception("Could not restore the charge limit")

    # Listeners

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> CALLBACK_TYPE:
        self._listeners.append(listener)

        @callback
        def remove() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return remove

    @callback
    def _notify(self) -> None:
        for listener in list(self._listeners):
            listener()

    # Lifecycle

    async def async_start(self) -> None:
        """Start the control loop."""
        self._unsubs.append(
            async_track_time_interval(
                self.hass, self._handle_tick, timedelta(seconds=UPDATE_INTERVAL_SECONDS)
            )
        )
        # Act right at the start of a quarter, not up to 30 s later.
        self._unsubs.append(
            async_track_time_change(
                self.hass, self._handle_tick, minute=[0, 15, 30, 45], second=1
            )
        )
        watched = [self.sources[SRC_CONTROL_POINT]]
        if self.price_entity:
            watched.append(self.price_entity)
        self._unsubs.append(
            async_track_state_change_event(self.hass, watched, self._handle_state_change)
        )
        await self.async_run()

    @callback
    def async_stop(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()

    async def _handle_tick(self, _now: datetime) -> None:
        await self.async_run()

    async def _handle_state_change(self, event: Event) -> None:
        if event.data["entity_id"] == self.sources[SRC_CONTROL_POINT]:
            old, new = event.data.get("old_state"), event.data.get("new_state")
            was_valid = old is not None and old.state not in _INVALID
            is_valid = new is not None and new.state not in _INVALID
            # Only the STREAM coming back matters here; the timer does the rest.
            if was_valid or not is_valid:
                return
        await self.async_run()

    # Reading

    def _number(self, key: str) -> float | None:
        entity_id = self.sources.get(key)
        state = self.hass.states.get(entity_id) if entity_id else None
        if state is None or state.state in _INVALID:
            return None
        try:
            return float(state.state)
        except ValueError:
            return None

    def _int(self, key: str) -> int | None:
        value = self._number(key)
        return None if value is None else int(value)

    @callback
    def _refresh_schedule(self, now: datetime) -> None:
        self.schedule = {}
        self.current_slot = None
        state = self.hass.states.get(self.price_entity) if self.price_entity else None
        if state is None:
            return
        self.schedule = planning.build_schedule(
            state.attributes,
            int(self.settings[SET_CHEAP_QUARTERS]),
            int(self.settings[SET_EXPENSIVE_QUARTERS]),
            dt_util.get_default_time_zone(),
        )
        self.current_slot = planning.slot_at(self.schedule, now)

    @property
    def cheap(self) -> bool:
        return self.current_slot is not None and self.current_slot.kind == planning.KIND_CHEAP

    @property
    def expensive(self) -> bool:
        return (
            self.current_slot is not None and self.current_slot.kind == planning.KIND_EXPENSIVE
        )

    # Control loop

    async def async_run(self) -> None:
        """Run the control loop once; a request during a run queues one more run."""
        if self._lock.locked():
            self._rerun = True
            return
        async with self._lock:
            while True:
                self._rerun = False
                try:
                    await self._async_run_once()
                except Exception:
                    _LOGGER.exception("Control loop failed")
                self._notify()
                if not self._rerun:
                    break

    async def _async_run_once(self) -> None:
        self._refresh_schedule(dt_util.utcnow())

        control_state = self.hass.states.get(self.sources[SRC_CONTROL_POINT])
        if control_state is None or control_state.state in _INVALID:
            self.status = STATUS_UNAVAILABLE
            self.decision = None
            return

        house_limit = int(self.settings[SET_HOUSE_LIMIT])
        discharge_capacity = self._int(SRC_DISCHARGE_CAPACITY)
        charge_capacity = self._int(SRC_CHARGE_CAPACITY)
        inputs = logic.Inputs(
            mode=self.settings[SET_MODE],
            grid_power=self._number(SRC_GRID_POWER) or 0.0,
            battery_power=self._number(SRC_BATTERY_POWER) or 0.0,
            cheap=self.cheap,
            expensive=self.expensive,
            charge_power=int(self.settings[SET_CHARGE_POWER]),
            discharge_power=int(self.settings[SET_DISCHARGE_POWER]),
            house_limit=house_limit,
            current_target=self._int(SRC_TARGET) or 0,
            discharge_capacity=discharge_capacity or logic.DEFAULT_DISCHARGE_CAPACITY,
        )
        decision = logic.decide(inputs)

        if not self.settings[SET_ENABLED]:
            self.status = STATUS_DISABLED
            self.decision = None
            return

        device = logic.DeviceState(
            control_point=logic.control_point_value(control_state.state),
            target=self._int(SRC_TARGET),
            discharge_limit=self._int(SRC_DISCHARGE_LIMIT),
            charge_limit=self._int(SRC_CHARGE_LIMIT),
            charge_capacity=charge_capacity or logic.DEFAULT_CHARGE_CAPACITY,
        )
        for action, value in logic.plan_writes(decision, device):
            await self._async_execute(action, value)
        self.status = decision.step
        self.decision = decision

    async def _async_execute(self, action: str, value: int | str) -> None:
        if action == logic.ACTION_WAIT:
            await asyncio.sleep(float(value))
            return
        if action == logic.ACTION_CONTROL_POINT:
            entity_id = self.sources[SRC_CONTROL_POINT]
            state = self.hass.states.get(entity_id)
            options = state.attributes.get("options") if state else None
            await self.hass.services.async_call(
                "select",
                "select_option",
                {"entity_id": entity_id, "option": logic.control_point_option(str(value), options)},
                blocking=True,
            )
            return
        source = {
            logic.ACTION_TARGET: SRC_TARGET,
            logic.ACTION_DISCHARGE_LIMIT: SRC_DISCHARGE_LIMIT,
            logic.ACTION_CHARGE_LIMIT: SRC_CHARGE_LIMIT,
        }[action]
        _LOGGER.debug("Writing %s = %s", source, value)
        await self.hass.services.async_call(
            "number",
            "set_value",
            {"entity_id": self.sources[source], "value": value},
            blocking=True,
        )
