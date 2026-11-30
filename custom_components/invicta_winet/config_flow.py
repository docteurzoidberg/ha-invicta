"""Config flow: pick a discovered WiNET module, or enter its address."""

from __future__ import annotations

from typing import Any

from aiopelletstove import (
    DISCOVERY_PORT,
    DiscoveredModule,
    PelletStoveError,
    async_discover,
    async_get_module_id,
)
from homeassistant import config_entries
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
)
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo
import voluptuous as vol

from .api import InvictaApiClient
from .const import CONF_HOST, DOMAIN, LOGGER

CONF_MODULE = "module"
MANUAL_ENTRY = "manual"

# Where and how long discovery looks for modules (changed by the tests).
DISCOVERY_TARGET = "255.255.255.255"
DISCOVERY_WAIT = 2.0


def normalize_host(host: str) -> str:
    """Host as entered, without spaces, scheme or trailing slash."""
    host = host.strip()
    for scheme in ("http://", "https://"):
        if host.lower().startswith(scheme):
            host = host[len(scheme) :]
    return host.rstrip("/")


def discovered_host(ip: str) -> str:
    """Address to read a discovered module at (changed by the tests)."""
    return ip


class CannotConnect(Exception):
    """The module answered discovery but not the register read."""


class ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Add an Invicta stove; entries are identified by the module's WINET-… identifier."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the flow."""
        self._discovered: dict[str, DiscoveredModule] = {}
        self._host = ""
        self._module_id = ""

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """List the modules found on the network, or go to the address form."""
        if user_input is not None:
            choice = user_input[CONF_MODULE]
            if choice == MANUAL_ENTRY or choice not in self._discovered:
                return await self.async_step_manual()
            module = self._discovered[choice]
            host = discovered_host(module.host)
            try:
                return await self._async_create(host, module.module_id)
            except CannotConnect:
                self._host = host
                return await self.async_step_manual(errors={"base": "cannot_connect"})

        try:
            found = await async_discover(
                DISCOVERY_WAIT, target=DISCOVERY_TARGET, port=DISCOVERY_PORT
            )
        except PelletStoveError as err:
            LOGGER.debug("Discovery failed: %s", err)
            found = []
        configured = self._async_current_ids(include_ignore=False)
        self._discovered = {m.module_id: m for m in found if m.module_id not in configured}
        if not self._discovered:
            return await self.async_step_manual()

        options = [
            SelectOptionDict(value=m.module_id, label=f"{m.module_id} ({m.host})")
            for m in self._discovered.values()
        ]
        options.append(SelectOptionDict(value=MANUAL_ENTRY, label=MANUAL_ENTRY))
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_MODULE): SelectSelector(
                        SelectSelectorConfig(options=options, translation_key=CONF_MODULE)
                    )
                }
            ),
        )

    async def async_step_dhcp(self, discovery_info: DhcpServiceInfo) -> ConfigFlowResult:
        """A WiNET module (host name WINET-…) asked for an address on the network."""
        host = discovered_host(discovery_info.ip)
        try:
            module_id = await async_get_module_id(discovery_info.ip, port=DISCOVERY_PORT)
        except PelletStoveError as err:
            LOGGER.debug("No discovery answer from %s: %s", discovery_info.ip, err)
            return self.async_abort(reason="cannot_connect")
        await self.async_set_unique_id(module_id)
        # A stove already set up: follow its new address.
        self._abort_if_unique_id_configured(updates={CONF_HOST: host})
        self._host = host
        self._module_id = module_id
        self.context["title_placeholders"] = {"name": module_id}
        return await self.async_step_discovery_confirm()

    async def async_step_discovery_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask before adding a module found by DHCP discovery."""
        if user_input is not None:
            try:
                return await self._async_create(self._host, self._module_id)
            except CannotConnect:
                return self.async_abort(reason="cannot_connect")
        self._set_confirm_only()
        return self.async_show_form(
            step_id="discovery_confirm",
            description_placeholders={"module_id": self._module_id, "host": self._host},
        )

    async def async_step_manual(
        self,
        user_input: dict[str, Any] | None = None,
        errors: dict[str, str] | None = None,
    ) -> ConfigFlowResult:
        """Address of the module, for a module discovery did not find."""
        errors = dict(errors or {})
        if user_input is not None:
            self._host = normalize_host(user_input[CONF_HOST])
            try:
                module_id = await async_get_module_id(self._host, port=DISCOVERY_PORT)
            except PelletStoveError as err:
                LOGGER.debug("No discovery answer from %s: %s", self._host, err)
                errors["base"] = "no_discovery_answer"
            else:
                try:
                    return await self._async_create(self._host, module_id)
                except CannotConnect:
                    errors["base"] = "cannot_connect"

        return self.async_show_form(
            step_id="manual",
            errors=errors,
            data_schema=vol.Schema({vol.Required(CONF_HOST, default=self._host): str}),
        )

    async def _async_create(self, host: str, module_id: str) -> ConfigFlowResult:
        """Create the entry, or give a known stove its new address."""
        await self.async_set_unique_id(module_id, raise_on_progress=False)
        # The same module at another address: the stove got a new IP address.
        self._abort_if_unique_id_configured(updates={CONF_HOST: host})
        api = InvictaApiClient(session=async_get_clientsession(self.hass), host=host)
        try:
            await api.poll()
        except PelletStoveError as err:
            LOGGER.debug("Reading %s failed: %s", host, err)
            raise CannotConnect from err
        name = api.data.name
        title = name if name and name != "NO NAME" else f"Invicta {module_id}"
        return self.async_create_entry(title=title, data={CONF_HOST: host})
