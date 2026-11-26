"""The Invicta integration."""
from __future__ import annotations

import asyncio
from datetime import timedelta

from aiohttp import ClientConnectionError

from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN, LOGGER
from .api import InvictaApiData, InvictaApiClient

# Entities become unavailable after this many consecutive failed polls. The polling
# loop waits longer after each failure (5, 10, 20 s...), so this is about 35 s.
UNAVAILABLE_AFTER_FAILURES = 3

# Seconds allowed for the first poll (two requests).
FIRST_POLL_TIMEOUT = 25


class InvictaDataUpdateCoordinator(DataUpdateCoordinator[InvictaApiData]):
    """Class to manage the polling of the fireplace API."""

    def __init__(
        self,
        hass: HomeAssistant,
        api: InvictaApiClient,
    ) -> None:
        """Initialize the Coordinator."""
        super().__init__(
            hass,
            LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=2),
        )
        self._api = api
        self._polling_started = False

    async def _async_update_data(self) -> InvictaApiData:

        if not self._polling_started:
            # First refresh: poll once here so that entities never get uninitialized
            # data, then hand over to the background loop, which polls one period
            # later and handles retries (even if this first poll failed).
            self._polling_started = True
            try:
                async with asyncio.timeout(FIRST_POLL_TIMEOUT):
                    await self._api.poll()
            except (ConnectionError, ClientConnectionError, TimeoutError) as exception:
                await self._api.start_background_polling(wait_first=True)
                raise UpdateFailed(f"First poll failed: {exception}") from exception
            await self._api.start_background_polling(wait_first=True)

        LOGGER.debug("Failure Count %d", self._api.failed_poll_attempts)
        if self._api.failed_poll_attempts >= UNAVAILABLE_AFTER_FAILURES:
            raise UpdateFailed(
                f"{self._api.failed_poll_attempts} consecutive polling failures"
            )

        return self._api.data

    @property
    def read_api(self) -> InvictaApiClient:
        """Return the Status API pointer."""
        return self._api

    @property
    def control_api(self) -> InvictaApiClient:
        """Return the control API."""
        return self._api

    @property
    def device_info(self) -> DeviceInfo:
        # DRZOID: how to get the sw version?
        """Return the device info."""
        return DeviceInfo(
            manufacturer="Invicta",
            model="Fontica 8",
            name=self.read_api.data.name,
            identifiers={("Invicta", f"{self.read_api.data.model}]")},
            sw_version="1.0",
            configuration_url=f"http://{self._api.stove_ip}/",
        )
