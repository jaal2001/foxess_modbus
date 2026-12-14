"""Sensor platform for foxess_modbus."""

import logging

from homeassistant.components.sensor import SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .common.types import FoxConfigEntry
from .common.types import InverterModel
from .const import DOMAIN
from .const import H3_METER
from .const import INVERTER_BASE
from .const import INVERTERS
from .const import PARALLEL_SITE
from .entities.connection_status_sensor import ConnectionStatusSensor
from .entities.h3_load_sensor import ManagerProbe
from .entities.modbus_battery_sensor import ModbusBatterySensor
from .entities.modbus_sensor import ModbusSensor
from .entities.site_sensor import SiteMember
from .entities.site_sensor import site_sensors
from .inverter_profiles import create_entities

_LOGGER = logging.getLogger(__package__)

PARALLEL_UPDATES = 0


_BMS_KEYS = frozenset(
    {
        "battery_soc",
        "battery_soh",
        "battery_temp",
        "bms_cell_temp_high",
        "bms_cell_temp_low",
        "bms_cell_mv_high",
        "bms_cell_mv_low",
        "bms_kwh_remaining",
    }
)


def _configure_bms(registry: er.EntityRegistry, entry_id: str, sensor: ModbusBatterySensor, disable: bool) -> None:
    """Only restore integration-disabled sensors, never override user or device choices."""
    if sensor.entity_description.key not in _BMS_KEYS:
        return
    if disable:
        sensor.disable_by_default()
    entity_id = registry.async_get_entity_id("sensor", DOMAIN, sensor.unique_id)
    if not entity_id or not (row := registry.async_get(entity_id)) or row.config_entry_id != entry_id:
        return
    if disable and row.disabled_by is None:
        registry.async_update_entity(entity_id, disabled_by=er.RegistryEntryDisabler.INTEGRATION)
    elif not disable and row.disabled_by is er.RegistryEntryDisabler.INTEGRATION:
        registry.async_update_entity(entity_id, disabled_by=None)


async def async_setup_entry(hass: HomeAssistant, entry: FoxConfigEntry, async_add_devices: AddEntitiesCallback) -> None:
    """Setup sensor platform."""

    controllers = entry.runtime_data["controllers"]

    site = entry.options.get(PARALLEL_SITE, {})
    capacities = site.get("capacities", {})
    ids = set(entry.data[INVERTERS])
    masters = [i for i, c in zip(entry.data[INVERTERS], controllers, strict=True) if c.inverter_details.get(H3_METER)]
    manage = (
        site.get("disable_missing_bms") is True
        and len(ids) == 2
        and set(capacities) == ids
        and masters == [site.get("master")]
        and all(c.inverter_details[INVERTER_BASE] == InverterModel.H3 for c in controllers)
    )
    members = {}
    for identifier, controller in zip(entry.data[INVERTERS], controllers, strict=True):
        if controller.inverter_details.get(H3_METER) and controller.inverter_details[INVERTER_BASE] == InverterModel.H3:
            controller.register_modbus_entity(ManagerProbe())
        async_add_devices([ConnectionStatusSensor(controller)])
        # We have to add sensors which don't depend on other sensors, before we add the sensors which *do* depend on
        # other sensors (like the integration sensors), otherwise HA crashes when trying to create the IntegrationSensor
        # because it can't find the sensor it depends on. See https://github.com/nathanmarlor/foxess_modbus/issues/886
        direct = create_entities(SensorEntity, controller, filter_depends_on_other_entites=False)
        if PARALLEL_SITE in entry.options:
            members[identifier] = SiteMember(
                controller,
                {sensor.entity_description.key: sensor for sensor in direct if isinstance(sensor, ModbusSensor)},
            )
        if controller.inverter_details[INVERTER_BASE] == InverterModel.H3:
            for sensor in direct:
                if isinstance(sensor, ModbusBatterySensor):
                    _configure_bms(er.async_get(hass), entry.entry_id, sensor, manage and capacities[identifier] == 0)
        async_add_devices(direct)
        async_add_devices(create_entities(SensorEntity, controller, filter_depends_on_other_entites=True))
    if members:
        async_add_devices(site_sensors(entry.entry_id, site, members))
