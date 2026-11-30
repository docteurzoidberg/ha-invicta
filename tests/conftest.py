"""Shared fixtures: a fake Winet module served on a local port, and the API client."""

from __future__ import annotations

from collections.abc import AsyncIterator

import aiohttp
from aiohttp import web
import pytest

from custom_components.invicta_winet.api import InvictaApiClient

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
async def discovery_port(fake: FakeWinet) -> AsyncIterator[int]:
    """Answer UDP discovery for the fake module on a free local port."""
    transport = await fake.start_discovery()
    yield transport.get_extra_info("sockname")[1]
    transport.close()


@pytest.fixture
async def session() -> AsyncIterator[aiohttp.ClientSession]:
    """Client session handed to the API, as Home Assistant does."""
    async with aiohttp.ClientSession() as client_session:
        yield client_session


@pytest.fixture
async def api(session: aiohttp.ClientSession, stove_host: str) -> InvictaApiClient:
    """High-level API client."""
    return InvictaApiClient(session, stove_host)


@pytest.fixture(autouse=True)
def no_confirm_read_gap(monkeypatch: pytest.MonkeyPatch) -> None:
    """Read the status twice without waiting before a toggle (0.75 s on a real module)."""
    monkeypatch.setattr("custom_components.invicta_winet.api.CONFIRM_READ_GAP", 0.0)
