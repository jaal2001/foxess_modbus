"""Review a battery counter jump without touching Modbus or recorder history."""

import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.core import ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service import async_register_admin_service

from ..const import DOMAIN


def register(hass: HomeAssistant) -> None:
    async def resolve(call: ServiceCall) -> None:
        matches = [
            sensor
            for entry in hass.config_entries.async_entries(DOMAIN)
            if entry.state is ConfigEntryState.LOADED and entry.runtime_data.get("ready")
            for sensor in entry.runtime_data.get("battery_counters", [])
            if sensor.entity_id == call.data["entity_id"] and sensor.hass is hass
        ]
        if len(matches) != 1:
            raise HomeAssistantError("Select one active FoxESS battery charge or discharge counter")
        await matches[0].async_correct(call.data["offset_kwh"])

    async_register_admin_service(
        hass,
        DOMAIN,
        "resolve_battery_counter",
        resolve,
        vol.Schema(
            {
                vol.Required("entity_id"): cv.entity_id,
                vol.Required("offset_kwh"): vol.All(vol.Coerce(float), vol.Range(min=0)),
            }
        ),
    )
