"""Sensor platform for foxess_modbus."""

import logging

from homeassistant.components.number import NumberEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .common.types import FoxConfigEntry
from .const import INVERTERS
from .const import PARALLEL_SITE
from .entities.h3_limit_number import limit_controls
from .inverter_profiles import create_entities

_LOGGER = logging.getLogger(__package__)

PARALLEL_UPDATES = 1


async def async_setup_entry(
    _hass: HomeAssistant, entry: FoxConfigEntry, async_add_devices: AddEntitiesCallback
) -> None:
    """Setup numbers platform."""

    controllers = entry.runtime_data["controllers"]

    for identifier, controller in zip(entry.data[INVERTERS], controllers, strict=True):
        numbers = create_entities(NumberEntity, controller)
        if PARALLEL_SITE not in entry.options or entry.options[PARALLEL_SITE].get("master") == identifier:
            numbers.extend(limit_controls(controller))
        async_add_devices(numbers)
