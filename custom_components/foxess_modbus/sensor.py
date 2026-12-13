"""Sensor platform for foxess_modbus."""

import logging

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .common.types import HassData
from .common.types import InverterModel
from .const import DOMAIN
from .const import H3_METER
from .const import INVERTER_BASE
from .const import INVERTERS
from .const import PARALLEL_SITE
from .entities.connection_status_sensor import ConnectionStatusSensor
from .entities.h3_load_sensor import ManagerProbe
from .entities.modbus_sensor import ModbusSensor
from .entities.site_sensor import SiteMember
from .entities.site_sensor import site_sensors
from .inverter_profiles import create_entities

_LOGGER = logging.getLogger(__package__)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_devices: AddEntitiesCallback) -> None:
    """Setup sensor platform."""

    hass_data: HassData = hass.data[DOMAIN]
    controllers = hass_data[entry.entry_id]["controllers"]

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
        async_add_devices(direct)
        async_add_devices(create_entities(SensorEntity, controller, filter_depends_on_other_entites=True))
    if members:
        async_add_devices(site_sensors(entry.entry_id, entry.options[PARALLEL_SITE], members))
