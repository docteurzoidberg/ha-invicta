"""Support for Invicta Binary Sensors."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import InvictaApiData
from .coordinator import InvictaConfigEntry
from .entity import InvictaEntity


@dataclass
class InvictaBinarySensorRequiredKeysMixin:
    """Mixin for required keys."""

    value_fn: Callable[[InvictaApiData], bool | None]


@dataclass
class InvictaBinarySensorEntityDescription(
    BinarySensorEntityDescription, InvictaBinarySensorRequiredKeysMixin
):
    """Describes a binary sensor entity."""


INVICTA_BINARY_SENSORS: tuple[InvictaBinarySensorEntityDescription, ...] = (
    InvictaBinarySensorEntityDescription(
        key="on_off",
        icon="mdi:power",
        value_fn=lambda data: data.is_on,
    ),
    InvictaBinarySensorEntityDescription(
        key="heating",
        icon="mdi:fire",
        value_fn=lambda data: data.is_heating,
    ),
    InvictaBinarySensorEntityDescription(
        # On when the stove reports a status the integration does not know. The key
        # stays "error_offline" (unique ID); an unreachable module makes every entity
        # unavailable instead.
        key="error_offline",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.error_offline,
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
    InvictaBinarySensorEntityDescription(
        key="alarm_extractor_malfunction",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.alarm_extractor_malfunction,
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
    InvictaBinarySensorEntityDescription(
        key="alarm_failed_ignition",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.alarm_failed_ignition,
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
    InvictaBinarySensorEntityDescription(
        key="alarm_no_pellets",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.alarm_no_pellets,
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
    InvictaBinarySensorEntityDescription(
        key="alarm_open_pellet_compartment",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.alarm_open_pellet_compartment,
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
    InvictaBinarySensorEntityDescription(
        key="alarm_thermal_safety",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.alarm_thermal_safety,
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
    InvictaBinarySensorEntityDescription(
        key="alarm_smoke_overtemp",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.alarm_smoke_overtemp,
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
    InvictaBinarySensorEntityDescription(
        key="firmware_update",
        entity_category=EntityCategory.DIAGNOSTIC,
        # None (unknown) until the module status has been read.
        value_fn=lambda data: data.firmware_update,
        device_class=BinarySensorDeviceClass.UPDATE,
    ),
    InvictaBinarySensorEntityDescription(
        key="alarm_smoke_probe_failure",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.alarm_smoke_probe_failure,
        device_class=BinarySensorDeviceClass.PROBLEM,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: InvictaConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up a Invicta On/Off Sensor."""
    coordinator = entry.runtime_data

    async_add_entities(
        InvictaBinarySensor(coordinator=coordinator, description=description)
        for description in INVICTA_BINARY_SENSORS
    )


class InvictaBinarySensor(InvictaEntity, BinarySensorEntity):
    """Extends InvictaEntity with Binary Sensor specific logic."""

    entity_description: InvictaBinarySensorEntityDescription

    @property
    def is_on(self) -> bool | None:
        """Use this to get the correct value."""
        return self.entity_description.value_fn(self.coordinator.api.data)
