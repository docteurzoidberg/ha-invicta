"""HTTP client behaviour: shared session, one request at a time, timeout."""
import asyncio

import aiohttp
import pytest

from custom_components.invicta.api import InvictaApiClient
from custom_components.invicta.winet.exceptions import WinetConnectionError
from custom_components.invicta.winet.winet import WinetAPILocal

from .fake_winet import FakeWinet

POLL_PERIOD = 0.05


async def test_requests_use_the_given_session(stove_host: str, fake: FakeWinet) -> None:
    """Requests go through the session handed over by Home Assistant."""
    started = 0

    async def on_request_start(*_args) -> None:
        nonlocal started
        started += 1

    trace = aiohttp.TraceConfig()
    trace.on_request_start.append(on_request_start)
    async with aiohttp.ClientSession(trace_configs=[trace]) as session:
        api = InvictaApiClient(session, stove_host)
        await api.poll()
        await api.set_power(3)
    # Categories 2 and 11, the module status (first poll only) and the write.
    assert started == 4
    assert len(fake.requests) == 4


async def test_concurrent_calls_never_overlap(api: InvictaApiClient, fake: FakeWinet) -> None:
    """Polls and commands issued together reach the module one at a time."""
    fake.add_fault("slow", count=3, delay=0.1)
    await asyncio.gather(
        api.poll(),
        api.set_power(3),
        api.set_temperature(21.0),
        api.set_fan_speed(5),
        api.poll(),
    )
    # 2 x 2 register reads, 1 module status read (not repeated by the second poll), 3 writes.
    assert len(fake.requests) == 8
    assert fake.overlaps == 0


async def test_commands_during_background_polling_never_overlap(
    api: InvictaApiClient, fake: FakeWinet
) -> None:
    """Commands sent while the background loop polls do not overlap its requests."""
    fake.add_fault("slow", count=-1, delay=0.02)
    await api.start_background_polling(POLL_PERIOD)
    for value in (2, 3, 4, 5):
        await asyncio.sleep(0.03)
        await api.set_power(value)
    await asyncio.sleep(0.2)
    assert len(fake.requests_to("/ajax/set-register")) == 4
    assert len(fake.requests_to("/ajax/get-registers")) >= 4
    assert fake.overlaps == 0


async def test_slow_module_times_out(session: aiohttp.ClientSession, stove_host: str, fake: FakeWinet) -> None:
    """A request the module does not answer in time fails, and the next one works."""
    api = InvictaApiClient(session, stove_host, request_timeout=0.2)
    fake.add_fault("slow", count=1, delay=1.0)
    with pytest.raises(WinetConnectionError):
        await api.poll()
    await api.poll()
    assert api.data.name == "NO NAME"


async def test_headers_match_webapp(winet: WinetAPILocal, fake: FakeWinet) -> None:
    """Only the headers of the web UI that matter are sent; no forged Host or User-Agent."""
    headers = winet._headers()  # noqa: SLF001
    assert headers["Content-Type"] == "application/json; charset=utf-8"
    assert headers["X-Requested-With"] == "XMLHttpRequest"
    assert headers["Referer"].endswith("/management.html")
    assert "Host" not in headers
    assert "User-Agent" not in headers
    assert "Access-Control-Request-Method" not in headers
