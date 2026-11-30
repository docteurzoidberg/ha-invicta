"""Invicta button entities."""
from __future__ import annotations

from aiopelletstove import PowerResult
from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import InvictaDataUpdateCoordinator
from .entity import InvictaEntity

CLEAR_ALARM = ButtonEntityDescription(
    key="clear_alarm",
    name="Clear alarm",
    icon="mdi:alarm-light-off-outline",
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Configure button entities."""
    coordinator: InvictaDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([InvictaClearAlarmButton(coordinator, CLEAR_ALARM)])


class InvictaClearAlarmButton(InvictaEntity, ButtonEntity):
    """Clears an alarm; the stove then runs its final cleaning and goes off.

    Available only while the stove is in alarm, the only state it acts in.
    """

    @property
    def available(self) -> bool:
        """Only in alarm."""
        return super().available and self.coordinator.api.data.in_alarm

    async def async_press(self) -> None:
        """Clear the alarm."""
        outcome = await self.async_run(self.coordinator.api.clear_alarm())
        if outcome.result == PowerResult.PENDING:
            raise HomeAssistantError(
                "Nothing sent: the stove has not confirmed the previous on/off command yet"
            )
        if outcome.result == PowerResult.BLOCKED:
            raise HomeAssistantError("Nothing sent: the stove is not in alarm any more")
