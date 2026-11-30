"""The Invicta integration."""

from __future__ import annotations

from datetime import timedelta

from aiopelletstove import PelletStoveError
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import InvictaApiClient, InvictaApiData
from .const import DOMAIN, LOGGER

# Seconds between two reads of the stove.
POLL_INTERVAL = 5.0

# Longest wait between two reads while the module keeps failing.
MAX_RETRY_DELAY = 60.0

# Entities become unavailable after this many consecutive failed reads. Reads are
# spaced more after each failure (5, 10, 20 s...), so this is about 35 s.
UNAVAILABLE_AFTER_FAILURES = 3


def retry_delay(base_delay: float, failures: int) -> float:
    """Delay before the next read: doubles with each failure, capped."""
    return min(base_delay * 2 ** (failures - 1), MAX_RETRY_DELAY)


type InvictaConfigEntry = ConfigEntry[InvictaDataUpdateCoordinator]


class InvictaDataUpdateCoordinator(DataUpdateCoordinator[InvictaApiData]):
    """Reads the stove at a fixed rhythm; the only place that polls it."""

    config_entry: InvictaConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: InvictaConfigEntry,
        api: InvictaApiClient,
    ) -> None:
        """Initialize the Coordinator."""
        super().__init__(
            hass,
            LOGGER,
            config_entry=config_entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=POLL_INTERVAL),
        )
        self._api = api
        self.failed_poll_attempts = 0

    async def _async_update_data(self) -> InvictaApiData:
        """Read the stove; keep the last values through a few failed reads."""
        try:
            await self._api.poll()
        except PelletStoveError as exc:
            self.failed_poll_attempts += 1
            delay = retry_delay(POLL_INTERVAL, self.failed_poll_attempts)
            self.update_interval = timedelta(seconds=delay)
            if self.failed_poll_attempts == 1:
                LOGGER.warning("Reading the stove failed, retrying: %s", exc)
            else:
                LOGGER.debug(
                    "Reading failed [x%d], next attempt in %.0fs: %s",
                    self.failed_poll_attempts,
                    delay,
                    exc,
                )
            if self.data is None or self.failed_poll_attempts >= UNAVAILABLE_AFTER_FAILURES:
                raise UpdateFailed(
                    f"{self.failed_poll_attempts} consecutive failed reads: {exc}"
                ) from exc
            return self.data

        if self.failed_poll_attempts:
            LOGGER.info(
                "Reading the stove works again after %d failures", self.failed_poll_attempts
            )
        self.failed_poll_attempts = 0
        self.update_interval = timedelta(seconds=POLL_INTERVAL)
        return self._api.data

    @property
    def api(self) -> InvictaApiClient:
        """The stove client: data and commands."""
        return self._api

    @property
    def module_id(self) -> str:
        """WINET-… identifier of the module, the unique ID of the entry."""
        assert self.config_entry.unique_id is not None
        return self.config_entry.unique_id

    @property
    def device_info(self) -> DeviceInfo:
        """Return the device info."""
        return DeviceInfo(
            manufacturer="Invicta",
            model="Fontica 8",
            name=self.api.data.name,
            identifiers={(DOMAIN, self.module_id)},
            serial_number=self.module_id,
            sw_version=self.api.data.firmware_version,
            configuration_url=f"http://{self._api.stove_ip}/",
        )
