"""Adding a stove from the user interface: discovered module or address."""

from __future__ import annotations

from homeassistant.config_entries import SOURCE_DHCP, SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.invicta_winet.const import DOMAIN
from tests.fake_winet import FakeWinet

MODULE_ID = "WINET-0000F00D"


@pytest.fixture(autouse=True)
def discovery(monkeypatch: pytest.MonkeyPatch, discovery_port: int, stove_host: str) -> None:
    """Discovery and identification reach the fake module's UDP responder."""
    monkeypatch.setattr(
        "custom_components.invicta_winet.config_flow.DISCOVERY_PORT", discovery_port
    )
    # The fake serves HTTP on a free port, not on port 80 of the address that answered.
    monkeypatch.setattr(
        "custom_components.invicta_winet.config_flow.discovered_host", lambda ip: stove_host
    )


async def start(hass: HomeAssistant) -> dict:
    return await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})


async def test_pick_a_discovered_module(hass: HomeAssistant, stove_host: str) -> None:
    result = await start(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    options = result["data_schema"].schema["module"].config["options"]
    assert [o["value"] for o in options] == [MODULE_ID, "manual"]

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"module": MODULE_ID}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == f"Invicta {MODULE_ID}"
    assert result["data"] == {"host": stove_host}
    assert result["result"].unique_id == MODULE_ID
    await hass.async_block_till_done()


async def test_enter_an_address(hass: HomeAssistant, stove_host: str, fake: FakeWinet) -> None:
    """Nothing discovered: the address form; the address is cleaned up."""
    fake.discovery_answers = False
    fake.name = "Poele salon"
    result = await start(hass)
    assert result["step_id"] == "manual"
    fake.discovery_answers = True
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": f" http://{stove_host}/ "}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Poele salon"
    assert result["data"] == {"host": stove_host}
    assert result["result"].unique_id == MODULE_ID
    await hass.async_block_till_done()


async def test_choose_to_enter_an_address(hass: HomeAssistant) -> None:
    result = await start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"module": "manual"})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "manual"


async def test_no_discovery_answer(hass: HomeAssistant, stove_host: str, fake: FakeWinet) -> None:
    fake.discovery_answers = False
    result = await start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": stove_host})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "no_discovery_answer"}


async def test_module_does_not_answer(hass: HomeAssistant, fake: FakeWinet) -> None:
    """Discovery answers, the register read does not."""
    fake.discovery_answers = False
    result = await start(hass)
    fake.discovery_answers = True
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": "127.0.0.1:9"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}


async def test_known_stove_gets_its_new_address(
    hass: HomeAssistant, stove_host: str, fake: FakeWinet
) -> None:
    """The same module at another address: the entry takes the new address."""
    entry = MockConfigEntry(domain=DOMAIN, data={"host": "10.0.0.2"}, unique_id=MODULE_ID)
    entry.add_to_hass(hass)
    result = await start(hass)
    # Already set up: not offered by discovery, so the address form comes.
    assert result["step_id"] == "manual"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"host": stove_host})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert entry.data == {"host": stove_host}


DHCP = DhcpServiceInfo(ip="127.0.0.1", hostname="winet-0000f00d", macaddress="e098060000f0")


async def start_dhcp(hass: HomeAssistant) -> dict:
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_DHCP}, data=DHCP
    )


async def test_dhcp_offers_a_new_module(hass: HomeAssistant, stove_host: str) -> None:
    result = await start_dhcp(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "discovery_confirm"
    assert result["description_placeholders"] == {"module_id": MODULE_ID, "host": stove_host}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == MODULE_ID
    assert result["data"] == {"host": stove_host}
    await hass.async_block_till_done()


async def test_dhcp_follows_a_known_stove(hass: HomeAssistant, stove_host: str) -> None:
    """A stove already set up that got a new address: the entry follows it."""
    entry = MockConfigEntry(domain=DOMAIN, data={"host": "10.0.0.2"}, unique_id=MODULE_ID)
    entry.add_to_hass(hass)
    result = await start_dhcp(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    assert entry.data == {"host": stove_host}


async def test_dhcp_module_does_not_answer(hass: HomeAssistant, fake: FakeWinet) -> None:
    fake.discovery_answers = False
    result = await start_dhcp(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "cannot_connect"
