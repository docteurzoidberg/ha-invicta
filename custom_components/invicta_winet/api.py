"""Stove data and commands for the entities, on top of the aiowinet library."""

from __future__ import annotations

import asyncio
from enum import Enum
import time

import aiohttp
from aiowinet import (
    PelletStove,
    PelletStoveError,
    PowerCommandOutcome,
    PowerResult,
    StoveState,
)

from .const import LOGGER, MAX_THERMOSTAT_TEMP, MIN_THERMOSTAT_TEMP, WinetProductModel

# Seconds allowed for each request to the module.
REQUEST_TIMEOUT = 10.0

# Seconds between two reads of the module status (firmware version and update flag),
# and before a new attempt when a read failed.
MODULE_STATUS_INTERVAL = 3600.0
MODULE_STATUS_RETRY = 300.0

# Before an on/off command, the status is read, then read again by the library this
# many seconds later, as the module web UI does: the module may serve a stale status
# to a client that reads it rarely.
CONFIRM_READ_GAP = 0.75

# The integration only knows the "params" answers of the Invicta module.
DIALECT = "params"


def clamp(value, valuemin, valuemax):
    """clamp value between min and max"""
    return valuemin if value < valuemin else valuemax if value > valuemax else value


class InvictaDeviceStatus(Enum):  # type: ignore
    """Status Class based on the web-ui"""

    OFF = 0
    WAIT_FOR_FLAME = 1, 2
    POWER_ON = 3
    WORK = 4
    BRAZIER_CLEANING = 5
    FINAL_CLEANING = 6
    STANDBY = 7
    ALARM = 8
    ALARM_MEMORY = 9
    UNKNOWN = -1

    def get_message(self) -> str:
        """Get a message associated with the enum."""
        if self.name == "OFF":
            return "Off"
        if self.name == "WAIT_FOR_FLAME":
            return "Waiting flame"
        if self.name == "POWER_ON":
            return "Power on"
        if self.name == "WORK":
            return "Working"
        if self.name == "BRAZIER_CLEANING":
            return "Brazier cleaning"
        if self.name == "FINAL_CLEANING":
            return "Final cleaning"
        if self.name == "STANDBY":
            return "Waiting to restart"
        if self.name == "ALARM":
            return "Alarm"
        if self.name == "ALARM_MEMORY":
            return "Alarm memory"
        if self.name == "UNKNOWN":
            return "Unknown"
        return f"Unknown status{self.name}"


# Statuses in which the alarm register (3) is meaningful, as in the module web UI.
ALARM_STATUSES = (InvictaDeviceStatus.ALARM, InvictaDeviceStatus.ALARM_MEMORY)


class InvictaDeviceAlarm(Enum):  # type: ignore
    """Winet alarm bits"""

    SMOKE_PROBE_FAILURE = 0
    SMOKE_OVERTEMPERATURE = 1
    EXTRACTOR_MALFUNCTION = 2
    FAILED_IGNITION = 3
    NO_PELLETS = 4
    LACK_OF_PRESSURE = 5
    THERMAL_SAFETY = 6
    OPEN_PELLET_COMPARTMENT = 7

    def get_message(self) -> str:
        """Message of the module web UI (English, msg_alarm_bitN)."""
        return ALARM_MESSAGES[self]


ALARM_MESSAGES = {
    InvictaDeviceAlarm.SMOKE_PROBE_FAILURE: "Smoke probe failure",
    InvictaDeviceAlarm.SMOKE_OVERTEMPERATURE: "Smoke overtemperature",
    InvictaDeviceAlarm.EXTRACTOR_MALFUNCTION: "Extractor malfunction",
    InvictaDeviceAlarm.FAILED_IGNITION: "Failed ignition",
    InvictaDeviceAlarm.NO_PELLETS: "No pellets",
    InvictaDeviceAlarm.LACK_OF_PRESSURE: "Lack of pressure",
    InvictaDeviceAlarm.THERMAL_SAFETY: "Thermal safety",
    InvictaDeviceAlarm.OPEN_PELLET_COMPARTMENT: "Open pellet compartment",
}

# States of the status sensor (enum sensor, translated by Home Assistant): every known status but
# UNKNOWN, which the sensor reports as an unknown state.
STATUS_KEYS = [s.name.lower() for s in InvictaDeviceStatus if s is not InvictaDeviceStatus.UNKNOWN]

# States of the alarms sensor: no alarm, or the first active one, as the module web UI shows it.
NO_ALARM_KEY = "none"
ALARM_KEYS = [NO_ALARM_KEY, *(alarm.name.lower() for alarm in InvictaDeviceAlarm)]

# Room fan (register 55): raw 0..10 means 50..100 % in 5 % steps.
FAN_PERCENT_MIN = 50
FAN_PERCENT_STEP = 5
FAN_RAW_MAX = 10


def fan_raw_to_percent(raw: int) -> int:
    """Room fan raw register value to the percentage shown by the web UI."""
    return FAN_PERCENT_MIN + FAN_PERCENT_STEP * clamp(raw, 0, FAN_RAW_MAX)


def fan_percent_to_raw(percent: float) -> int:
    """Nearest room fan raw value for a percentage; below 50 % gives the minimum."""
    return clamp(round((percent - FAN_PERCENT_MIN) / FAN_PERCENT_STEP), 0, FAN_RAW_MAX)


class InvictaApiData:
    """Stove data as the entities use it, decoded by the library."""

    def __init__(self, host: str):
        """init unset data"""
        self.host = host
        self.signal = 0
        self.name = "unset"
        self.model = WinetProductModel.UNSET
        self.status = InvictaDeviceStatus.UNKNOWN
        self.alarms: list[InvictaDeviceAlarm] = []
        self.temperature_read = 0.0
        self.temperature_set = 0.0
        self.power_set = 0
        self.fan_speed = 0
        # Stand-by mode (register 52), None until read.
        self.standby_mode: bool | None = None
        # Requested state of an on/off command not confirmed by the stove yet.
        self.pending_power: bool | None = None
        # From /ajax/get-status, read once an hour; None until the first read.
        self.firmware_version: str | None = None
        self.firmware_update: bool | None = None

    def update(self, state: StoveState, stove: PelletStove) -> None:
        """Take the values of a state read by the library."""
        if stove.module_signal is not None:
            self.signal = stove.module_signal
        if stove.module_name is not None:
            self.name = stove.module_name
        if stove.module_model is not None:
            model = WinetProductModel.from_number(stove.module_model)
            if model == WinetProductModel.UNKNOWN and self.model != model:
                LOGGER.warning("Unknown module model %s", stove.module_model)
            self.model = model
        self.pending_power = stove.pending_power
        self.status = decode_status(int(state.power_state))
        self.alarms = sorted(
            (
                InvictaDeviceAlarm[alarm.name]
                for alarm in state.alarms or ()
                if alarm.name in InvictaDeviceAlarm.__members__
            ),
            key=lambda alarm: alarm.value,
        )
        if state.air_temperature is not None:
            self.temperature_read = state.air_temperature
        self.temperature_set = state.target_temperature
        self.power_set = state.power_level
        if state.room_fan is not None:
            self.fan_speed = fan_percent_to_raw(state.room_fan)
        self.standby_mode = state.standby_mode

    @property
    def is_on(self) -> bool:
        """Is stove on ?

        Ignition, work, cleaning and waiting to restart (stand-by) count as on, as in the
        module web UI.
        In alarm the stove has stopped burning and waits for the user: it is shown
        off, and only the "Clear alarm" button acts on it. An unknown status is not on.
        """
        return self.status not in (
            InvictaDeviceStatus.OFF,
            InvictaDeviceStatus.UNKNOWN,
            *ALARM_STATUSES,
        )

    @property
    def in_alarm(self) -> bool:
        """Is the stove in alarm, waiting for the alarm to be cleared ?"""
        return self.status in ALARM_STATUSES

    @property
    def shown_on(self) -> bool:
        """On state shown by the switch and the thermostat.

        While an on/off command waits for the stove's confirmation (a minute or
        more), they show the requested state instead of the old one.
        """
        return self.is_on if self.pending_power is None else self.pending_power

    @property
    def is_off(self) -> bool:
        """Is the stove known to be off ?"""
        return self.status == InvictaDeviceStatus.OFF

    @property
    def is_heating(self) -> bool:
        """Is heating ?"""
        return self.status in [InvictaDeviceStatus.WORK]

    @property
    def status_key(self) -> str | None:
        """State of the status sensor: lower-case status name, None when unknown."""
        if self.status is InvictaDeviceStatus.UNKNOWN:
            return None
        return self.status.name.lower()

    @property
    def alarm_keys(self) -> list[str]:
        """Active alarms, in register bit order, as lower-case names."""
        return [alarm.name.lower() for alarm in self.alarms]

    @property
    def alarm_key(self) -> str:
        """State of the alarms sensor: the first active alarm (as the web UI shows), or none."""
        return self.alarm_keys[0] if self.alarms else NO_ALARM_KEY

    @property
    def fan_percentage(self) -> int:
        """Room fan speed in percent (50..100), as shown by the web UI."""
        return fan_raw_to_percent(self.fan_speed)

    @property
    def error_offline(self) -> bool:
        """Is offline ?"""
        return self.status == InvictaDeviceStatus.UNKNOWN

    def _alarm(self, alarm: InvictaDeviceAlarm) -> bool:
        return alarm in self.alarms

    @property
    def alarm_extractor_malfunction(self) -> bool:
        """Alarm bit for extractor malfunction is set ?"""
        return self._alarm(InvictaDeviceAlarm.EXTRACTOR_MALFUNCTION)

    @property
    def alarm_failed_ignition(self) -> bool:
        """Alarm bit for failed ignition is set ?"""
        return self._alarm(InvictaDeviceAlarm.FAILED_IGNITION)

    @property
    def alarm_lack_of_pressure(self) -> bool:
        """Alarm bit for lack of pressure is set ?"""
        return self._alarm(InvictaDeviceAlarm.LACK_OF_PRESSURE)

    @property
    def alarm_no_pellets(self) -> bool:
        """Alarm bit for no pellets is set ?"""
        return self._alarm(InvictaDeviceAlarm.NO_PELLETS)

    @property
    def alarm_open_pellet_compartment(self) -> bool:
        """Alarm bit for open pellet compartment is set ?"""
        return self._alarm(InvictaDeviceAlarm.OPEN_PELLET_COMPARTMENT)

    @property
    def alarm_smoke_overtemp(self) -> bool:
        """Alarm bit for smoke temperature is set ?"""
        return self._alarm(InvictaDeviceAlarm.SMOKE_OVERTEMPERATURE)

    @property
    def alarm_smoke_probe_failure(self) -> bool:
        """Alarm bit for smoke probe failure is set?"""
        return self._alarm(InvictaDeviceAlarm.SMOKE_PROBE_FAILURE)

    @property
    def alarm_thermal_safety(self) -> bool:
        """Alarm bit for thermal safety is set?"""
        return self._alarm(InvictaDeviceAlarm.THERMAL_SAFETY)


def decode_status(code: int) -> InvictaDeviceStatus:
    """Status shown by the integration for a status code of the stove."""
    if code in (1, 2):
        return InvictaDeviceStatus.WAIT_FOR_FLAME
    try:
        return InvictaDeviceStatus(code)
    except ValueError:
        LOGGER.warning("Unknown stove status %s", code)
        return InvictaDeviceStatus.UNKNOWN


class InvictaApiClient:
    """Reads and commands the stove through the aiowinet library."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        host: str,
        request_timeout: float = REQUEST_TIMEOUT,
    ) -> None:
        """init"""
        self.stove_ip = host
        self._data = InvictaApiData(host)
        self._stove = PelletStove(host, session=session, timeout=request_timeout, dialect=DIALECT)
        self._module_status_due = 0.0

    @property
    def data(self) -> InvictaApiData:
        """Returns decoded data from api raw data"""
        return self._data

    @property
    def stove(self) -> PelletStove:
        """The library client."""
        return self._stove

    async def poll(self) -> None:
        """Read the stove state (preferences, then runtime) and, hourly, the module status."""
        state = await self._stove.async_get_state()
        self._data.update(state, self._stove)
        if time.monotonic() >= self._module_status_due:
            await self._read_module_status()

    async def _read_module_status(self) -> None:
        """Read the firmware version and update flag; a failure only delays the next read."""
        # Set before the request, so that a concurrent poll does not read it twice.
        self._module_status_due = time.monotonic() + MODULE_STATUS_RETRY
        try:
            info = await self._stove.async_get_module_info()
        except PelletStoveError as exc:
            LOGGER.debug("Reading the module status failed: %s", exc)
            return
        self._module_status_due = time.monotonic() + MODULE_STATUS_INTERVAL
        self._data.firmware_version = info.firmware_version
        self._data.firmware_update = info.firmware_update
        LOGGER.debug(
            "Module firmware %s, update available: %s",
            info.firmware_version,
            info.firmware_update,
        )

    async def set_fan_speed(self, value):
        """Set the room fan raw value (0..10 = 50..100 %)."""
        percent = fan_raw_to_percent(clamp(int(value), 0, FAN_RAW_MAX))
        LOGGER.debug("Set room fan to %s %%", percent)
        await self._stove.async_set_room_fan(percent)

    async def set_power(self, value):
        """Set the power level, within the web UI bounds (2 to 5)."""
        value = clamp(int(value), 2, 5)
        LOGGER.debug("Set power to %s", value)
        await self._stove.async_set_power_level(value)

    async def set_temperature(self, value: float):
        """Set the set point, within the web UI bounds, rounded to 0.5 degC."""
        value = clamp(float(value), MIN_THERMOSTAT_TEMP, MAX_THERMOSTAT_TEMP)
        LOGGER.debug("Set temperature to %s", value)
        await self._stove.async_set_target_temperature(round(value * 2) / 2)

    async def set_standby_mode(self, enabled: bool) -> None:
        """Enable or disable the stand-by mode."""
        LOGGER.debug("Set stand-by mode to %s", enabled)
        await self._stove.async_set_standby_mode(enabled)

    async def turn_on(self) -> PowerCommandOutcome:
        """Turn the stove on (the library sends the toggle only when it is off)."""
        await self._fresh_status()
        return await self._set_power(True)

    async def turn_off(self) -> PowerCommandOutcome:
        """Turn the stove off; in alarm, nothing is sent (see clear_alarm)."""
        await self._fresh_status()
        return await self._set_power(False)

    async def clear_alarm(self) -> PowerCommandOutcome:
        """Clear an alarm: the stove then runs its final cleaning and goes off.

        The library sends the on/off toggle only when it reads an alarm status.
        """
        await self._fresh_status()
        outcome = await self._stove.async_clear_alarm()
        self._log_outcome("Clear alarm", outcome)
        return outcome

    async def _set_power(self, on: bool) -> PowerCommandOutcome:
        outcome = await self._stove.async_set_power(on)
        self._log_outcome("Turn on" if on else "Turn off", outcome)
        return outcome

    async def _fresh_status(self) -> InvictaDeviceStatus:
        """Read the status, then wait, so that the library's own read before the
        command is a second, fresh one (as the module web UI reads it twice)."""
        profile = self._stove.profile
        assert profile is not None  # the dialect is forced, so is its profile
        self._data.status = decode_status(int(await self._stove.async_read(profile.power_state)))
        await asyncio.sleep(CONFIRM_READ_GAP)
        return self._data.status

    def _log_outcome(self, what: str, outcome: PowerCommandOutcome) -> None:
        status = decode_status(int(outcome.state)).get_message()
        if outcome.result == PowerResult.TOGGLED:
            LOGGER.debug("%s: command sent (status %s)", what, status)
        elif outcome.result == PowerResult.PENDING:
            LOGGER.warning(
                "%s ignored: the previous on/off command is not confirmed by the stove yet",
                what,
            )
        else:
            LOGGER.info("%s ignored: the stove status is %s", what, status)
