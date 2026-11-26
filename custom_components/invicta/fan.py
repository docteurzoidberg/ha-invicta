"""Room ventilation fan of the Invicta stove."""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.fan import (
    FanEntity,
    FanEntityDescription,
    FanEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, LOGGER
from .coordinator import InvictaDataUpdateCoordinator
from .entity import InvictaEntity
from .api import FAN_PERCENT_STEP, InvictaApiClient, InvictaApiData, fan_percent_to_raw


@dataclass
class InvictaFanRequiredKeysMixin:
    """Required keys for fan entity."""

    set_fn: Callable[[InvictaApiClient, int], Awaitable]
    value_fn: Callable[[InvictaApiData], bool]


@dataclass
class InvictaFanEntityDescription(FanEntityDescription, InvictaFanRequiredKeysMixin):
    """Describes a fan entity."""


INVICTA_FANS: tuple[InvictaFanEntityDescription, ...] = (
    InvictaFanEntityDescription(
        key="fan",
        name="Room ventilation Fan",
        has_entity_name=True,
        set_fn=lambda control_api, speed: control_api.set_fan_speed(value=speed),
        value_fn=lambda data: True,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the fan"""
    coordinator: InvictaDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]

    async_add_entities(
        InvictaFan(coordinator=coordinator, description=description)
        for description in INVICTA_FANS
    )


class InvictaFan(InvictaEntity, FanEntity):
    """Room ventilation fan: 50 to 100 % in 5 % steps (register 55).

    The stove has no way to stop this fan from here, so the entity is always on
    and cannot be turned off.
    """

    entity_description: InvictaFanEntityDescription
    _attr_supported_features = FanEntityFeature.SET_SPEED | FanEntityFeature.TURN_ON
    # 5 % steps over 0..100: a request below 50 % sets the minimum (50 %).
    _attr_speed_count = 100 // FAN_PERCENT_STEP

    @property
    def is_on(self) -> bool:
        """The room fan cannot be switched off from the module."""
        return True

    @property
    def percentage(self) -> int | None:
        """Return the fan percentage shown by the web UI (50..100)."""
        return self.coordinator.read_api.data.fan_percentage

    async def async_set_percentage(self, percentage: int) -> None:
        """Set the speed percentage of the fan."""
        raw = fan_percent_to_raw(percentage)
        LOGGER.debug("Setting fan to %s %% (raw %d)", percentage, raw)
        await self.entity_description.set_fn(self.coordinator.control_api, raw)
        await self.coordinator.async_request_refresh()

    async def async_turn_on(
        self,
        percentage: int | None = None,
        preset_mode: str | None = None,
        **kwargs: Any,
    ) -> None:
        """The fan is always on: only apply a requested percentage."""
        if percentage is not None:
            await self.async_set_percentage(percentage)
