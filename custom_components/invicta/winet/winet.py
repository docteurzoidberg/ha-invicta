"""Winet-Control API"""
from __future__ import annotations

import asyncio
import json
import logging
from json import JSONDecodeError
from typing import Any

import aiohttp
from pydantic import ValidationError

from .const import (
    WinetRegister,
    WinetRegisterCategory,
    WinetRegisterKey,
)
from .exceptions import WinetConnectionError, WinetResponseError
from .model import WinetGetRegisterResult

LOGGER = logging.getLogger(__package__)

# Seconds allowed for one request, connection included.
REQUEST_TIMEOUT = 10.0


class WinetAPILocal:
    """Bottom level API. handle http communication with the local winet module"""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        stove_ip: str,
        timeout: float = REQUEST_TIMEOUT,
    ) -> None:
        """Initialize Winet local api.

        The session is shared (Home Assistant's); requests are sent one at a time,
        like the module web UI does, because the module serves them sequentially.
        """
        self._session = session
        self._stove_ip = stove_ip
        self._timeout = aiohttp.ClientTimeout(total=timeout)
        self._lock = asyncio.Lock()

    def _headers(self) -> dict[str, str]:
        """Headers of the module web UI requests that matter to the module."""
        return {
            "Accept": "application/json, text/javascript, */*; q=0.01",
            # The web UI labels its urlencoded body as JSON; the module expects that.
            "Content-Type": "application/json; charset=utf-8",
            "X-Requested-With": "XMLHttpRequest",
            "Origin": f"http://{self._stove_ip}",
            "Referer": f"http://{self._stove_ip}/management.html",
        }

    async def _post(self, endpoint: str, data: dict[str, str]) -> dict[str, Any]:
        """Post a urlencoded form to an /ajax/ endpoint and return the decoded JSON object.

        Raises WinetConnectionError when the module cannot be reached and
        WinetResponseError when its answer is not a JSON object.
        """
        url = f"http://{self._stove_ip}/ajax/{endpoint}"
        LOGGER.debug("Posting to %s, data=%s", url, data)
        try:
            async with self._lock:
                async with self._session.post(
                    url, data=data, headers=self._headers(), timeout=self._timeout
                ) as response:
                    if response.status != 200:
                        raise WinetResponseError(f"{url} answered HTTP {response.status}")
                    body = await response.text()
        except WinetResponseError:
            raise
        except (aiohttp.ClientError, OSError, TimeoutError) as exc:
            raise WinetConnectionError(f"Cannot reach {url}: {exc!r}") from exc

        # The module sometimes appends the start of a second HTTP response after the
        # JSON body (seen after a 022 toggle): decode the leading JSON value only.
        text = body.lstrip()
        try:
            json_data, end = json.JSONDecoder().raw_decode(text)
        except JSONDecodeError as exc:
            raise WinetResponseError(f"{url} answered a non-JSON body: {body[:80]!r}") from exc
        if text[end:].strip():
            LOGGER.debug("Ignored trailing data after the JSON body: %r", text[end:][:80])
        if not isinstance(json_data, dict):
            raise WinetResponseError(f"{url} answered an unexpected body: {body[:80]!r}")
        LOGGER.debug("Received: %s", json_data)
        return json_data

    async def get_registers(
        self,
        key: WinetRegisterKey,
        category: WinetRegisterCategory = WinetRegisterCategory.NONE,
    ) -> WinetGetRegisterResult | None:
        """Read the registers of a category (key 020), or send a command key such as 022.

        Returns the parsed registers for a read, and None for a command, which the
        module acknowledges with {"result": true}.
        """
        data = {"key": key.value}
        if category != WinetRegisterCategory.NONE:
            data["category"] = str(category.value)

        json_data = await self._post("get-registers", data)
        if "result" in json_data:
            if json_data["result"] is not True:
                LOGGER.warning("Command %s was not acknowledged: %s", key.value, json_data)
            return None
        try:
            return WinetGetRegisterResult(**json_data)
        except ValidationError as exc:
            raise WinetResponseError(f"Cannot parse registers: {json_data}") from exc

    async def get_status(self) -> dict[str, Any]:
        """Read the module status (status.html): firmware version, update flag, network."""
        return await self._post("get-status", {})

    async def set_register(
        self, registerid: WinetRegister, value: int, key="002", memory=1
    ) -> None:
        """Write a raw register value (key=002&memory=1&regId=R&value=V)."""
        data = {
            "key": key,
            "memory": str(memory),
            "regId": str(registerid.value),
            "value": str(value),
        }
        json_data = await self._post("set-register", data)
        if json_data.get("result") is not True:
            LOGGER.warning("Register %s write was not acknowledged: %s", registerid.value, json_data)
