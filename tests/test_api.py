"""High-level API: decoding, commands and the background polling loop.

Known bugs from the 2026-11-26 review are first demonstrated by xfail(strict=True)
tests (see the correction plan); the marker is removed when the bug is fixed.
"""
import asyncio

import pytest

from custom_components.invicta.api import (
    InvictaApiClient,
    InvictaDeviceAlarm,
    InvictaDeviceStatus,
    retry_delay,
)
from custom_components.invicta.winet.exceptions import WinetError

from .fake_winet import FakeWinet

# Fast polling so loop tests run in well under a second.
POLL_PERIOD = 0.05


def commands(fake: FakeWinet) -> list[dict[str, str]]:
    """Requests other than register reads."""
    return [r.form for r in fake.requests if r.form.get("key") != "020"]


async def wait_for_requests(fake: FakeWinet, count: int, timeout: float = 2.0) -> None:
    """Wait until the fake module has received at least `count` requests."""
    async with asyncio.timeout(timeout):
        while len(fake.requests) < count:
            await asyncio.sleep(0.01)


# ----- decoding -----


async def test_poll_decodes_registers(api: InvictaApiClient, fake: FakeWinet) -> None:
    """One poll reads categories 2 and 11 and decodes the main values."""
    await api.poll()

    data = api.data
    assert [r.form.get("category") for r in fake.requests_to("/ajax/get-registers")] == ["2", "11"]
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


@pytest.mark.parametrize(("status", "on"), [(0, False)] + [(status, True) for status in range(1, 10)])
async def test_is_on_per_status(api: InvictaApiClient, fake: FakeWinet, status: int, on: bool) -> None:
    """As in the web UI, only status 0 is off; alarm states 8 and 9 count as on."""
    fake.registers[2] = status
    await api.poll()
    assert api.data.is_on is on
    assert api.data.is_off is not on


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
    assert set(api.data.alarms) == {InvictaDeviceAlarm.NO_PELLETS, InvictaDeviceAlarm.FAILED_IGNITION}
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


@pytest.mark.parametrize(("status", "toggles"), [(0, True), (4, False), (7, False), (8, False), (42, False)])
async def test_turn_on(api: InvictaApiClient, fake: FakeWinet, status: int, toggles: bool) -> None:
    """Turning on sends the 022 toggle only when the stove is off."""
    fake.registers[2] = status
    await api.poll()
    fake.requests.clear()
    await api.turn_on()
    assert commands(fake) == ([{"key": "022"}] if toggles else [])


@pytest.mark.parametrize(
    ("status", "toggles"), [(0, False), (4, True), (6, False), (7, True), (8, True), (9, True), (42, False)]
)
async def test_turn_off(api: InvictaApiClient, fake: FakeWinet, status: int, toggles: bool) -> None:
    """Turning off sends the 022 toggle only when the stove is not off."""
    fake.registers[2] = status
    await api.poll()
    fake.requests.clear()
    await api.turn_off()
    assert commands(fake) == ([{"key": "022"}] if toggles else [])


async def test_repeated_turn_off_sends_one_toggle(api: InvictaApiClient, fake: FakeWinet) -> None:
    """A second press before the status changes must not send 022 again (it would undo the first)."""
    fake.registers[2] = 8  # alarm: the stove does not leave this state after 022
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


async def test_toggle_allowed_after_settle_time(
    api: InvictaApiClient, fake: FakeWinet, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With no status change, a new command is accepted once the settle time is over."""
    monkeypatch.setattr("custom_components.invicta.api.TOGGLE_SETTLE_SECONDS", 0.0)
    fake.registers[2] = 8
    await api.poll()
    fake.requests.clear()
    await api.turn_off()
    fake.registers[2] = 8  # the stove did not react (the fake moved to final cleaning)
    await api.turn_off()
    assert commands(fake) == [{"key": "022"}, {"key": "022"}]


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


async def test_toggle_guard_holds_until_status_changes(api: InvictaApiClient, fake: FakeWinet) -> None:
    """Within the settle time, a second command waits for a status change, even after 30 s."""
    fake.registers[2] = 8
    await api.poll()
    await api.turn_off()
    fake.registers[2] = 8  # no visible reaction yet
    fake.requests.clear()
    await api.turn_off()
    assert commands(fake) == []


# ----- answers without the status register, or for another category -----


async def test_missing_status_keeps_last_value_then_unknown(api: InvictaApiClient, fake: FakeWinet) -> None:
    """A few answers without register 2 keep the last status, then it becomes unknown."""
    fake.registers[2] = 4
    await api.poll()
    # A fault counts per request, and a poll reads two categories.
    fake.add_fault("missing_register", count=4)
    await api.poll()
    await api.poll()
    assert api.data.status == InvictaDeviceStatus.WORK
    fake.add_fault("missing_register", count=2)
    await api.poll()
    assert api.data.status == InvictaDeviceStatus.UNKNOWN
    await api.poll()
    assert api.data.status == InvictaDeviceStatus.WORK


async def test_wrong_category_is_reported_once(
    api: InvictaApiClient, fake: FakeWinet, caplog: pytest.LogCaptureFixture
) -> None:
    """An answer for another category is logged once per category, and its registers are used."""
    fake.registers[2] = 4
    fake.add_fault("wrong_category", count=4)  # two polls, two categories each
    await api.poll()
    await api.poll()
    assert sum("answered category" in r.getMessage() for r in caplog.records) == 2
    assert api.data.status == InvictaDeviceStatus.WORK


async def test_turn_off_with_stray_headers(api: InvictaApiClient, fake: FakeWinet) -> None:
    """The answer seen on the real stove on 2026-11-29 no longer raises."""
    fake.registers[2] = 8
    await api.poll()
    fake.add_fault("trailing_headers")
    await api.turn_off()
    assert fake.registers[2] == 6


# ----- background polling loop -----


async def test_background_polling_runs(api: InvictaApiClient, fake: FakeWinet) -> None:
    """The background loop keeps polling."""
    await api.start_background_polling(POLL_PERIOD)
    await wait_for_requests(fake, 6)
    assert api.is_polling_in_background


async def test_poll_survives_missing_register(api: InvictaApiClient, fake: FakeWinet) -> None:
    """A register missing from the very first answer does not raise: the status is unknown."""
    fake.add_fault("missing_register", count=2)
    await api.poll()
    assert api.data.status == InvictaDeviceStatus.UNKNOWN


async def test_unknown_status_decodes_to_unknown(api: InvictaApiClient, fake: FakeWinet) -> None:
    """A status value outside 0..9 decodes to UNKNOWN instead of raising."""
    fake.registers[2] = 42
    await api.poll()
    assert api.data.status == InvictaDeviceStatus.UNKNOWN


@pytest.mark.parametrize("mode", ["garbage", "http_500", "drop"])
async def test_poll_raises_winet_error(api: InvictaApiClient, fake: FakeWinet, mode: str) -> None:
    """A faulty answer raises a WinetError, never a bare exception or a silent None."""
    fake.add_fault(mode)
    with pytest.raises(WinetError):
        await api.poll()


@pytest.mark.parametrize(("failures", "delay"), [(1, 5), (2, 10), (3, 20), (4, 40), (5, 60), (12, 60)])
def test_retry_delay(failures: int, delay: float) -> None:
    """The wait between failed polls doubles from the polling period, capped at 60 s."""
    assert retry_delay(5, failures) == delay


@pytest.mark.parametrize("mode", ["garbage", "unknown_status", "missing_register", "http_500", "drop"])
async def test_background_polling_survives_fault(
    api: InvictaApiClient, fake: FakeWinet, mode: str
) -> None:
    """After a faulty answer, the loop keeps polling once the module recovers."""
    await api.start_background_polling(POLL_PERIOD)
    await wait_for_requests(fake, 2)
    fake.add_fault(mode, count=2)
    await asyncio.sleep(0.3)
    seen = len(fake.requests)
    await asyncio.sleep(0.3)
    assert len(fake.requests) > seen


async def test_background_polling_backs_off(api: InvictaApiClient, fake: FakeWinet) -> None:
    """While the module answers errors, the loop does not hammer it."""
    fake.add_fault("http_500", count=-1)
    await api.start_background_polling(POLL_PERIOD)
    await asyncio.sleep(0.5)
    # Delays 0.05, 0.1, 0.2, 0.4 s: at most 5 attempts in 0.5 s (the old loop made hundreds).
    assert len(fake.requests) <= 5
    assert api.failed_poll_attempts >= 3
    assert api.is_polling_in_background


async def test_background_polling_recovers(api: InvictaApiClient, fake: FakeWinet) -> None:
    """Once the module answers again, polling resumes and the failure count resets."""
    fake.add_fault("http_500", count=2)
    await api.start_background_polling(POLL_PERIOD)
    await asyncio.sleep(0.5)
    assert api.failed_poll_attempts == 0
    assert api.data.status == InvictaDeviceStatus.STANDBY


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


async def test_firmware_status_failure_keeps_polling(api: InvictaApiClient, fake: FakeWinet) -> None:
    """A failed status read leaves the update flag unknown and does not fail the poll."""
    fake.add_fault("slow", count=2, delay=0.0)  # both register reads answer normally
    fake.add_fault("http_500")  # the status read fails
    await api.poll()
    assert api.data.status == InvictaDeviceStatus.STANDBY
    assert api.data.firmware_update is None
    assert api.data.firmware_version is None
