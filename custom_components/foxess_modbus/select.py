"""Sensor platform for foxess_modbus."""  # noqa: A005

import logging

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .common.types import FoxConfigEntry
from .inverter_profiles import create_entities

_LOGGER = logging.getLogger(__package__)

PARALLEL_UPDATES = 1


async def async_setup_entry(
    _hass: HomeAssistant, entry: FoxConfigEntry, async_add_devices: AddEntitiesCallback
) -> None:
    """Setup select platform."""

    controllers = entry.runtime_data["controllers"]

    for controller in controllers:
        async_add_devices(create_entities(SelectEntity, controller))
