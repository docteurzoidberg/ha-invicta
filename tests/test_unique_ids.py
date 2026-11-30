"""Entity unique IDs and the device identifier must never change.

They were built with str() of the product model enum, so they contain the enum class
name. The values below were read from a real Home Assistant on 2026-11-30: changing
any of them creates new entities and loses their history.
"""
from types import SimpleNamespace

from homeassistant.helpers.entity import EntityDescription

from custom_components.invicta.api import InvictaApiClient
from custom_components.invicta.binary_sensor import INVICTA_BINARY_SENSORS
from custom_components.invicta.climate import INVICTA_CLIMATES
from custom_components.invicta.coordinator import InvictaDataUpdateCoordinator
from custom_components.invicta.entity import InvictaEntity
from custom_components.invicta.fan import INVICTA_FANS
from custom_components.invicta.sensor import Invicta_SENSORS
from custom_components.invicta.switch import INVICTA_SWITCHES

# platform, unique_id (entity registry of the real Home Assistant, 2026-11-30)
REAL_UNIQUE_IDS = {
    ("binary_sensor", "on_off_WinetProductModel.L023_1"),
    ("binary_sensor", "heating_WinetProductModel.L023_1"),
    ("binary_sensor", "error_offline_WinetProductModel.L023_1"),
    ("binary_sensor", "alarm_extractor_malfunction_WinetProductModel.L023_1"),
    ("binary_sensor", "alarm_failed_ignition_WinetProductModel.L023_1"),
    ("binary_sensor", "alarm_no_pellets_WinetProductModel.L023_1"),
    ("binary_sensor", "alarm_open_pellet_compartment_WinetProductModel.L023_1"),
    ("binary_sensor", "alarm_thermal_safety_WinetProductModel.L023_1"),
    ("binary_sensor", "alarm_smoke_overtemp_WinetProductModel.L023_1"),
    ("binary_sensor", "alarm_smoke_probe_failure_WinetProductModel.L023_1"),
    ("sensor", "power_set_WinetProductModel.L023_1"),
    ("sensor", "temperature_set_WinetProductModel.L023_1"),
    ("sensor", "temperature_read_WinetProductModel.L023_1"),
    ("sensor", "status_WinetProductModel.L023_1"),
    ("sensor", "alarms_WinetProductModel.L023_1"),
    ("sensor", "name_WinetProductModel.L023_1"),
    ("sensor", "host_WinetProductModel.L023_1"),
    ("sensor", "wifi_signal_WinetProductModel.L023_1"),
    ("sensor", "product_model_WinetProductModel.L023_1"),
    ("switch", "on_off_WinetProductModel.L023_1"),
    ("climate", "climate_WinetProductModel.L023_1"),
    ("number", "power_WinetProductModel.L023_1"),
    ("fan", "fan_WinetProductModel.L023_1"),
}

# Added after 2026-11-30: not yet in the real registry, but frozen from now on too.
NEW_UNIQUE_IDS = {
    ("binary_sensor", "firmware_update_WinetProductModel.L023_1"),
}

REAL_DEVICE_IDENTIFIERS = {("Invicta", "WinetProductModel.L023_1]")}


def unique_id(api: InvictaApiClient, description: EntityDescription) -> str:
    coordinator = SimpleNamespace(read_api=api, device_info=None)
    return InvictaEntity(coordinator, description).unique_id  # type: ignore[arg-type]


async def test_unique_ids_are_frozen(api: InvictaApiClient) -> None:
    """Every entity keeps the unique ID it has on the real Home Assistant."""
    await api.poll()
    platforms = {
        "binary_sensor": INVICTA_BINARY_SENSORS,
        "sensor": Invicta_SENSORS,
        "switch": INVICTA_SWITCHES,
        "climate": INVICTA_CLIMATES,
        "fan": INVICTA_FANS,
        "number": (EntityDescription(key="power"),),  # described inline in number.py
    }
    built = {
        (platform, unique_id(api, description))
        for platform, descriptions in platforms.items()
        for description in descriptions
    }
    assert built == REAL_UNIQUE_IDS | NEW_UNIQUE_IDS


async def test_device_identifier_is_frozen(api: InvictaApiClient) -> None:
    """The device keeps its identifier, typo included."""
    await api.poll()
    fake_coordinator = SimpleNamespace(read_api=api, _api=api)
    info = InvictaDataUpdateCoordinator.device_info.fget(fake_coordinator)  # type: ignore[attr-defined]
    assert info["identifiers"] == REAL_DEVICE_IDENTIFIERS
