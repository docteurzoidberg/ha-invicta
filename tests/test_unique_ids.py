"""Entity unique IDs and the device identifier come from the module's WINET identifier.

The entry's unique ID is the WINET-… identifier the module gives in its UDP discovery
answer: two stoves, even of the same module model, never share an ID. Once a stove is
set up, these IDs must not change, or Home Assistant creates new entities.
"""

from types import SimpleNamespace

from homeassistant.helpers.entity import EntityDescription

from custom_components.invicta_winet.api import InvictaApiClient
from custom_components.invicta_winet.binary_sensor import INVICTA_BINARY_SENSORS
from custom_components.invicta_winet.button import CLEAR_ALARM
from custom_components.invicta_winet.climate import INVICTA_CLIMATES
from custom_components.invicta_winet.const import DOMAIN
from custom_components.invicta_winet.coordinator import InvictaDataUpdateCoordinator
from custom_components.invicta_winet.entity import InvictaEntity
from custom_components.invicta_winet.fan import INVICTA_FANS
from custom_components.invicta_winet.sensor import Invicta_SENSORS
from custom_components.invicta_winet.switch import INVICTA_SWITCHES

MODULE_ID = "WINET-0A1B2C3D"

PLATFORMS = {
    "binary_sensor": INVICTA_BINARY_SENSORS,
    "button": (CLEAR_ALARM,),
    "sensor": Invicta_SENSORS,
    "switch": INVICTA_SWITCHES,
    "climate": INVICTA_CLIMATES,
    "fan": INVICTA_FANS,
    "number": (EntityDescription(key="power"),),  # described inline in number.py
}


def unique_id(api: InvictaApiClient, description: EntityDescription, module_id: str) -> str:
    coordinator = SimpleNamespace(api=api, device_info=None, module_id=module_id)
    return InvictaEntity(coordinator, description).unique_id  # type: ignore[arg-type]


async def test_unique_ids(api: InvictaApiClient) -> None:
    """<key>_<WINET identifier>, unique within each platform."""
    await api.poll()
    for platform, descriptions in PLATFORMS.items():
        ids = [unique_id(api, d, MODULE_ID) for d in descriptions]
        assert ids == [f"{d.key}_{MODULE_ID}" for d in descriptions], platform
        assert len(set(ids)) == len(ids), platform


async def test_two_stoves_of_the_same_model(api: InvictaApiClient) -> None:
    """Same module model, different modules: no shared unique ID."""
    await api.poll()
    first = {unique_id(api, d, "WINET-00000001") for d in Invicta_SENSORS}
    second = {unique_id(api, d, "WINET-00000002") for d in Invicta_SENSORS}
    assert not first & second


async def test_device_identifier(api: InvictaApiClient) -> None:
    await api.poll()
    fake_coordinator = SimpleNamespace(api=api, _api=api, module_id=MODULE_ID)
    info = InvictaDataUpdateCoordinator.device_info.fget(fake_coordinator)  # type: ignore[attr-defined]
    assert info["identifiers"] == {(DOMAIN, MODULE_ID)}
    assert info["serial_number"] == MODULE_ID
