"""Resolve source entity IDs before and after entity registry registration."""

from typing import cast
from unittest.mock import MagicMock

import pytest
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry

from custom_components.foxess_modbus.common.entity_controller import EntityController
from custom_components.foxess_modbus.const import DOMAIN
from custom_components.foxess_modbus.const import ENTITY_ID_PREFIX
from custom_components.foxess_modbus.const import FRIENDLY_NAME
from custom_components.foxess_modbus.const import UNIQUE_ID_PREFIX
from custom_components.foxess_modbus.entities.connection_status_sensor import ConnectionStatusSensor
from custom_components.foxess_modbus.entities.modbus_entity_mixin import get_entity_id
from custom_components.foxess_modbus.entities.site_sensor import SITE_METRICS
from custom_components.foxess_modbus.entities.site_sensor import SiteSensor


@pytest.fixture
def controller(hass: HomeAssistant) -> EntityController:
    controller = MagicMock(spec=EntityController)
    controller.hass = hass
    controller.inverter_details = {ENTITY_ID_PREFIX: "solar_inverter", UNIQUE_ID_PREFIX: "device_1"}
    return cast(EntityController, controller)


@pytest.mark.parametrize("platform", [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.NUMBER, Platform.SELECT])
@pytest.mark.parametrize(
    "prefix, object_id",
    [
        ("", "battery_soc"),
        ("solar_inverter", "solar_inverter_battery_soc"),
        ("Solar Inverter", "solar_inverter_battery_soc"),
    ],
)
def test_unregistered_entity_id_includes_platform(
    controller: EntityController, platform: Platform, prefix: str, object_id: str
) -> None:
    controller.inverter_details[ENTITY_ID_PREFIX] = prefix

    assert get_entity_id(controller, platform, "battery_soc") == f"{platform}.{object_id}"


@pytest.mark.parametrize("platform", [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.NUMBER, Platform.SELECT])
def test_registered_entity_keeps_custom_entity_id(
    hass: HomeAssistant, controller: EntityController, platform: Platform
) -> None:
    registry = entity_registry.async_get(hass)
    entry = registry.async_get_or_create(
        platform, DOMAIN, "foxess_modbus_device_1_battery_soc", suggested_object_id="solar_inverter_battery_soc"
    )
    custom_entity_id = f"{platform}.my_battery_soc"
    registry.async_update_entity(entry.entity_id, new_entity_id=custom_entity_id)

    assert get_entity_id(controller, platform, "battery_soc") == custom_entity_id


@pytest.mark.parametrize("friendly_name", ["", "Inverter", "H3-8"])
def test_device_name_is_not_appended_to_label(controller: EntityController, friendly_name: str) -> None:
    controller.inverter_details[FRIENDLY_NAME] = friendly_name
    entity = ConnectionStatusSensor(controller)
    assert entity.has_entity_name
    assert entity.name == "Connection Status"
    assert entity.entity_id == "sensor.solar_inverter_connection_status"
    assert entity.unique_id == "foxess_modbus_device_1_connection_status"


@pytest.mark.parametrize(
    ("key", "label", "old_id"),
    [
        ("pv_power", "Solar Power", "foxess_parallel_system_solar_power_preview"),
        ("inverter_power", "Inverter AC Power", "foxess_parallel_system_inverter_ac_power_preview"),
    ],
)
def test_parallel_label_preserves_registry_identity(hass: HomeAssistant, key: str, label: str, old_id: str) -> None:
    registry = entity_registry.async_get(hass)
    original = registry.async_get_or_create(Platform.SENSOR, DOMAIN, f"site:pair:{key}", suggested_object_id=old_id)
    registry.async_update_entity(original.entity_id, name="Custom power")
    description = next(desc for desc, _ in SITE_METRICS if desc.key == key)
    entity = SiteSensor("pair", description, {}, {}, {})
    assert entity.name == label
    updated = registry.async_get_or_create(
        Platform.SENSOR, DOMAIN, str(entity.unique_id), suggested_object_id=label, original_name=label
    )
    assert updated.id == original.id
    assert updated.entity_id == f"sensor.{old_id}"
    assert updated.name == "Custom power"
