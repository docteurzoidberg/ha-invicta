"""Platform for sensor integration."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import ALARM_KEYS, STATUS_KEYS, InvictaApiData
from .coordinator import InvictaConfigEntry
from .entity import InvictaEntity


@dataclass
class InvictaSensorRequiredKeysMixin:
    """Mixin for required keys."""

    value_fn: Callable[[InvictaApiData], float | int | str | datetime | None]


@dataclass
class InvictaSensorEntityDescription(
    SensorEntityDescription,
    InvictaSensorRequiredKeysMixin,
):
    """Describes a sensor entity."""

    attributes_fn: Callable[[InvictaApiData], Mapping[str, Any]] | None = field(default=None)


Invicta_SENSORS: tuple[InvictaSensorEntityDescription, ...] = (
    InvictaSensorEntityDescription(
        key="power_set",
        icon="mdi:fire-circle",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.power_set,
    ),
    InvictaSensorEntityDescription(
        key="temperature_set",
        state_class=SensorStateClass.MEASUREMENT,
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        value_fn=lambda data: data.temperature_set,
    ),
    InvictaSensorEntityDescription(
        key="temperature_read",
        state_class=SensorStateClass.MEASUREMENT,
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        value_fn=lambda data: data.temperature_read,
    ),
    InvictaSensorEntityDescription(
        key="status",
        device_class=SensorDeviceClass.ENUM,
        options=STATUS_KEYS,
        value_fn=lambda data: data.status_key,
    ),
    InvictaSensorEntityDescription(
        key="alarms",
        device_class=SensorDeviceClass.ENUM,
        options=ALARM_KEYS,
        value_fn=lambda data: data.alarm_key,
        attributes_fn=lambda data: {"active_alarms": data.alarm_keys},
    ),
    InvictaSensorEntityDescription(
        key="name",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.name,
    ),
    InvictaSensorEntityDescription(
        key="host",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.host,
        entity_registry_enabled_default=False,
    ),
    InvictaSensorEntityDescription(
        key="wifi_signal",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.signal,
        entity_registry_enabled_default=False,
    ),
    InvictaSensorEntityDescription(
        key="product_model",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.model.get_message(),
        entity_registry_enabled_default=False,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: InvictaConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Define setup entry call."""

    coordinator = entry.runtime_data
    async_add_entities(
        InvictaSensor(coordinator=coordinator, description=description)
        for description in Invicta_SENSORS
    )


class InvictaSensor(InvictaEntity, SensorEntity):
    """Extends InvictaEntity with Sensor specific logic."""

    entity_description: InvictaSensorEntityDescription

    @property
    def native_value(self) -> int | str | datetime | None:
        """Return the state."""
        return self.entity_description.value_fn(self.coordinator.api.data)

    @property
    def extra_state_attributes(self) -> Mapping[str, Any] | None:
        """Extra attributes (every active alarm for the alarms sensor)."""
        if self.entity_description.attributes_fn is None:
            return None
        return self.entity_description.attributes_fn(self.coordinator.api.data)
