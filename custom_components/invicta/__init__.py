"""Invicta pellet stoves fitted with a WiNET Control module.

For more details about this integration, please refer to
https://github.com/docteurzoidberg/ha-invicta
"""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import InvictaApiClient
from .const import CONF_HOST, PLATFORMS
from .coordinator import InvictaConfigEntry, InvictaDataUpdateCoordinator


async def async_setup_entry(hass: HomeAssistant, entry: InvictaConfigEntry) -> bool:
    """Set up a stove; retried by Home Assistant while the module does not answer."""
    api = InvictaApiClient(async_get_clientsession(hass), entry.data[CONF_HOST])
    coordinator = InvictaDataUpdateCoordinator(hass, entry, api)
    # Raises ConfigEntryNotReady when the first read fails.
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: InvictaConfigEntry) -> bool:
    """Unload a stove."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
