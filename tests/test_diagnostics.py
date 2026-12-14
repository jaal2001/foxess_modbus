"""The diagnostic payload must never copy arbitrary user inputs."""

from unittest.mock import MagicMock

from homeassistant.core import HomeAssistant

from custom_components.foxess_modbus.diagnostics import async_get_config_entry_diagnostics


async def test_diagnostics_allowlist(hass: HomeAssistant) -> None:
    private = "private.example"
    controller = MagicMock(
        inverter_details={
            "host": private,
            "friendly_name": private,
            "inverter_base": private,
            "max_read": private,
            "poll_rate": 10,
        },
        device_disabled=False,
    )
    entry = MagicMock(
        version=7,
        pref_disable_polling=False,
        runtime_data={"controllers": [controller], "ready": True},
        options={"parallel_site": {"master": private, "disable_missing_bms": True}},
    )
    result = await async_get_config_entry_diagnostics(hass, entry)
    assert private not in str(result)
    assert "disable_missing_bms" not in result
    assert result["inverters"] == [
        {"family": "unknown", "meter": False, "disabled": False, "poll_interval_seconds": 10, "max_read": None}
    ]
