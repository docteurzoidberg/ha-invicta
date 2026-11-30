"""Entities: thermostat, room fan and alarms sensor, driven against the fake module."""
from types import SimpleNamespace

import pytest
from homeassistant.components.climate import HVACMode
from homeassistant.const import ATTR_TEMPERATURE

from custom_components.invicta.api import (
    InvictaApiClient,
    fan_percent_to_raw,
    fan_raw_to_percent,
)
from custom_components.invicta.climate import INVICTA_CLIMATES, InvictaClimate
from custom_components.invicta.fan import INVICTA_FANS, InvictaFan
from custom_components.invicta.sensor import Invicta_SENSORS

from .fake_winet import FakeWinet


class FakeCoordinator(SimpleNamespace):
    """Just what the entities use from InvictaDataUpdateCoordinator."""

    async def async_request_refresh(self) -> None:
        self.refreshes += 1


@pytest.fixture
async def coordinator(api: InvictaApiClient) -> FakeCoordinator:
    await api.poll()
    return FakeCoordinator(
        read_api=api, control_api=api, data=api.data, device_info=None, refreshes=0
    )


def commands(fake: FakeWinet) -> list[dict[str, str]]:
    """Requests other than register reads."""
    return [r.form for r in fake.requests if r.form != {"key": "020", "category": r.form.get("category")}]


# ----- thermostat -----


@pytest.mark.parametrize(
    ("status", "mode", "sent"),
    [
        (0, HVACMode.HEAT, [{"key": "022"}]),
        (4, HVACMode.HEAT, []),
        (0, HVACMode.OFF, []),
        (4, HVACMode.OFF, [{"key": "022"}]),
        (7, HVACMode.OFF, []),  # stand-by: effect of the toggle not established yet
        (42, HVACMode.OFF, []),
        (42, HVACMode.HEAT, []),
    ],
)
async def test_thermostat_mode_turns_stove_on_and_off(
    api: InvictaApiClient, fake: FakeWinet, status: int, mode: HVACMode, sent: list
) -> None:
    """HEAT and OFF send the 022 toggle, only when the stove is in the other state."""
    fake.registers[2] = status
    await api.poll()
    coordinator = FakeCoordinator(read_api=api, control_api=api, data=api.data, device_info=None, refreshes=0)
    climate = InvictaClimate(coordinator, INVICTA_CLIMATES[0])
    fake.requests.clear()
    await climate.async_set_hvac_mode(mode)
    assert commands(fake) == sent


async def test_thermostat_bounds(coordinator: FakeCoordinator) -> None:
    """The thermostat offers the web UI range, 5 to 40 degC in 0.5 steps."""
    climate = InvictaClimate(coordinator, INVICTA_CLIMATES[0])
    assert (climate.min_temp, climate.max_temp) == (5, 40)
    assert climate.target_temperature_step == 0.5


@pytest.mark.parametrize(("target", "raw"), [(21.5, "43"), (5, "10"), (40, "80"), (2, "10"), (55, "80"), (20.4, "41")])
async def test_thermostat_set_temperature(
    coordinator: FakeCoordinator, fake: FakeWinet, target: float, raw: str
) -> None:
    """The set point goes to register 50, clamped to 5..40 and rounded to 0.5 degC."""
    climate = InvictaClimate(coordinator, INVICTA_CLIMATES[0])
    fake.requests.clear()
    await climate.async_set_temperature(**{ATTR_TEMPERATURE: target})
    assert commands(fake) == [{"key": "002", "memory": "1", "regId": "50", "value": raw}]


# ----- room fan -----


@pytest.mark.parametrize(("raw", "percent"), [(0, 50), (1, 55), (9, 95), (10, 100)])
def test_fan_raw_to_percent(raw: int, percent: int) -> None:
    """Register 55: 50 + 5 x raw percent, as in the web UI."""
    assert fan_raw_to_percent(raw) == percent
    assert fan_percent_to_raw(percent) == raw


@pytest.mark.parametrize(("percent", "raw"), [(0, 0), (30, 0), (52, 0), (53, 1), (77, 5), (100, 10)])
def test_fan_percent_to_raw_rounds_and_clamps(percent: int, raw: int) -> None:
    """Any percentage maps to the nearest step; below 50 % gives the minimum."""
    assert fan_percent_to_raw(percent) == raw


async def test_fan_reports_web_ui_percentage(
    api: InvictaApiClient, fake: FakeWinet, coordinator: FakeCoordinator
) -> None:
    """The fan shows the real percentage and is always on (it cannot be stopped)."""
    fake.registers[55] = 4
    await api.poll()
    fan = InvictaFan(coordinator, INVICTA_FANS[0])
    assert fan.percentage == 70
    assert fan.is_on
    assert fan.percentage_step == 5


async def test_fan_set_percentage(coordinator: FakeCoordinator, fake: FakeWinet) -> None:
    """Setting 85 % writes raw 7 to register 55."""
    fan = InvictaFan(coordinator, INVICTA_FANS[0])
    fake.requests.clear()
    await fan.async_set_percentage(85)
    assert commands(fake) == [{"key": "002", "memory": "1", "regId": "55", "value": "7"}]


async def test_fan_cannot_be_turned_off(coordinator: FakeCoordinator) -> None:
    """The fan does not claim a turn-off it cannot do."""
    fan = InvictaFan(coordinator, INVICTA_FANS[0])
    assert not fan.supported_features & fan.supported_features.TURN_OFF


# ----- alarms sensor -----


def alarms_sensor_value(api: InvictaApiClient) -> str:
    (description,) = [d for d in Invicta_SENSORS if d.key == "alarms"]
    return description.value_fn(api.data)


@pytest.mark.parametrize(
    ("status", "bits", "text"),
    [
        (7, 0, "No alarm"),
        (7, 16, "No alarm"),
        (8, 16, "No pellets"),
        (9, 8, "Failed ignition"),
        (8, 8 | 16, "Failed ignition, No pellets"),
        (8, 1 | 128, "Smoke probe failure, Open pellet compartment"),
    ],
)
async def test_alarms_sensor(api: InvictaApiClient, fake: FakeWinet, status: int, bits: int, text: str) -> None:
    """The alarms sensor lists the active alarms with the web UI texts, in bit order."""
    fake.registers[2] = status
    fake.registers[3] = bits
    await api.poll()
    assert alarms_sensor_value(api) == text
