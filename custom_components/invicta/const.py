"""Constants for the Invicta integration."""

from __future__ import annotations

from enum import Enum
import logging

from homeassistant.const import (
    Platform,
)

# Base component constants
NAME = "Invicta Integration"
DOMAIN = "invicta"
VERSION = "1.0.0"
ISSUE_URL = "https://github.com/docteurzoidberg/ha-invicta/issues"

LOGGER = logging.getLogger(__package__)

# Platforms
PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.CLIMATE,
    Platform.NUMBER,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.FAN,
]

# Configuration and options
CONF_HOST = "host"

# Defaults

MIN_THERMOSTAT_TEMP = 5
MAX_THERMOSTAT_TEMP = 40


MIN_POWER = 2
MAX_POWER = 5

STARTUP_MESSAGE = f"""
-------------------------------------------------------------------
{NAME}
Version: {VERSION}
This is a custom integration!
If you have any issues with this you need to open an issue here:
{ISSUE_URL}
-------------------------------------------------------------------
"""


class WinetProductModel(Enum):  # type: ignore
    """Module models, numbered as in the module web UI.

    The entity unique IDs contain str() of a member ("WinetProductModel.L023_1"):
    never rename the class or its members.
    """

    # A model number the web UI does not know (the unique IDs then contain
    # "WinetProductModel.UNKNOWN").
    UNKNOWN = -1
    UNSET = 0
    L023_1 = 1
    N100_O047 = 2
    O086 = 3
    L023_2 = 4
    U047 = 5

    @classmethod
    def from_number(cls, number: int) -> WinetProductModel:
        """Model of a number sent by the module; UNKNOWN for a number not in the web UI."""
        try:
            return cls(number)
        except ValueError:
            return cls.UNKNOWN

    def get_message(self) -> str:
        """Model name shown by the module web UI."""
        return {
            "UNKNOWN": "Unknown",
            "UNSET": "Unset",
            "L023_1": "L023 - 1",
            "N100_O047": "N100 / O047",
            "O086": "O086",
            "L023_2": "L023 - 2",
            "U047": "U047",
        }.get(self.name, "UNKNOWN")
