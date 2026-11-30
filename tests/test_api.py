"""High-level API on the aiopelletstove library: decoding, commands, polling.

Known bugs from the 2026-11-26 review are first demonstrated by xfail(strict=True)
tests (see the correction plan); the marker is removed when the bug is fixed.
"""

from datetime import timedelta
from types import SimpleNamespace

from aiopelletstove import PelletStoveError
from homeassistant.helpers.update_coordinator import UpdateFailed
import pytest

from custom_components.invicta_winet.api import (
    InvictaApiClient,
    InvictaDeviceAlarm,
    InvictaDeviceStatus,
)
from custom_components.invicta_winet.coordinator import (
    UNAVAILABLE_AFTER_FAILURES,
    InvictaDataUpdateCoordinator,
    retry_delay,
)

from .fake_winet import FakeWinet


def commands(fake: FakeWinet) -> list[dict[str, str]]:
    """Requests other than register reads."""
    return [r.form for r in fake.requests if r.form.get("key") != "020"]


# ----- decoding -----


async def test_poll_decodes_registers(api: InvictaApiClient, fake: FakeWinet) -> None:
    """One poll reads categories 11 then 2 (status last) and decodes the main values."""
    await api.poll()

    data = api.data
    assert [r.form.get("category") for r in fake.requests_to("/ajax/get-registers")] == ["11", "2"]
    assert data.temperature_read == 19.0
    assert data.temperature_set == 20.5
    assert data.power_set == 2
    assert data.fan_speed == 10
    assert data.status == InvictaDeviceStatus.STANDBY
    assert data.name == "NO NAME"


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (0, InvictaDeviceStatus.OFF),
        (1, InvictaDeviceStatus.WAIT_FOR_FLAME),
        (2, InvictaDeviceStatus.WAIT_FOR_FLAME),
        (3, InvictaDeviceStatus.POWER_ON),
        (4, InvictaDeviceStatus.WORK),
        (5, InvictaDeviceStatus.BRAZIER_CLEANING),
        (6, InvictaDeviceStatus.FINAL_CLEANING),
        (7, InvictaDeviceStatus.STANDBY),
        (8, InvictaDeviceStatus.ALARM),
        (9, InvictaDeviceStatus.ALARM_MEMORY),
    ],
)
async def test_status_decoding(
    api: InvictaApiClient, fake: FakeWinet, status: int, expected: InvictaDeviceStatus
) -> None:
    """Every status value of the web UI (0 to 9) is decoded."""
    fake.registers[2] = status
    await api.poll()
    assert api.data.status == expected


@pytest.mark.parametrize(
    ("status", "on", "alarm"),
    [(0, False, False)]
    + [(status, True, False) for status in range(1, 8)]
    + [(8, False, True), (9, False, True)],
)
async def test_is_on_per_status(
    api: InvictaApiClient, fake: FakeWinet, status: int, on: bool, alarm: bool
) -> None:
    """Statuses 1 to 7 are on; in alarm (8, 9) the stove is shown off, but is not off."""
    fake.registers[2] = status
    await api.poll()
    assert api.data.is_on is on
    assert api.data.in_alarm is alarm
    assert api.data.is_off is (status == 0)


async def test_unknown_status_is_neither_on_nor_off(api: InvictaApiClient, fake: FakeWinet) -> None:
    """An unknown status must not be shown as on, nor allow the 022 toggle."""
    fake.registers[2] = 42
    await api.poll()
    assert not api.data.is_on
    assert not api.data.is_off


@pytest.mark.parametrize("status", [8, 9])
async def test_alarm_bit_is_reported(api: InvictaApiClient, fake: FakeWinet, status: int) -> None:
    """Alarm bit 4 (no pellets) is decoded from register 3 in both alarm states."""
    fake.registers[2] = status
    fake.registers[3] = 16
    await api.poll()
    assert api.data.alarm_no_pellets
    assert api.data.alarms == [InvictaDeviceAlarm.NO_PELLETS]


async def test_alarm_clears(api: InvictaApiClient, fake: FakeWinet) -> None:
    """An alarm appears, then disappears once the stove leaves the alarm state."""
    fake.registers[2] = 8
    fake.registers[3] = 16
    await api.poll()
    assert api.data.alarm_no_pellets
    fake.registers[2] = 0
    fake.registers[3] = 0
    await api.poll()
    assert not api.data.alarm_no_pellets
    assert api.data.alarms == []


async def test_alarm_bits_change_while_in_alarm(api: InvictaApiClient, fake: FakeWinet) -> None:
    """Alarms are recomputed at every read, not accumulated."""
    fake.registers[2] = 8
    fake.registers[3] = 16 | 8
    await api.poll()
    assert set(api.data.alarms) == {
        InvictaDeviceAlarm.NO_PELLETS,
        InvictaDeviceAlarm.FAILED_IGNITION,
    }
    fake.registers[3] = 8
    await api.poll()
    assert api.data.alarms == [InvictaDeviceAlarm.FAILED_IGNITION]


@pytest.mark.parametrize("status", [0, 4, 7])
async def test_alarm_register_ignored_outside_alarm_states(
    api: InvictaApiClient, fake: FakeWinet, status: int
) -> None:
    """Like the web UI, register 3 is not decoded outside states 8 and 9."""
    fake.registers[2] = status
    fake.registers[3] = 0xFF
    await api.poll()
    assert api.data.alarms == []


# ----- commands -----


async def test_set_temperature(api: InvictaApiClient, fake: FakeWinet) -> None:
    """The set point is written to register 50 in 0.5 degC steps."""
    await api.set_temperature(21.5)
    (request,) = fake.requests_to("/ajax/set-register")
    assert request.form == {"key": "002", "memory": "1", "regId": "50", "value": "43"}


@pytest.mark.parametrize(("value", "sent"), [(3, "3"), (1, "2"), (9, "5")])
async def test_set_power(api: InvictaApiClient, fake: FakeWinet, value: int, sent: str) -> None:
    """Power goes to register 51, clamped to 2..5 (web UI minimum for model 1)."""
    await api.set_power(value)
    (request,) = fake.requests_to("/ajax/set-register")
    assert request.form == {"key": "002", "memory": "1", "regId": "51", "value": sent}


async def test_set_fan_speed(api: InvictaApiClient, fake: FakeWinet) -> None:
    """The room fan goes to register 55 (raw 0..10 = 50..100 %)."""
    await api.set_fan_speed(4)
    (request,) = fake.requests_to("/ajax/set-register")
    assert request.form == {"key": "002", "memory": "1", "regId": "55", "value": "4"}


@pytest.mark.parametrize(
    ("status", "toggles"), [(0, True), (4, False), (7, False), (8, False), (42, False)]
)
async def test_turn_on(api: InvictaApiClient, fake: FakeWinet, status: int, toggles: bool) -> None:
    """Turning on sends the 022 toggle only when the stove is off."""
    fake.registers[2] = status
    await api.poll()
    fake.requests.clear()
    await api.turn_on()
    assert commands(fake) == ([{"key": "022"}] if toggles else [])


@pytest.mark.parametrize(
    ("status", "toggles"),
    [(0, False), (4, True), (6, False), (7, False), (8, False), (9, False), (42, False)],
)
async def test_turn_off(api: InvictaApiClient, fake: FakeWinet, status: int, toggles: bool) -> None:
    """Turning off sends the 022 toggle only when the stove lights or heats.

    In stand-by (7) the library sends nothing: the effect of the toggle there is not
    established yet (check to do with the user, plan-verif.md). In alarm the stove is
    shown off: only clear_alarm acts on it.
    """
    fake.registers[2] = status
    await api.poll()
    fake.requests.clear()
    await api.turn_off()
    assert commands(fake) == ([{"key": "022"}] if toggles else [])


@pytest.mark.parametrize("status", [8, 9])
async def test_clear_alarm(api: InvictaApiClient, fake: FakeWinet, status: int) -> None:
    """Clearing an alarm sends the 022 toggle; the stove goes to final cleaning."""
    fake.registers[2] = status
    await api.poll()
    fake.requests.clear()
    await api.clear_alarm()
    assert commands(fake) == [{"key": "022"}]
    assert fake.registers[2] == 6


@pytest.mark.parametrize("status", [0, 4, 7, 42])
async def test_clear_alarm_outside_alarm_sends_nothing(
    api: InvictaApiClient, fake: FakeWinet, status: int
) -> None:
    """Outside an alarm, clearing it sends nothing."""
    fake.registers[2] = status
    await api.poll()
    fake.requests.clear()
    await api.clear_alarm()
    assert commands(fake) == []


async def test_repeated_turn_off_sends_one_toggle(api: InvictaApiClient, fake: FakeWinet) -> None:
    """A second press before the status changes must not send 022 again: it would undo the first."""
    fake.registers[2] = 4
    fake.react_to_toggle = False  # the stove does not show the effect yet
    await api.poll()
    fake.requests.clear()
    await api.turn_off()
    await api.poll()
    await api.turn_off()
    toggles = [r for r in fake.requests if r.form == {"key": "022"}]
    assert len(toggles) == 1


async def test_toggle_allowed_after_status_change(api: InvictaApiClient, fake: FakeWinet) -> None:
    """Once the status has changed, the next command is sent at once."""
    fake.registers[2] = 0
    await api.poll()
    await api.turn_on()  # fake: off -> waiting for flame
    await api.poll()
    fake.requests.clear()
    await api.turn_off()
    assert commands(fake) == [{"key": "022"}]


async def test_turn_on_reads_fresh_status_first(api: InvictaApiClient, fake: FakeWinet) -> None:
    """The case of 2026-11-30: HA still shows Off while the stove is already igniting."""
    fake.registers[2] = 0
    await api.poll()
    fake.registers[2] = 2  # waiting for the flame, not seen by HA yet
    fake.requests.clear()
    await api.turn_on()
    assert commands(fake) == []
    assert api.data.status == InvictaDeviceStatus.WAIT_FOR_FLAME


async def test_turn_off_reads_fresh_status_first(api: InvictaApiClient, fake: FakeWinet) -> None:
    """A stove seen working but already off is not toggled back on."""
    fake.registers[2] = 4
    await api.poll()
    fake.registers[2] = 0
    fake.requests.clear()
    await api.turn_off()
    assert commands(fake) == []


async def test_toggle_guard_holds_until_status_changes(
    api: InvictaApiClient, fake: FakeWinet
) -> None:
    """A second command waits until a read confirms the first one."""
    fake.registers[2] = 8
    await api.poll()
    await api.clear_alarm()
    fake.registers[2] = 8  # no visible reaction yet
    fake.requests.clear()
    await api.clear_alarm()
    assert commands(fake) == []


# ----- faulty answers and the coordinator -----


def coordinator_for(api: InvictaApiClient) -> SimpleNamespace:
    """What _async_update_data uses from the coordinator, without Home Assistant."""
    return SimpleNamespace(
        _api=api, failed_poll_attempts=0, data=None, update_interval=timedelta(seconds=5)
    )


async def update(coordinator: SimpleNamespace):
    data = await InvictaDataUpdateCoordinator._async_update_data(coordinator)  # noqa: SLF001
    coordinator.data = data
    return data


async def test_failed_reads_keep_the_last_values(api: InvictaApiClient, fake: FakeWinet) -> None:
    """A few failed reads keep the last values; then the entities become unavailable."""
    coordinator = coordinator_for(api)
    fake.registers[2] = 4
    await update(coordinator)
    fake.add_fault("http_500", count=-1)
    for _ in range(UNAVAILABLE_AFTER_FAILURES - 1):
        assert (await update(coordinator)).status == InvictaDeviceStatus.WORK
    with pytest.raises(UpdateFailed):
        await update(coordinator)
    assert coordinator.update_interval == timedelta(seconds=20)


async def test_reads_recover(api: InvictaApiClient, fake: FakeWinet) -> None:
    """Once the module answers again, the rhythm and the failure count reset."""
    coordinator = coordinator_for(api)
    await update(coordinator)
    fake.add_fault("missing_register", count=2)  # both categories of one read
    await update(coordinator)
    assert coordinator.failed_poll_attempts == 1
    assert coordinator.update_interval == timedelta(seconds=5)
    fake.registers[2] = 4
    assert (await update(coordinator)).status == InvictaDeviceStatus.WORK
    assert coordinator.failed_poll_attempts == 0


async def test_first_read_failure_is_not_hidden(api: InvictaApiClient, fake: FakeWinet) -> None:
    """Without any previous values, a failed read fails at once (setup is retried)."""
    fake.add_fault("drop")
    with pytest.raises(UpdateFailed):
        await update(coordinator_for(api))


async def test_turn_off_with_stray_headers(api: InvictaApiClient, fake: FakeWinet) -> None:
    """The answer seen on the real stove on 2026-11-29 no longer raises."""
    fake.registers[2] = 8
    await api.poll()
    fake.add_fault("trailing_headers")
    await api.clear_alarm()
    assert fake.registers[2] == 6


# ----- errors -----


async def test_unknown_status_decodes_to_unknown(api: InvictaApiClient, fake: FakeWinet) -> None:
    """A status value outside 0..9 decodes to UNKNOWN instead of raising."""
    fake.registers[2] = 42
    await api.poll()
    assert api.data.status == InvictaDeviceStatus.UNKNOWN


@pytest.mark.parametrize(
    "mode", ["garbage", "http_500", "drop", "missing_register", "wrong_category"]
)
async def test_poll_raises_library_error(api: InvictaApiClient, fake: FakeWinet, mode: str) -> None:
    """A faulty answer raises a library error, never a bare exception or a silent None."""
    fake.add_fault(mode, count=2)  # whichever of the two categories it hits
    with pytest.raises(PelletStoveError):
        await api.poll()


@pytest.mark.parametrize(
    ("failures", "delay"), [(1, 5), (2, 10), (3, 20), (4, 40), (5, 60), (12, 60)]
)
def test_retry_delay(failures: int, delay: float) -> None:
    """The wait between failed reads doubles from the polling period, capped at 60 s."""
    assert retry_delay(5, failures) == delay


# ----- module status (firmware) -----


async def test_poll_reads_firmware_status(api: InvictaApiClient, fake: FakeWinet) -> None:
    """The first poll also reads the firmware version and the update flag."""
    fake.module_status["fwUpdate"] = True
    await api.poll()
    assert api.data.firmware_version == "0.42"
    assert api.data.firmware_update is True
    assert len(fake.requests_to("/ajax/get-status")) == 1


async def test_firmware_status_read_once_an_hour(api: InvictaApiClient, fake: FakeWinet) -> None:
    """Later polls do not read the module status again before the interval is over."""
    await api.poll()
    await api.poll()
    await api.poll()
    assert len(fake.requests_to("/ajax/get-status")) == 1


async def test_firmware_status_failure_keeps_polling(
    api: InvictaApiClient, fake: FakeWinet
) -> None:
    """A failed status read leaves the update flag unknown and does not fail the poll."""
    fake.add_fault("slow", count=2, delay=0.0)  # both register reads answer normally
    fake.add_fault("http_500")  # the status read fails
    await api.poll()
    assert api.data.status == InvictaDeviceStatus.STANDBY
    assert api.data.firmware_update is None
    assert api.data.firmware_version is None


# ----- module model (F4) -----


async def test_unknown_module_model_does_not_break_polling(
    api: InvictaApiClient, fake: FakeWinet, caplog: pytest.LogCaptureFixture
) -> None:
    """A model number the web UI does not know is read as UNKNOWN, with one warning."""
    from custom_components.invicta_winet.const import WinetProductModel

    fake.model = 9
    await api.poll()
    await api.poll()
    assert api.data.model == WinetProductModel.UNKNOWN
    assert api.data.model.get_message() == "Unknown"
    assert sum("Unknown module model 9" in r.getMessage() for r in caplog.records) == 1
