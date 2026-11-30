"""HTTP behaviour through the library: shared session, one request at a time, timeout."""
import asyncio

import aiohttp
import pytest

from custom_components.invicta.api import InvictaApiClient
from aiopelletstove import PelletStoveConnectionError

from .fake_winet import FakeWinet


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
    # Categories 11 and 2, the module status (first poll only), the write and its readback.
    assert started == 5
    assert len(fake.requests) == 5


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
    # 2 x 2 register reads, 1 module status read (not repeated by the second poll),
    # 3 writes, each read back.
    assert len(fake.requests) == 11
    assert fake.overlaps == 0


async def test_slow_module_times_out(session: aiohttp.ClientSession, stove_host: str, fake: FakeWinet) -> None:
    """A request the module does not answer in time fails, and the next one works."""
    api = InvictaApiClient(session, stove_host, request_timeout=0.2)
    fake.add_fault("slow", count=1, delay=1.0)
    with pytest.raises(PelletStoveConnectionError):
        await api.poll()
    await api.poll()
    assert api.data.name == "NO NAME"


async def test_form_encoding(api: InvictaApiClient, fake: FakeWinet) -> None:
    """Bodies are standard form encoding; module firmware 0.42 accepts it (verified)."""
    await api.poll()
    assert {r.content_type.lower() for r in fake.requests} == {
        "application/x-www-form-urlencoded"
    }
