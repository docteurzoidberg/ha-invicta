"""High-level API: decoding, commands and the background polling loop.

Tests marked xfail(strict=True) demonstrate known bugs from the 2026-11-26 review
(see the correction plan); they must start passing when each bug is fixed, at which
point the marker is removed.
"""
import asyncio

import pytest

from custom_components.invicta.api import InvictaApiClient, InvictaDeviceStatus, retry_delay
from custom_components.invicta.winet.exceptions import WinetError

from .fake_winet import FakeWinet

# Fast polling so loop tests run in well under a second.
POLL_PERIOD = 0.05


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
    assert [r.form.get("category") for r in fake.requests] == ["2", "11"]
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


IS_ON_BUG = pytest.mark.xfail(strict=True, reason="review point 2: is_on ignores WORK and cleaning states")


@pytest.mark.parametrize(
    "status",
    [3, pytest.param(4, marks=IS_ON_BUG), pytest.param(5, marks=IS_ON_BUG), pytest.param(6, marks=IS_ON_BUG), 7],
)
async def test_is_on_while_running(api: InvictaApiClient, fake: FakeWinet, status: int) -> None:
    """The web UI shows the stove as off only in status 0."""
    fake.registers[2] = status
    await api.poll()
    assert api.data.is_on


async def test_alarm_bit_is_reported(api: InvictaApiClient, fake: FakeWinet) -> None:
    """Alarm bit 4 (no pellets) is decoded from register 3."""
    fake.registers[2] = 8
    fake.registers[3] = 16
    await api.poll()
    assert api.data.alarm_no_pellets


@pytest.mark.xfail(strict=True, reason="review point 3: alarms are never cleared")
async def test_alarm_clears(api: InvictaApiClient, fake: FakeWinet) -> None:
    """An alarm disappears once register 3 no longer reports it."""
    fake.registers[2] = 8
    fake.registers[3] = 16
    await api.poll()
    fake.registers[2] = 0
    fake.registers[3] = 0
    await api.poll()
    assert not api.data.alarm_no_pellets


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


@pytest.mark.parametrize(("status", "toggles"), [(0, True), (4, False), (7, False)])
async def test_turn_on(api: InvictaApiClient, fake: FakeWinet, status: int, toggles: bool) -> None:
    """Turning on sends the 022 toggle only when the stove is off."""
    fake.registers[2] = status
    await api.poll()
    fake.requests.clear()
    await api.turn_on()
    assert [r.form for r in fake.requests] == ([{"key": "022"}] if toggles else [])


@pytest.mark.parametrize(("status", "toggles"), [(0, False), (4, True), (7, True)])
async def test_turn_off(api: InvictaApiClient, fake: FakeWinet, status: int, toggles: bool) -> None:
    """Turning off sends the 022 toggle only when the stove is not off."""
    fake.registers[2] = status
    await api.poll()
    fake.requests.clear()
    await api.turn_off()
    assert [r.form for r in fake.requests] == ([{"key": "022"}] if toggles else [])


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
