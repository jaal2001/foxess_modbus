"""Sensor platform for foxess_modbus."""

import logging
from dataclasses import replace
from functools import partial

from homeassistant.components.sensor import SensorEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.storage import Store

from .common.types import FoxConfigEntry
from .common.types import InverterModel
from .const import DOMAIN
from .const import INVERTER_BASE
from .const import INVERTERS
from .const import PARALLEL_SITE
from .entities.connection_status_sensor import ConnectionStatusSensor
from .entities.h3_limits import h3_limits
from .entities.h3_load_sensor import ManagerProbe
from .entities.h3_pv_sensor import H3PVSensor
from .entities.h3_pv_sensor import pv_diagnostics
from .entities.modbus_battery_sensor import ModbusBatterySensor
from .entities.modbus_inverter_state_sensor import h3_inverter_state
from .entities.modbus_sensor import BatteryEnergySensor
from .entities.modbus_sensor import DailyEnergySensor
from .entities.modbus_sensor import LifetimeEnergySensor
from .entities.modbus_sensor import ModbusSensor
from .entities.site_sensor import SiteMember
from .entities.site_sensor import site_sensors
from .inverter_profiles import create_entities

_LOGGER = logging.getLogger(__package__)

PARALLEL_UPDATES = 0


async def async_setup_entry(hass: HomeAssistant, entry: FoxConfigEntry, async_add_devices: AddEntitiesCallback) -> None:
    """Setup sensor platform."""

    controllers = entry.runtime_data["controllers"]

    site = entry.options.get(PARALLEL_SITE, {})
    battery_sensors: dict[str, set[str]] = {}
    entry.runtime_data["battery_sensors"] = battery_sensors
    lifetime_sensors: list[list[LifetimeEnergySensor]] = []
    entry.runtime_data["lifetime_sensors"] = lifetime_sensors
    daily: list[list[DailyEnergySensor | BatteryEnergySensor]] = []
    entry.runtime_data["daily_sensors"] = daily
    guarded: list[LifetimeEnergySensor] = []
    entry.runtime_data["battery_counters"] = guarded
    energy_sensors: dict[str, dict[str, str]] = {}
    entry.runtime_data["energy_sensors"] = energy_sensors
    members = {}
    for identifier, controller in zip(entry.data[INVERTERS], controllers, strict=True):
        if controller.inverter_details[INVERTER_BASE] == InverterModel.H3:
            controller.register_modbus_entity(ManagerProbe())
        async_add_devices([ConnectionStatusSensor(controller)])
        # We have to add sensors which don't depend on other sensors, before we add the sensors which *do* depend on
        # other sensors (like the integration sensors), otherwise HA crashes when trying to create the IntegrationSensor
        # because it can't find the sensor it depends on. See https://github.com/nathanmarlor/foxess_modbus/issues/886
        direct = create_entities(SensorEntity, controller, filter_depends_on_other_entites=False)
        # AC3 and other models share the H3 register profile. Keep their entities unchanged.
        if controller.inverter_details[INVERTER_BASE] == InverterModel.H3:
            direct.append(h3_inverter_state(controller))
            for item in direct:
                if isinstance(item, ModbusSensor) and item.entity_description.key == "state_code":
                    item.entity_description = replace(
                        item.entity_description, entity_category=EntityCategory.DIAGNOSTIC
                    )
        for sensor in direct:
            if isinstance(sensor, LifetimeEnergySensor):
                sensor.store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.{identifier}.{sensor.entity_description.key}")
                guarded.append(sensor)
        daily.append(
            [
                sensor
                for sensor in direct
                if isinstance(sensor, (DailyEnergySensor, BatteryEnergySensor))
                and sensor.entity_description.key.endswith("_today")
            ]
        )
        lifetime_sensors.append(
            [
                sensor
                for sensor in direct
                if isinstance(sensor, LifetimeEnergySensor) and sensor.entity_description.key.endswith("_total")
            ]
        )
        controller.zero_diagnostics.counters = lifetime_sensors[-1]
        if any(isinstance(sensor, H3PVSensor) for sensor in direct):
            direct.extend(pv_diagnostics(controller))
            direct.extend(h3_limits(controller))
        if PARALLEL_SITE in entry.options:
            registry = er.async_get(hass)
            inputs = {}
            for sensor in direct:
                if not isinstance(sensor, ModbusSensor):
                    continue
                key = sensor.entity_description.key
                # A user can disable a spare input. Never infer absence from a zero or a failed read.
                if key.startswith("pv") and key.endswith("_power"):
                    row = registry.async_get(sensor.entity_id)
                    if row and row.unique_id == sensor.unique_id and row.disabled_by is er.RegistryEntryDisabler.USER:
                        continue
                inputs[key] = sensor
            members[identifier] = SiteMember(controller, inputs)
        battery_sensors[identifier] = {sensor.unique_id for sensor in direct if isinstance(sensor, ModbusBatterySensor)}
        async_add_devices(direct)
        derived = create_entities(SensorEntity, controller, filter_depends_on_other_entites=True)
        async_add_devices(derived)
        energy_sensors[identifier] = {
            item.entity_description.key: item.unique_id
            for item in [*direct, *derived]
            if getattr(item, "entity_description", None)
            and item.unique_id
            and item.entity_description.key.endswith(("_total", "_power"))
        }
    for probe in entry.runtime_data.get("h3_bms", {}).values():
        probe.when_ready(partial(probe.add_sensors, async_add_devices))
    if members:
        async_add_devices(site_sensors(entry.entry_id, site, members))
