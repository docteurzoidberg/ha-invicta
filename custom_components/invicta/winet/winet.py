"""Winet-Control API"""
from __future__ import annotations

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


class WinetAPILocal:
    """Bottom level API. handle http communication with the local winet module"""

    def __init__(self, session: aiohttp.ClientSession, stove_ip: str) -> None:
        """Initialize Winet local api."""
        self._session = session
        self._stove_ip = stove_ip

    def _headers(self) -> dict[str, str]:
        """Headers sent by the module web UI."""
        return {
            "Access-Control-Request-Method": "POST",
            "Host": f"{self._stove_ip}",
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:105.0) Gecko/20100101 Firefox/105.0",
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "Accept-Encoding": "gzip, deflate",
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
            async with aiohttp.ClientSession() as session:
                async with session.post(url, data=data, headers=self._headers()) as response:
                    if response.status != 200:
                        raise WinetResponseError(f"{url} answered HTTP {response.status}")
                    body = await response.text()
        except WinetResponseError:
            raise
        except (aiohttp.ClientError, OSError, TimeoutError) as exc:
            raise WinetConnectionError(f"Cannot reach {url}: {exc!r}") from exc

        try:
            json_data = json.loads(body)
        except JSONDecodeError as exc:
            raise WinetResponseError(f"{url} answered a non-JSON body: {body[:80]!r}") from exc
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
