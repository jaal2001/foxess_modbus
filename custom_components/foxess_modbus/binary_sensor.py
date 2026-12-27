"""Sensor platform for foxess_modbus."""

import logging
from functools import partial

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .common.types import FoxConfigEntry
from .inverter_profiles import create_entities

_LOGGER = logging.getLogger(__package__)

PARALLEL_UPDATES = 0


async def async_setup_entry(
    _hass: HomeAssistant, entry: FoxConfigEntry, async_add_devices: AddEntitiesCallback
) -> None:
    """Setup sensor platform."""

    controllers = entry.runtime_data["controllers"]

    for controller in controllers:
        async_add_devices(create_entities(BinarySensorEntity, controller))
    for probe in entry.runtime_data.get("h3_bms", {}).values():
        probe.when_ready(partial(probe.add_binary_sensor, async_add_devices))
