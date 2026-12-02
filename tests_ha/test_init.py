"""Setting up, retrying and unloading a stove in Home Assistant."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.invicta_winet.const import DOMAIN
from tests.fake_winet import FakeWinet

from .conftest import serve

MODULE_ID = "WINET-0000F00D"
MODEL = MODULE_ID  # entity unique IDs end with the module identifier


def entry_for(host: str, module_id: str = MODULE_ID) -> MockConfigEntry:
    return MockConfigEntry(domain=DOMAIN, data={"host": host}, unique_id=module_id, title=host)


async def test_setup_and_unload(hass: HomeAssistant, stove_host: str) -> None:
    """A stove that answers is set up with its 26 entities, then unloaded."""
    entry = entry_for(stove_host)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED

    entities = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    assert len(entities) == 26
    assert {e.unique_id for e in entities} >= {
        f"on_off_{MODEL}",
        f"climate_{MODEL}",
        f"status_{MODEL}",
        f"clear_alarm_{MODEL}",
        f"standby_mode_{MODEL}",
    }

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_setup_retried_while_the_module_does_not_answer(hass: HomeAssistant) -> None:
    """Nothing listens on the port: Home Assistant will retry the setup later."""
    entry = entry_for("127.0.0.1:9")
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_alarm_state_in_home_assistant(
    hass: HomeAssistant, stove_host: str, fake: FakeWinet
) -> None:
    """In alarm the switch is off and the Clear alarm button is available; not outside."""
    entry = entry_for(stove_host)
    entry.add_to_hass(hass)
    fake.registers[2] = 4
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    switch = registry.async_get_entity_id("switch", DOMAIN, f"on_off_{MODEL}")
    button = registry.async_get_entity_id("button", DOMAIN, f"clear_alarm_{MODEL}")
    assert hass.states.get(switch).state == "on"
    assert hass.states.get(button).state == STATE_UNAVAILABLE

    fake.registers[2] = 8
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(switch).state == STATE_OFF
    assert hass.states.get(button).state != STATE_UNAVAILABLE

    await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
    assert {"key": "022"} in [r.form for r in fake.requests]

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_two_stoves_of_the_same_model(
    hass: HomeAssistant, stove_host: str, fake: FakeWinet
) -> None:
    """Two modules of the same model are set up side by side and driven separately."""
    second = FakeWinet(name="Second stove", module_id="WINET-00000002")
    async with serve(second) as second_host:
        first_entry = entry_for(stove_host)
        second_entry = entry_for(second_host, "WINET-00000002")
        for entry in (first_entry, second_entry):
            entry.add_to_hass(hass)
            assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert first_entry.state is ConfigEntryState.LOADED
        assert second_entry.state is ConfigEntryState.LOADED

        registry = er.async_get(hass)
        assert len(registry.entities) == 52
        button = registry.async_get_entity_id("button", DOMAIN, "clear_alarm_WINET-00000002")
        second.registers[2] = 8
        await second_entry.runtime_data.async_refresh()
        await hass.async_block_till_done()
        await hass.services.async_call("button", "press", {"entity_id": button}, blocking=True)
        assert {"key": "022"} in [r.form for r in second.requests]
        assert {"key": "022"} not in [r.form for r in fake.requests]

        for entry in (first_entry, second_entry):
            assert await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()
