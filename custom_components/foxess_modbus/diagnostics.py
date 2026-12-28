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
from .zero_diagnostics import ZeroDiagnostics


async def async_get_config_entry_diagnostics(_hass: HomeAssistant, entry: FoxConfigEntry) -> dict[str, Any]:
    """Build an allowlist. Exclude network details, names, errors and raw register values."""
    site = entry.options.get(PARALLEL_SITE, {})
    runtime = getattr(entry, "runtime_data", None)
    devices: list[dict[str, Any]] = []
    counters = runtime.get("lifetime_sensors", []) if runtime else []
    daily = runtime.get("daily_sensors", []) if runtime else []
    controllers = runtime["controllers"] if runtime and runtime.get("ready") else []
    for index, controller in enumerate(controllers):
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
        observer = getattr(controller, "zero_diagnostics", None)
        if isinstance(observer, ZeroDiagnostics):
            devices[-1]["zero_diagnostics"] = observer.report()
        failures = getattr(controller, "limit_verification_failures", None)
        if type(failures) is int:
            devices[-1]["limit_verification_failures"] = failures
        if index < len(daily):
            devices[-1]["rejected_daily_zero_samples"] = {
                sensor.entity_description.key: sensor.rejected_zero_samples
                for sensor in daily[index]
                if sensor.rejected_zero_samples
            }
        if index < len(counters):
            devices[-1]["rejected_lifetime_zero_samples"] = {
                sensor.entity_description.key: sensor.rejected_zero_samples
                for sensor in counters[index]
                if sensor.rejected_zero_samples
            }
    return {
        "entry_version": entry.version,
        "automatic_polling": not entry.pref_disable_polling,
        "parallel_site": bool(site),
        "inverters": devices,
    }
