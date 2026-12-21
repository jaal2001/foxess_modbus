"""Access checks, register limits, validation and lifecycle for service handlers."""

from datetime import time
from typing import Any
from unittest.mock import AsyncMock
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import Context
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.exceptions import Unauthorized

from custom_components.foxess_modbus import async_setup
from custom_components.foxess_modbus.const import DOMAIN
from custom_components.foxess_modbus.services.read_registers_service import _READ_SCHEMA
from custom_components.foxess_modbus.services.update_charge_period_service import ChargePeriod
from custom_components.foxess_modbus.services.update_charge_period_service import _set_charge_periods
from custom_components.foxess_modbus.services.write_registers_service import _WRITE_SCHEMA

READ = {"inverter": "unit", "type": "holding", "start_address": 0, "count": 1}
WRITE = {"friendly_name": "unit", "start_address": 0, "values": "-1, 0,65535"}


@pytest.mark.parametrize(
    "changes",
    [
        {"count": 0},
        {"count": 126},
        {"count": True},
        {"count": 1.5},
        {"count": "1.0"},
        {"start_address": -1},
        {"start_address": 65536},
        {"start_address": 65535, "count": 2},
    ],
)
def test_bad_read(changes: dict[str, Any]) -> None:
    with pytest.raises(vol.Invalid):
        _READ_SCHEMA({**READ, **changes})


@pytest.mark.parametrize(
    "changes",
    [
        {"values": ""},
        {"values": "-32769"},
        {"values": "65536"},
        {"values": "a"},
        {"values": "1,,3"},
        {"values": "1,2,"},
        {"values": 1.5},
        {"values": False},
        {"values": "0," * 123 + "1"},
        {"values": " " * 2048 + "2"},
        {"start_address": 65534},
        {"start_address": -1},
    ],
)
def test_bad_write(changes: dict[str, Any]) -> None:
    with pytest.raises(vol.Invalid):
        _WRITE_SCHEMA({**WRITE, **changes})


def test_valid_boundaries() -> None:
    assert _READ_SCHEMA({**READ, "start_address": "65411", "count": "125"})["count"] == 125
    assert (
        _WRITE_SCHEMA({**WRITE, "start_address": 65413, "values": ",".join(["-32768"] * 123)})["values"]
        == [-32768] * 123
    )
    assert _WRITE_SCHEMA({**WRITE, "start_address": 65535, "values": 0})["values"] == [0]


@pytest.mark.parametrize("read", [True, False])
async def test_register_permissions_and_live_targets(hass: HomeAssistant, read: bool) -> None:
    with patch("custom_components.foxess_modbus.websocket_api.register"):
        assert await async_setup(hass, {})
    controller = MagicMock(inverter_details={"friendly_name": "unit"})
    controller.read_registers = AsyncMock(return_value=[407])
    controller.write_registers = AsyncMock()
    entries = [MagicMock(state=ConfigEntryState.LOADED, runtime_data={"controllers": [controller], "ready": True})]
    action = "read_registers" if read else "write_registers"

    async def invoke(user_id: str | None) -> Any:
        return await hass.services.async_call(
            DOMAIN,
            action,
            dict(READ if read else WRITE),
            blocking=True,
            return_response=read,
            context=Context(user_id=user_id),
        )

    with (
        patch(
            "custom_components.foxess_modbus.services.utils.device_registry.async_get",
            return_value=MagicMock(async_get=MagicMock(return_value=None)),
        ),
        patch.object(hass.auth, "async_get_user", AsyncMock()) as user,
        patch.object(hass.config_entries, "async_entries", return_value=entries),
    ):
        user.return_value = MagicMock(is_admin=False)
        with pytest.raises(Unauthorized):
            await invoke("ordinary")
        controller.write_registers.assert_not_called()
        controller.read_registers.assert_not_called()
        user.return_value = MagicMock(is_admin=True)
        for actor in ("admin", None):
            result = await invoke(actor)
            if read:
                assert result == {"values": {0: 407}}
            else:
                controller.write_registers.assert_awaited_with(0, [-1, 0, 65535])
        entries[0].runtime_data["ready"] = False
        with pytest.raises(HomeAssistantError, match="No inverters"):
            await invoke("admin")
        entries.clear()
        with pytest.raises(HomeAssistantError, match="No inverters"):
            await invoke("admin")
        fresh = MagicMock(inverter_details={"friendly_name": "unit"})
        fresh.read_registers = AsyncMock(return_value=[408])
        fresh.write_registers = AsyncMock()
        entries.append(MagicMock(state=ConfigEntryState.LOADED, runtime_data={"controllers": [fresh], "ready": True}))
        await invoke("admin")
        assert getattr(controller, action).await_count == 2
        assert getattr(fresh, action).await_count == 1
        entries.clear()


@pytest.mark.parametrize("last", [11, 12, 13])
async def test_only_contiguous_charge_periods(last: int) -> None:
    controller = MagicMock()
    controller.write_registers = AsyncMock()
    addresses = MagicMock(period_start_address=10, period_end_address=11, enable_charge_from_grid_address=last)
    controller.charge_periods = [MagicMock(addresses=addresses)]
    periods = [ChargePeriod(False, False, time(), time())]
    if last == 12:
        await _set_charge_periods(controller, periods)
        controller.write_registers.assert_awaited_once_with(10, [0, 0, 0])
    else:
        with pytest.raises(HomeAssistantError, match="contiguous"):
            await _set_charge_periods(controller, periods)
        controller.write_registers.assert_not_called()


async def test_resolve_battery_counter_admin_and_target(hass: HomeAssistant) -> None:
    with patch("custom_components.foxess_modbus.websocket_api.register"):
        assert await async_setup(hass, {})
    entity_id = "sensor.test_battery_discharge_total"
    sensor = MagicMock(entity_id=entity_id, hass=hass, async_correct=AsyncMock())
    runtime = {"ready": True, "battery_counters": [sensor]}
    entry = MagicMock(state=ConfigEntryState.LOADED, runtime_data=runtime)

    async def invoke() -> None:
        await hass.services.async_call(
            DOMAIN,
            "resolve_battery_counter",
            {"entity_id": entity_id, "offset_kwh": 51.8},
            blocking=True,
            context=Context(user_id="reviewer"),
        )

    with (
        patch.object(hass.auth, "async_get_user", AsyncMock()) as user,
        patch.object(hass.config_entries, "async_entries", return_value=[entry]),
    ):
        user.return_value = MagicMock(is_admin=False)
        with pytest.raises(Unauthorized):
            await invoke()
        sensor.async_correct.assert_not_called()
        user.return_value = MagicMock(is_admin=True)
        await invoke()
        runtime["ready"] = False
        with pytest.raises(HomeAssistantError):
            await invoke()
        sensor.async_correct.assert_awaited_once_with(51.8)
