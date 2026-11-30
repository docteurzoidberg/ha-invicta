"""Home Assistant test harness and the fake WiNET module."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from aiohttp import web
import pytest

from tests.fake_winet import FakeWinet

pytest_plugins = ["pytest_homeassistant_custom_component"]


def _native_climate_shim() -> None:
    """Let the thermostat run on Home Assistant before 2026.11.

    The integration uses the native_* climate members of HA 2026.11 (the version it
    targets, see hacs.json). The test harness, pytest-homeassistant-custom-component,
    lags behind: 0.13.375 pins HA 2026.10.4. On such a version only, map the old names
    onto the native ones. Remove once the harness ships HA 2026.11.
    """
    from homeassistant.components.climate import ClimateEntity

    if hasattr(ClimateEntity, "native_temperature_unit"):
        return
    ClimateEntity.temperature_unit = property(lambda self: self._attr_native_temperature_unit)
    ClimateEntity.current_temperature = property(lambda self: self.native_current_temperature)
    ClimateEntity.target_temperature = property(lambda self: self.native_target_temperature)


_native_climate_shim()


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Let Home Assistant load custom_components/invicta_winet."""


@pytest.fixture(autouse=True)
def local_discovery(monkeypatch: pytest.MonkeyPatch) -> None:
    """Discovery looks on 127.0.0.1 only, without waiting 2 s."""
    monkeypatch.setattr("custom_components.invicta_winet.config_flow.DISCOVERY_TARGET", "127.0.0.1")
    monkeypatch.setattr("custom_components.invicta_winet.config_flow.DISCOVERY_WAIT", 0.3)


@pytest.fixture(autouse=True)
def local_sockets(socket_enabled: None) -> None:
    """The fake module is a real HTTP server on 127.0.0.1: allow sockets."""


@pytest.fixture(autouse=True)
def no_confirm_read_gap(monkeypatch: pytest.MonkeyPatch) -> None:
    """Read the status twice without waiting before a toggle (0.75 s on a real module)."""
    monkeypatch.setattr("custom_components.invicta_winet.api.CONFIRM_READ_GAP", 0.0)


@pytest.fixture
def fake() -> FakeWinet:
    """State of the fake module, inspected and modified by the tests."""
    return FakeWinet()


@asynccontextmanager
async def serve(fake: FakeWinet) -> AsyncIterator[str]:
    """Serve a fake module on a free local port and give its host:port."""
    runner = web.AppRunner(fake.make_app())
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]  # noqa: SLF001
    try:
        yield f"127.0.0.1:{port}"
    finally:
        await runner.cleanup()


@pytest.fixture
async def stove_host(fake: FakeWinet) -> AsyncIterator[str]:
    """Serve the fake module on a free local port and return its host:port."""
    async with serve(fake) as host:
        yield host


@pytest.fixture
async def discovery_port(fake: FakeWinet) -> AsyncIterator[int]:
    """Answer UDP discovery for the fake module on a free local port."""
    transport = await fake.start_discovery()
    yield transport.get_extra_info("sockname")[1]
    transport.close()
