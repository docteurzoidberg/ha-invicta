"""API Client."""
import asyncio
from asyncio import Task
from enum import Enum
import time
import aiohttp

from custom_components.invicta.winet.exceptions import WinetError, WinetResponseError
from custom_components.invicta.winet.model import WinetGetRegisterResult
from custom_components.invicta.winet.winet import REQUEST_TIMEOUT, WinetAPILocal
from custom_components.invicta.winet.const import (
    WinetRegister,
    WinetRegisterKey,
    WinetRegisterCategory,
    WinetProductModel,
)

from .const import LOGGER, MAX_THERMOSTAT_TEMP, MIN_THERMOSTAT_TEMP


# Longest wait between two polling attempts while the module keeps failing.
MAX_RETRY_DELAY = 60.0

# Seconds between two reads of the module status (firmware version and update flag),
# and before a new attempt when a read failed.
MODULE_STATUS_INTERVAL = 3600.0
MODULE_STATUS_RETRY = 300.0

# Seconds during which a new 022 toggle is refused while the status has not changed
# since the last one: 022 flips on/off, so a second press could undo the first. Some
# boards show the effect of a toggle only a minute or more later.
TOGGLE_SETTLE_SECONDS = 120.0

# Before a toggle, the status is read twice this many seconds apart, as the module web
# UI does: the module may serve a stale status to a client that reads it rarely.
CONFIRM_READ_GAP = 0.75

# Consecutive category 2 answers without the status register before the status is
# reported as unknown.
MISSING_STATUS_LIMIT = 3


def clamp(value, valuemin, valuemax):
    """clamp value between min and max"""
    return valuemin if value < valuemin else valuemax if value > valuemax else value


def retry_delay(base_delay: float, failures: int) -> float:
    """Delay before the next polling attempt: doubles with each failure, capped."""
    return min(base_delay * 2 ** (failures - 1), MAX_RETRY_DELAY)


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
            return "Brazzier cleaning"
        if self.name == "FINAL_CLEANING":
            return "Final cleaning"
        if self.name == "STANDBY":
            return "Standby"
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

# Text of the alarms sensor when no alarm is active.
NO_ALARM_TEXT = "No alarm"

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
    """Usable api data for the home assistant integration"""

    def __init__(self, host: str):
        """init unset data"""
        self._rawdata = WinetGetRegisterResult()
        self.signal = self._rawdata.signal
        self.name = self._rawdata.name
        self.host = host
        self.model = WinetProductModel(self._rawdata.model).get_message()
        self.status = InvictaDeviceStatus.UNKNOWN
        self.alarms = []
        self.temperature_read = 0.0
        self.temperature_set = 0.0
        self.power_set = 0
        self.fan_speed = 0
        # From /ajax/get-status, read once an hour; None until the first read.
        self.firmware_version: str | None = None
        self.firmware_update: bool | None = None

    def update(self, newdata: WinetGetRegisterResult, decode: bool = True):
        """Update or add data to rawdata"""

        # convert actual data to dict
        newparamsdict = {}
        for oldparam in self._rawdata.params:
            key = oldparam[0]
            value = oldparam[1]
            newparamsdict[key] = value

        # overwrite or add new key/values
        for newparam in newdata.params:
            key = newparam[0]
            value = newparam[1]
            newparamsdict[key] = value

        # convert back to list of int,int
        newparams = []
        for key, val in newparamsdict.items():
            newparams.append([key, val])

        # update class data
        self._rawdata.params = newparams
        self._rawdata.cat = newdata.cat
        self._rawdata.signal = newdata.signal
        self._rawdata.bk = newdata.bk
        self._rawdata.authLevel = newdata.authLevel
        self._rawdata.model = newdata.model
        self._rawdata.name = newdata.name

        if decode:
            self.signal = newdata.signal
            self.name = newdata.name
            self.model = WinetProductModel(newdata.model)
            self._decode_status()
            self._decode_alarms()
            self._decode_temperature_read()
            self._decode_temperature_set()
            self._decode_power_set()
            self._decode_fan_speed()

    def forget_register(self, registerid: WinetRegister) -> None:
        """Drop a register's last known value, so that it decodes as missing."""
        self._rawdata.params = [p for p in self._rawdata.params if p[0] != registerid.value]
        if registerid == WinetRegister.STATUS:
            self._decode_status()
            self._decode_alarms()

    def _get_register_value(self, registerid: WinetRegister) -> int | None:
        """Return a register's last known raw value, or None if it was never received."""
        for param in self._rawdata.params:
            if param[0] == registerid.value:
                return param[1]
        LOGGER.debug("Register %s not received yet", registerid.value)
        return None

    def _decode_status(self) -> None:
        """Decode status register; missing or unknown values decode to UNKNOWN."""
        status = self._get_register_value(WinetRegister.STATUS)
        if status is None:
            self.status = InvictaDeviceStatus.UNKNOWN
        elif status in (1, 2):
            self.status = InvictaDeviceStatus.WAIT_FOR_FLAME
        else:
            try:
                self.status = InvictaDeviceStatus(status)
            except ValueError:
                LOGGER.warning("Unknown stove status %s", status)
                self.status = InvictaDeviceStatus.UNKNOWN

    def _decode_alarms(self) -> None:
        """Decode the alarm register into individual alarms, from scratch at every read.

        Like the module web UI, the register is only meaningful in the alarm states
        (8 and 9): outside them, no alarm is reported.
        """
        alarms: list[InvictaDeviceAlarm] = []
        if self.status in ALARM_STATUSES:
            alarmsbyte = self._get_register_value(WinetRegister.ALARMS_BITS)
            LOGGER.debug("Alarm byte value is %s", alarmsbyte)
            if alarmsbyte is not None and alarmsbyte >= 0:
                alarms = [InvictaDeviceAlarm(i) for i in range(8) if alarmsbyte >> i & 1]
        self.alarms = alarms

    def _decode_temperature_read(self) -> None:
        """
        Decodes Temperature read register
        reg. value is two time the temperature in celsius
        """
        param = self._get_register_value(WinetRegister.TEMPERATURE_READ)
        if param is not None:
            self.temperature_read = param / 2

    def _decode_temperature_set(self) -> None:
        """
        Decodes Temperature set register
        reg. value is two time the temperature in celsius
        """
        param = self._get_register_value(WinetRegister.TEMPERATURE_SET)
        if param is not None:
            self.temperature_set = param / 2

    def _decode_power_set(self) -> None:
        """Power set"""
        param = self._get_register_value(WinetRegister.POWER_SET)
        if param is not None:
            self.power_set = param

    def _decode_fan_speed(self) -> None:
        """Room vent fan speed"""
        param = self._get_register_value(WinetRegister.FAN_SPEED)
        if param is not None:
            self.fan_speed = param

    @property
    def is_on(self) -> bool:
        """Is stove on ?

        As in the module web UI, only status 0 is off: ignition, work, cleaning,
        stand-by and the alarm states all count as on. An unknown status is not on.
        """
        return self.status not in (InvictaDeviceStatus.OFF, InvictaDeviceStatus.UNKNOWN)

    @property
    def is_off(self) -> bool:
        """Is the stove known to be off ?"""
        return self.status == InvictaDeviceStatus.OFF

    @property
    def is_heating(self) -> bool:
        """Is heating ?"""
        return self.status in [InvictaDeviceStatus.WORK]

    @property
    def alarms_text(self) -> str:
        """Active alarms, in register bit order (the web UI shows the first one)."""
        if not self.alarms:
            return NO_ALARM_TEXT
        return ", ".join(alarm.get_message() for alarm in sorted(self.alarms, key=lambda a: a.value))

    @property
    def fan_percentage(self) -> int:
        """Room fan speed in percent (50..100), as shown by the web UI."""
        return fan_raw_to_percent(self.fan_speed)

    @property
    def error_offline(self) -> bool:
        """Is offline ?"""
        # TODO: another way to check if offline ???
        return self.status == InvictaDeviceStatus.UNKNOWN

    @property
    def alarm_extractor_malfunction(self) -> bool:
        """Alarm bit for extractor malfunction is set ?"""
        return InvictaDeviceAlarm.EXTRACTOR_MALFUNCTION in self.alarms

    @property
    def alarm_failed_ignition(self) -> bool:
        """Alarm bit for failed ignition is set ?"""
        return InvictaDeviceAlarm.FAILED_IGNITION in self.alarms

    @property
    def alarm_lack_of_pressure(self) -> bool:
        """.alarm bit for lack of pressure is set ?"""
        return InvictaDeviceAlarm.LACK_OF_PRESSURE in self.alarms

    @property
    def alarm_no_pellets(self) -> bool:
        """Alarm bit for no pellets is set ?"""
        return InvictaDeviceAlarm.NO_PELLETS in self.alarms

    @property
    def alarm_open_pellet_compartment(self) -> bool:
        """Alarm bit for open pellet compartment is set ?"""
        return InvictaDeviceAlarm.OPEN_PELLET_COMPARTMENT in self.alarms

    @property
    def alarm_smoke_overtemp(self) -> bool:
        """Alarm bit for smoke temperature is set ?"""
        return InvictaDeviceAlarm.SMOKE_OVERTEMPERATURE in self.alarms

    @property
    def alarm_smoke_probe_failure(self) -> bool:
        """Alarm bit for smoke probe failure is set?"""
        return InvictaDeviceAlarm.SMOKE_PROBE_FAILURE in self.alarms

    @property
    def alarm_thermal_safety(self) -> bool:
        """Alarm bit for thermal safety is set?"""
        return InvictaDeviceAlarm.THERMAL_SAFETY in self.alarms


class InvictaApiClient:
    """Invicta api client. use winet control api polling as backend"""

    failed_poll_attempts = 0
    is_polling_in_background = False
    stove_ip = ""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        host: str,
        request_timeout: float = REQUEST_TIMEOUT,
    ) -> None:
        """init"""
        self._host = host
        self._session = session
        self._data = InvictaApiData(host)
        self._winetclient = WinetAPILocal(session, host, timeout=request_timeout)
        self._should_poll_in_background = False
        self._bg_task: Task | None = None
        self._toggle_sent_at: float | None = None
        self._module_status_due = 0.0
        self._warned_uninitialized = False
        self._missing_status_reads = 0
        self._warned_categories: set[tuple[int, int]] = set()
        self._toggle_status: InvictaDeviceStatus | None = None

        self.stove_ip = host
        self.is_polling_in_background = False
        self.failed_poll_attempts = 0

    @property
    def data(self) -> InvictaApiData:
        """Returns decoded data from api raw data"""
        if self._data.name == "unset" and not self._warned_uninitialized:
            self._warned_uninitialized = True
            LOGGER.warning("Returning uninitialized poll data")
        return self._data

    def log_status(self) -> None:
        """Log a status message."""
        LOGGER.info(
            "InvictaApiClient Status\n\tfailed_polls\t[%d]\n\tBG_Running\t[%s]\n\tBG_ShouldRun\t[%s]",
            self.failed_poll_attempts,
            self.is_polling_in_background,
            self._should_poll_in_background,
        )

    async def start_background_polling(
        self, minimum_wait_in_seconds: float = 5, wait_first: bool = False
    ) -> None:
        """Start the background polling loop (once).

        With wait_first, the first poll happens after one period: use it when a poll
        was just made, so that the module is not polled twice in a row.
        """
        if not self._should_poll_in_background:
            self._should_poll_in_background = True
            LOGGER.info("Starting background polling every %ss", minimum_wait_in_seconds)

            self._bg_task = asyncio.create_task(
                self.__background_poll(minimum_wait_in_seconds, wait_first),
                name="background_polling",
            )

    async def async_stop_background_polling(self) -> bool:
        """Stop background polling and wait for it to end - return whether it was running."""
        self._should_poll_in_background = False
        task, self._bg_task = self._bg_task, None
        if task is None or task.done():
            return False
        task.cancel()
        LOGGER.info("Stopping background polling")
        try:
            await task
        except asyncio.CancelledError:
            pass
        return True

    async def __background_poll(
        self, minimum_wait_in_seconds: float = 5, wait_first: bool = False
    ) -> None:
        """Poll forever; on errors, wait longer between attempts (up to MAX_RETRY_DELAY)."""
        LOGGER.debug("__background_poll:: Function Called")

        self.failed_poll_attempts = 0

        self.is_polling_in_background = True
        try:
            if wait_first:
                await asyncio.sleep(minimum_wait_in_seconds)
            while self._should_poll_in_background:
                start = time.monotonic()
                try:
                    await self.poll()
                except asyncio.CancelledError:
                    raise
                except Exception as exc:  # noqa: BLE001 - the loop must never die
                    self.failed_poll_attempts += 1
                    delay = retry_delay(minimum_wait_in_seconds, self.failed_poll_attempts)
                    if self.failed_poll_attempts == 1:
                        LOGGER.warning("Polling the stove failed, retrying: %s", exc)
                    else:
                        LOGGER.debug(
                            "Polling failed [x%d], next attempt in %.1fs: %s",
                            self.failed_poll_attempts,
                            delay,
                            exc,
                        )
                    await asyncio.sleep(delay)
                    continue

                if self.failed_poll_attempts:
                    LOGGER.info(
                        "Polling the stove works again after %d failures",
                        self.failed_poll_attempts,
                    )
                self.failed_poll_attempts = 0
                await asyncio.sleep(max(0.0, minimum_wait_in_seconds - (time.monotonic() - start)))
        finally:
            self.is_polling_in_background = False
            LOGGER.info("__background_poll:: Background polling disabled.")

    async def set_fan_speed(self, value):
        """Set the room fan raw value (0..10 = 50..100 %)."""
        value = clamp(int(value), 0, FAN_RAW_MAX)
        LOGGER.debug(f"Set fan speed to {value}")
        await self._winetclient.set_register(WinetRegister.FAN_SPEED, value)

    async def set_power(self, value):
        """Send set register with key=002&memory=1&regId=51&value={value}"""
        # ui's min value is 2 and maximum is 5
        value = clamp(int(value), 2, 5)
        LOGGER.debug(f"Set power to {value}")
        await self._winetclient.set_register(WinetRegister.POWER_SET, value)

    async def set_temperature(self, value: float):
        """Write the set point to register 50 (0.5 degC steps), within the web UI bounds."""
        value = clamp(float(value), MIN_THERMOSTAT_TEMP, MAX_THERMOSTAT_TEMP)
        LOGGER.debug("Set temperature to %s", value)
        await self._winetclient.set_register(WinetRegister.TEMPERATURE_SET, round(value * 2))

    async def turn_on(self):
        """Turn on the stove (022 is a toggle: only sent when a fresh read shows it off)."""
        await self._refresh_status()
        if not self.data.is_off:
            LOGGER.info("Turn on ignored: the stove status is %s", self.data.status.get_message())
            return
        LOGGER.debug("Turn stove on")
        await self._send_toggle()

    async def turn_off(self):
        """Turn off the stove (022 is a toggle: never sent while the status is unknown).

        The status is read again first. Nothing is sent during the final cleaning: the
        stove is already shutting down, and a toggle could start it again.
        """
        await self._refresh_status()
        if not self.data.is_on or self.data.status == InvictaDeviceStatus.FINAL_CLEANING:
            LOGGER.info("Turn off ignored: the stove status is %s", self.data.status.get_message())
            return
        LOGGER.debug("Turn stove off")
        await self._send_toggle()

    async def _refresh_status(self) -> None:
        """Read category 2 twice, CONFIRM_READ_GAP apart, so that the status is fresh."""
        await self._read_runtime()
        await asyncio.sleep(CONFIRM_READ_GAP)
        await self._read_runtime()

    def _toggle_pending(self) -> bool:
        """Was a toggle sent recently, with no status change seen since?"""
        return (
            self._toggle_sent_at is not None
            and time.monotonic() - self._toggle_sent_at < TOGGLE_SETTLE_SECONDS
            and self.data.status == self._toggle_status
        )

    async def _send_toggle(self) -> None:
        """Send the 022 on/off toggle, unless the previous one has not been seen yet."""
        if self._toggle_pending():
            LOGGER.warning(
                "On/off command ignored: the previous one was sent %.0fs ago and the stove "
                "status has not changed yet",
                time.monotonic() - self._toggle_sent_at,
            )
            return
        self._toggle_sent_at = time.monotonic()
        self._toggle_status = self.data.status
        await self._winetclient.get_registers(WinetRegisterKey.CHANGE_STATUS)

    async def poll(self) -> None:
        """Poll the Winet module locally (runtime and preferences categories)."""
        await self._read_runtime(decode=False)
        result = await self._read_category(WinetRegisterCategory.POLL_CATEGORY_11)
        self._data.update(newdata=result)
        if time.monotonic() >= self._module_status_due:
            await self._read_module_status()

    async def _read_module_status(self) -> None:
        """Read the firmware version and update flag; a failure only delays the next read."""
        # Set before the request, so that a concurrent poll does not read it twice.
        self._module_status_due = time.monotonic() + MODULE_STATUS_RETRY
        try:
            status = await self._winetclient.get_status()
        except WinetError as exc:
            LOGGER.debug("Reading the module status failed: %s", exc)
            return
        self._module_status_due = time.monotonic() + MODULE_STATUS_INTERVAL
        version = status.get("fwVer")
        self._data.firmware_version = str(version) if version is not None else None
        update = status.get("fwUpdate")
        self._data.firmware_update = update if isinstance(update, bool) else None
        LOGGER.debug(
            "Module firmware %s, update available: %s",
            self._data.firmware_version,
            self._data.firmware_update,
        )

    async def _read_runtime(self, decode: bool = True) -> None:
        """Read category 2 (status, temperatures, power, alarms) into the data.

        Without the status register, the last known status is kept, but only for
        MISSING_STATUS_LIMIT answers in a row: then the status becomes unknown.
        """
        result = await self._read_category(WinetRegisterCategory.POLL_CATEGORY_2)
        if any(param[0] == WinetRegister.STATUS.value for param in result.params):
            self._missing_status_reads = 0
        else:
            self._missing_status_reads += 1
            if self._missing_status_reads == 1:
                LOGGER.warning("The module answered without the stove status register")
            if self._missing_status_reads >= MISSING_STATUS_LIMIT:
                self._data.forget_register(WinetRegister.STATUS)
        self._data.update(newdata=result, decode=decode)

    async def _read_category(self, category: WinetRegisterCategory) -> WinetGetRegisterResult:
        """Read one register category; a command acknowledgement instead of registers is an error."""
        result = await self._winetclient.get_registers(WinetRegisterKey.POLL_DATA, category)
        if result is None:
            raise WinetResponseError(f"No registers in the answer for category {category.value}")
        if result.cat != category.value and (category.value, result.cat) not in self._warned_categories:
            self._warned_categories.add((category.value, result.cat))
            LOGGER.warning(
                "The module answered category %s when category %s was read", result.cat, category.value
            )
        return result
