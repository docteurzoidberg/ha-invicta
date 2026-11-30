"""Shared fixtures: a fake Winet module served on a local port, and API clients."""
from __future__ import annotations

from collections.abc import AsyncIterator

import aiohttp
import pytest
from aiohttp import web

from custom_components.invicta.api import InvictaApiClient
from custom_components.invicta.winet.winet import WinetAPILocal

from .fake_winet import FakeWinet


@pytest.fixture
def fake() -> FakeWinet:
    """State of the fake module, inspected and modified by the tests."""
    return FakeWinet()


@pytest.fixture
async def stove_host(fake: FakeWinet) -> AsyncIterator[str]:
    """Serve the fake module on a free local port and return its host:port."""
    runner = web.AppRunner(fake.make_app())
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]  # noqa: SLF001
    yield f"127.0.0.1:{port}"
    await runner.cleanup()


@pytest.fixture
async def session() -> AsyncIterator[aiohttp.ClientSession]:
    """Client session handed to the API, as Home Assistant does."""
    async with aiohttp.ClientSession() as client_session:
        yield client_session


@pytest.fixture
async def winet(session: aiohttp.ClientSession, stove_host: str) -> WinetAPILocal:
    """Low-level Winet client."""
    return WinetAPILocal(session, stove_host)


@pytest.fixture
async def api(session: aiohttp.ClientSession, stove_host: str) -> AsyncIterator[InvictaApiClient]:
    """High-level API client; background polling is stopped after the test."""
    client = InvictaApiClient(session, stove_host)
    yield client
    await client.async_stop_background_polling()


@pytest.fixture(autouse=True)
def no_confirm_read_gap(monkeypatch: pytest.MonkeyPatch) -> None:
    """Read the status twice without waiting before a toggle (0.75 s on a real module)."""
    monkeypatch.setattr("custom_components.invicta.api.CONFIRM_READ_GAP", 0.0)
