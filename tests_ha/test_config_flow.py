"""Adding a stove from the user interface."""

from __future__ import annotations

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.invicta.const import DOMAIN

# The module model, as the entries of existing installations are identified.
UNIQUE_ID = "L023 - 1"


async def start(hass: HomeAssistant) -> dict:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "manual_device_entry"
    return result


async def test_add_a_stove(hass: HomeAssistant, stove_host: str) -> None:
    """The address is cleaned up; the entry is identified by the module model."""
    result = await start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": f" http://{stove_host}/ "}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == stove_host
    assert result["data"] == {"host": stove_host}
    assert result["result"].unique_id == UNIQUE_ID
    await hass.async_block_till_done()


async def test_module_does_not_answer(hass: HomeAssistant) -> None:
    result = await start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": "127.0.0.1:9"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}


async def test_same_model_already_configured(hass: HomeAssistant, stove_host: str) -> None:
    """An existing entry is never moved to another address: the flow stops."""
    MockConfigEntry(domain=DOMAIN, data={"host": "10.0.0.2"}, unique_id=UNIQUE_ID).add_to_hass(hass)
    result = await start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": stove_host})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert hass.config_entries.async_entries(DOMAIN)[0].data == {"host": "10.0.0.2"}


async def test_same_address_already_configured(hass: HomeAssistant, stove_host: str) -> None:
    MockConfigEntry(domain=DOMAIN, data={"host": stove_host}, unique_id=UNIQUE_ID).add_to_hass(hass)
    result = await start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": stove_host})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
