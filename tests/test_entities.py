"""Entities: thermostat, room fan and alarms sensor, driven against the fake module."""

from types import SimpleNamespace

from homeassistant.components.climate import HVACMode
from homeassistant.const import ATTR_TEMPERATURE
from homeassistant.exceptions import HomeAssistantError
import pytest

from custom_components.invicta_winet.api import (
    InvictaApiClient,
    InvictaDeviceStatus,
    fan_percent_to_raw,
    fan_raw_to_percent,
)
from custom_components.invicta_winet.climate import INVICTA_CLIMATES, InvictaClimate
from custom_components.invicta_winet.fan import INVICTA_FANS, InvictaFan
from custom_components.invicta_winet.sensor import Invicta_SENSORS

from .fake_winet import FakeWinet

MODULE_ID = "WINET-0000F00D"


class FakeCoordinator(SimpleNamespace):
    """Just what the entities use from InvictaDataUpdateCoordinator."""

    async def async_request_refresh(self) -> None:
        self.refreshes += 1
        await self.api.poll()


@pytest.fixture
async def coordinator(api: InvictaApiClient) -> FakeCoordinator:
    await api.poll()
    return FakeCoordinator(
        api=api, data=api.data, device_info=None, refreshes=0, module_id=MODULE_ID
    )


def commands(fake: FakeWinet) -> list[dict[str, str]]:
    """Commands: requests other than register reads and the module status read."""
    return [r.form for r in fake.requests if r.form.get("key") not in ("020", None)]


# ----- thermostat -----


@pytest.mark.parametrize(
    ("status", "mode", "sent"),
    [
        (0, HVACMode.HEAT, [{"key": "022"}]),
        (4, HVACMode.HEAT, []),
        (0, HVACMode.OFF, []),
        (4, HVACMode.OFF, [{"key": "022"}]),
        (42, HVACMode.OFF, []),
    ],
)
async def test_thermostat_mode_turns_stove_on_and_off(
    api: InvictaApiClient, fake: FakeWinet, status: int, mode: HVACMode, sent: list
) -> None:
    """HEAT and OFF send the 022 toggle, only when the stove is in the other state."""
    fake.registers[2] = status
    await api.poll()
    coordinator = FakeCoordinator(
        api=api, data=api.data, device_info=None, refreshes=0, module_id=MODULE_ID
    )
    climate = InvictaClimate(coordinator, INVICTA_CLIMATES[0])
    fake.requests.clear()
    await climate.async_set_hvac_mode(mode)
    assert commands(fake) == sent


async def test_thermostat_bounds(coordinator: FakeCoordinator) -> None:
    """The thermostat offers the web UI range, 5 to 40 degC in 0.5 steps."""
    climate = InvictaClimate(coordinator, INVICTA_CLIMATES[0])
    assert (climate.min_temp, climate.max_temp) == (5, 40)
    assert climate.target_temperature_step == 0.5


@pytest.mark.parametrize(
    ("target", "raw"), [(21.5, "43"), (5, "10"), (40, "80"), (2, "10"), (55, "80"), (20.4, "41")]
)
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


@pytest.mark.parametrize(
    ("percent", "raw"), [(0, 0), (30, 0), (52, 0), (53, 1), (77, 5), (100, 10)]
)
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


def sensor(api: InvictaApiClient, key: str):
    (description,) = [d for d in Invicta_SENSORS if d.key == key]
    return (
        description.value_fn(api.data),
        (description.attributes_fn(api.data) if description.attributes_fn else None),
        description.options,
    )


@pytest.mark.parametrize(
    ("status", "bits", "state", "active"),
    [
        (7, 0, "none", []),
        (7, 16, "none", []),
        (8, 16, "no_pellets", ["no_pellets"]),
        (9, 8, "failed_ignition", ["failed_ignition"]),
        (8, 8 | 16, "failed_ignition", ["failed_ignition", "no_pellets"]),
        (8, 1 | 128, "smoke_probe_failure", ["smoke_probe_failure", "open_pellet_compartment"]),
    ],
)
async def test_alarms_sensor(
    api: InvictaApiClient, fake: FakeWinet, status: int, bits: int, state: str, active: list[str]
) -> None:
    """The alarms sensor shows the first active alarm, as the web UI, and lists them all."""
    fake.registers[2] = status
    fake.registers[3] = bits
    await api.poll()
    value, attributes, options = sensor(api, "alarms")
    assert value == state
    assert value in options
    assert attributes == {"active_alarms": active}


@pytest.mark.parametrize(
    ("status", "state"),
    [
        (0, "off"),
        (1, "wait_for_flame"),
        (2, "wait_for_flame"),
        (3, "power_on"),
        (4, "work"),
        (5, "brazier_cleaning"),
        (6, "final_cleaning"),
        (7, "standby"),
        (8, "alarm"),
        (9, "alarm_memory"),
        (42, None),
    ],
)
async def test_status_sensor(
    api: InvictaApiClient, fake: FakeWinet, status: int, state: str | None
) -> None:
    """The status sensor reports a stable key, translated by Home Assistant; unknown is None."""
    fake.registers[2] = status
    await api.poll()
    value, attributes, options = sensor(api, "status")
    assert value == state
    assert value is None or value in options
    assert attributes is None


# ----- command outcomes shown to the user -----


@pytest.fixture
def switch(coordinator: FakeCoordinator):
    from custom_components.invicta_winet.switch import INVICTA_SWITCHES, InvictaSwitch

    return InvictaSwitch(coordinator, INVICTA_SWITCHES[0])


async def test_switch_shows_the_requested_state_until_confirmed(
    api: InvictaApiClient, fake: FakeWinet, switch
) -> None:
    """After "on", the switch shows on while the stove still reports off."""
    fake.registers[2] = 0
    await api.poll()
    fake.react_to_toggle = False
    await switch.async_turn_on()
    assert commands(fake) == [{"key": "022"}]
    assert api.data.status == InvictaDeviceStatus.OFF
    assert switch.is_on
    # Confirmed by the stove: the switch follows the real status again.
    fake.registers[2] = 1
    await api.poll()
    assert api.data.pending_power is None
    assert switch.is_on


@pytest.mark.parametrize(
    ("status", "on", "shown"),
    [
        (7, False, "waiting to restart.*stove's panel"),  # the module refuses the toggle
        (42, True, "Unknown"),
    ],
)
async def test_refused_command_is_reported(
    api: InvictaApiClient, fake: FakeWinet, switch, status: int, on: bool, shown: str
) -> None:
    """A command the stove's status does not allow sends nothing and tells the user why."""
    fake.registers[2] = status
    await api.poll()
    with pytest.raises(HomeAssistantError, match=shown):
        await (switch.async_turn_on() if on else switch.async_turn_off())
    assert commands(fake) == []


async def test_command_failure_is_reported(
    api: InvictaApiClient, fake: FakeWinet, coordinator: FakeCoordinator
) -> None:
    """A write the module does not acknowledge is an error for the user."""
    climate = InvictaClimate(coordinator, INVICTA_CLIMATES[0])
    fake.add_fault("http_500", count=1)
    with pytest.raises(HomeAssistantError, match="did not take"):
        await climate.async_set_temperature(**{ATTR_TEMPERATURE: 21})


@pytest.mark.parametrize("status", [6, 7])
async def test_already_in_the_requested_state_is_silent(
    api: InvictaApiClient, fake: FakeWinet, switch, status: int
) -> None:
    """Turning on a stove shown on (final cleaning, stand-by) sends and raises nothing."""
    fake.registers[2] = status
    await api.poll()
    await switch.async_turn_on()
    assert commands(fake) == []


# ----- alarm presentation (decision 27) -----


@pytest.fixture
def clear_button(coordinator: FakeCoordinator):
    from custom_components.invicta_winet.button import CLEAR_ALARM, InvictaClearAlarmButton

    button = InvictaClearAlarmButton(coordinator, CLEAR_ALARM)
    button.coordinator.last_update_success = True
    return button


@pytest.mark.parametrize("status", [8, 9])
async def test_alarm_is_shown_off(
    api: InvictaApiClient, fake: FakeWinet, coordinator: FakeCoordinator, switch, status: int
) -> None:
    """In alarm, the switch and the thermostat show off."""
    fake.registers[2] = status
    await api.poll()
    assert not switch.is_on
    assert InvictaClimate(coordinator, INVICTA_CLIMATES[0]).hvac_mode == HVACMode.OFF


async def test_turn_on_in_alarm_asks_to_clear_it(
    api: InvictaApiClient, fake: FakeWinet, switch
) -> None:
    """Turning on in alarm sends nothing and points to the Clear alarm button."""
    fake.registers[2] = 8
    await api.poll()
    with pytest.raises(HomeAssistantError, match="clear the alarm first"):
        await switch.async_turn_on()
    assert commands(fake) == []


async def test_turn_off_in_alarm_is_silent(api: InvictaApiClient, fake: FakeWinet, switch) -> None:
    """Turning off a stove in alarm (shown off) sends nothing and raises nothing."""
    fake.registers[2] = 8
    await api.poll()
    await switch.async_turn_off()
    assert commands(fake) == []


@pytest.mark.parametrize(
    ("status", "available"), [(0, False), (4, False), (8, True), (9, True), (42, False)]
)
async def test_clear_button_available_only_in_alarm(
    api: InvictaApiClient, fake: FakeWinet, clear_button, status: int, available: bool
) -> None:
    fake.registers[2] = status
    await api.poll()
    assert clear_button.available is available


async def test_clear_button_clears_the_alarm(
    api: InvictaApiClient, fake: FakeWinet, clear_button
) -> None:
    fake.registers[2] = 8
    await api.poll()
    await clear_button.async_press()
    assert commands(fake) == [{"key": "022"}]
    assert api.data.status == InvictaDeviceStatus.FINAL_CLEANING


async def test_clear_button_after_the_alarm_ended(
    api: InvictaApiClient, fake: FakeWinet, clear_button
) -> None:
    """Pressed just after the alarm ended: nothing is sent and the user is told."""
    fake.registers[2] = 8
    await api.poll()
    fake.registers[2] = 0
    with pytest.raises(HomeAssistantError, match="not in alarm"):
        await clear_button.async_press()
    assert commands(fake) == []


# ----- stand-by mode -----


@pytest.fixture
def standby_switch(coordinator: FakeCoordinator):
    from custom_components.invicta_winet.switch import STANDBY_MODE, InvictaStandbySwitch

    return InvictaStandbySwitch(coordinator, STANDBY_MODE)


async def test_standby_switch_writes_register_52(
    api: InvictaApiClient, fake: FakeWinet, standby_switch
) -> None:
    """The switch shows register 52 and writes it as the module web UI does."""
    fake.registers[52] = 1
    await api.poll()
    assert standby_switch.is_on is True
    await standby_switch.async_turn_off()
    assert commands(fake) == [{"key": "002", "memory": "1", "regId": "52", "value": "0"}]
    assert fake.registers[52] == 0
    assert standby_switch.is_on is False
    await standby_switch.async_turn_on()
    assert fake.registers[52] == 1
    assert standby_switch.is_on is True
