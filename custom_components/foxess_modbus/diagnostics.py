"""Report operational settings without exporting raw configuration or identifiers."""

from typing import Any

from homeassistant.core import HomeAssistant

from .common.types import FoxConfigEntry
from .common.types import InverterModel
from .const import H3_METER
from .const import INVERTER_BASE
from .const import MAX_READ
from .const import PARALLEL_SITE
from .const import POLL_RATE


async def async_get_config_entry_diagnostics(_hass: HomeAssistant, entry: FoxConfigEntry) -> dict[str, Any]:
    """Build an allowlist. Exclude network details, names, errors and register data."""
    site = entry.options.get(PARALLEL_SITE, {})
    runtime = getattr(entry, "runtime_data", None)
    devices = []
    for controller in runtime["controllers"] if runtime and runtime.get("ready") else []:
        details = controller.inverter_details
        family = details.get(INVERTER_BASE)
        devices.append(
            {
                "family": next((model.value for model in InverterModel if model.value == family), "unknown"),
                "meter": bool(details.get(H3_METER)),
                "disabled": controller.device_disabled,
                "poll_interval_seconds": details.get(POLL_RATE) if type(details.get(POLL_RATE)) is int else None,
                "max_read": details.get(MAX_READ) if type(details.get(MAX_READ)) is int else None,
            }
        )
    return {
        "entry_version": entry.version,
        "automatic_polling": not entry.pref_disable_polling,
        "parallel_site": bool(site),
        "disable_missing_bms": site.get("disable_missing_bms") is True,
        "inverters": devices,
    }
