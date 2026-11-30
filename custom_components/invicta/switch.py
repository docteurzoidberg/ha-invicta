"""Define switch func."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import InvictaApiData
from .coordinator import InvictaConfigEntry
from .entity import InvictaEntity


@dataclass()
class InvictaSwitchRequiredKeysMixin:
    """Mixin for required keys."""

    value_fn: Callable[[InvictaApiData], bool]


@dataclass
class InvictaSwitchEntityDescription(SwitchEntityDescription, InvictaSwitchRequiredKeysMixin):
    """Describes a switch entity."""


INVICTA_SWITCHES: tuple[InvictaSwitchEntityDescription, ...] = (
    InvictaSwitchEntityDescription(
        key="on_off",
        name="Turn On",
        # A command waiting for the stove's confirmation shows the requested state.
        value_fn=lambda data: data.shown_on,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: InvictaConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Configure switch entities."""
    coordinator = entry.runtime_data

    async_add_entities(
        InvictaSwitch(coordinator=coordinator, description=description)
        for description in INVICTA_SWITCHES
    )


class InvictaSwitch(InvictaEntity, SwitchEntity):
    """Define an Invicta Switch."""

    entity_description: InvictaSwitchEntityDescription

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn on the switch."""
        await self.async_set_power(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn off the switch."""
        await self.async_set_power(False)

    @property
    def is_on(self) -> bool | None:
        """Return the on state."""
        return self.entity_description.value_fn(self.coordinator.api.data)
