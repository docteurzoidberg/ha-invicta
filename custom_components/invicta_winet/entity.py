"""Platform for shared base classes for sensors."""

from __future__ import annotations

from collections.abc import Awaitable
from typing import Any

from aiowinet import PelletStoveError, PowerCommandOutcome, PowerResult
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import ALARM_STATUSES, InvictaDeviceStatus, decode_status
from .coordinator import InvictaDataUpdateCoordinator


class InvictaEntity(CoordinatorEntity[InvictaDataUpdateCoordinator]):
    """Define a generic class for Invicta entities."""

    _attr_attribution = "Data provided by unpublished Winet Control API"
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: InvictaDataUpdateCoordinator,
        description: EntityDescription,
    ) -> None:
        """Class initializer."""
        super().__init__(coordinator=coordinator)
        self.entity_description = description
        # Names are translated (translations/<language>.json, entity.<platform>.<key>) and
        # shown after the device name.
        self._attr_translation_key = description.key
        # The entry is identified by the module's WINET-… identifier (UDP discovery).
        self._attr_unique_id = f"{description.key}_{coordinator.module_id}"
        # Configure the Device Info
        self._attr_device_info = self.coordinator.device_info

    async def async_run(self, command: Awaitable[Any]) -> Any:
        """Run a command, then read the stove; a failure is shown to the user."""
        try:
            result = await command
        except PelletStoveError as err:
            raise HomeAssistantError(f"The stove did not take the command: {err}") from err
        finally:
            await self.coordinator.async_request_refresh()
        return result

    async def async_set_power(self, on: bool) -> None:
        """Turn the stove on or off; tell the user when nothing could be sent."""
        api = self.coordinator.api
        outcome: PowerCommandOutcome = await self.async_run(api.turn_on() if on else api.turn_off())
        if outcome.result == PowerResult.PENDING:
            raise HomeAssistantError(
                "Nothing sent: the stove has not confirmed the previous on/off command yet"
            )
        if (
            outcome.result == PowerResult.BLOCKED
            and on
            and decode_status(int(outcome.state)) in ALARM_STATUSES
        ):
            raise HomeAssistantError(
                "Nothing sent: the stove is in alarm; clear the alarm first (Clear alarm button)"
            )
        if (
            outcome.result == PowerResult.BLOCKED
            and api.data.is_on != on
            and decode_status(int(outcome.state)) is InvictaDeviceStatus.STANDBY
        ):
            raise HomeAssistantError(
                "Nothing sent: the stove is waiting to restart (stand-by mode) and refuses "
                "on/off commands from the Wi-Fi module; use the stove's panel"
            )
        if outcome.result == PowerResult.BLOCKED and api.data.is_on != on:
            status = decode_status(int(outcome.state)).get_message()
            raise HomeAssistantError(
                f"Nothing sent: the stove cannot be turned {'on' if on else 'off'} "
                f"from its current status ({status})"
            )
