"""Sensor platform for foxess_modbus."""

import logging

from homeassistant.components.number import NumberEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .common.types import FoxConfigEntry
from .inverter_profiles import create_entities

_LOGGER = logging.getLogger(__package__)

PARALLEL_UPDATES = 1


async def async_setup_entry(
    _hass: HomeAssistant, entry: FoxConfigEntry, async_add_devices: AddEntitiesCallback
) -> None:
    """Setup numbers platform."""

    controllers = entry.runtime_data["controllers"]

    for controller in controllers:
        async_add_devices(create_entities(NumberEntity, controller))
