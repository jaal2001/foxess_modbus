"""Remote control must not survive a failed poll or connection loss (#1355)."""

import asyncio
from unittest.mock import AsyncMock
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from custom_components.foxess_modbus.common.entity_controller import RemoteControlMode
from custom_components.foxess_modbus.inverter_profiles import inverter_connection_type_profile_from_config
from custom_components.foxess_modbus.modbus_controller import ModbusController
from custom_components.foxess_modbus.remote_control_manager import RemoteControlManager
from custom_components.foxess_modbus.vendor.pymodbus import ConnectionException


def _manager() -> tuple[MagicMock, RemoteControlManager]:
    controller = MagicMock(is_connected=True, inverter_capacity=10000)
    controller.inverter_details = {"inverter_base": "H3", "inverter_conn": "AUX"}
    controller.read.side_effect = (
        lambda addr, **_kw: {31038: 50, 41010: 100}.get(addr, 0) if isinstance(addr, int) else 0
    )
    controller.write_register = AsyncMock()
    controller.write_registers = AsyncMock()
    config = inverter_connection_type_profile_from_config(controller.inverter_details).create_remote_control_config(
        controller
    )
    assert config is not None
    manager = RemoteControlManager(controller, config, 10)
    manager.charge_power = manager.discharge_power = 1000
    return controller, manager


@pytest.mark.parametrize("mode", [RemoteControlMode.FORCE_CHARGE, RemoteControlMode.FORCE_DISCHARGE])
async def test_reconnect_requires_fresh_request(mode: RemoteControlMode) -> None:
    controller, manager = _manager()
    await manager.poll_complete_callback()
    controller.write_register.assert_not_awaited()
    controller.write_registers.assert_not_awaited()
    await manager.set_mode(mode)
    controller.write_registers.assert_awaited_once()
    controller.write_register.reset_mock()
    controller.write_registers.reset_mock()
    controller.is_connected = False
    manager.is_connected_changed_callback()
    assert manager.mode == RemoteControlMode.DISABLE
    with pytest.raises(HomeAssistantError):
        await manager.set_mode(mode)
    await manager.poll_complete_callback()
    controller.is_connected = True
    await manager.became_connected_callback()
    for _ in range(4):
        await manager.poll_complete_callback()
    controller.write_register.assert_not_awaited()
    controller.write_registers.assert_not_awaited()
    await manager.set_mode(mode)
    controller.write_registers.assert_awaited_once()
    await manager.poll_complete_callback()
    assert controller.write_registers.await_count == 2
    await manager.set_mode(RemoteControlMode.DISABLE)
    controller.write_register.assert_awaited_with(44000, 0)


async def test_interrupted_setup_and_queued_request() -> None:
    controller, manager = _manager()
    started = asyncio.Event()
    release = asyncio.Event()

    async def delayed_write(_address: int, _value: int) -> None:
        started.set()
        await release.wait()

    controller.write_register.side_effect = delayed_write
    first = asyncio.create_task(manager.set_mode(RemoteControlMode.FORCE_CHARGE))
    await asyncio.wait_for(started.wait(), timeout=3)
    queued = asyncio.create_task(manager.set_mode(RemoteControlMode.FORCE_DISCHARGE))
    await asyncio.sleep(0)
    manager.connection_lost()
    release.set()
    for task in (first, queued):
        with pytest.raises(HomeAssistantError):
            await task
    await manager.became_connected_callback()
    await manager.poll_complete_callback()
    controller.write_register.assert_awaited_once()
    controller.write_registers.assert_not_awaited()


async def test_failed_write_does_not_retry_or_stop_peer() -> None:
    controller, manager = _manager()
    peer, other = _manager()
    await other.set_mode(RemoteControlMode.FORCE_DISCHARGE)
    controller.write_registers.side_effect = HomeAssistantError("Lost connection")
    with pytest.raises(HomeAssistantError):
        await manager.set_mode(RemoteControlMode.FORCE_CHARGE)
    assert manager.mode == RemoteControlMode.DISABLE
    await manager.poll_complete_callback()
    controller.write_registers.assert_awaited_once()
    await other.poll_complete_callback()
    assert peer.write_registers.await_count == 2


async def test_first_failed_poll_disarms_before_disconnect_threshold(hass: HomeAssistant) -> None:
    client = MagicMock()
    client.write_registers = AsyncMock()
    details = {
        "inverter_base": "H3",
        "inverter_conn": "AUX",
        "inverter_model": "H3-10.0-E",
        "friendly_name": "H10",
        "entity_id_prefix": "h10",
        "unique_id_prefix": "H10",
    }
    controller = ModbusController(
        hass, client, inverter_connection_type_profile_from_config(details), details, 247, 10, 100
    )
    manager = controller.remote_control_manager
    assert manager is not None
    sample = [(31038, [50]), (41010, [100]), (41000, [0])]
    try:
        with patch.object(
            controller, "_read_all_registers", side_effect=[sample, ConnectionException("offline"), sample, sample]
        ):
            refresh = controller._refresh  # noqa: SLF001
            await refresh(dt_util.utcnow())
            await manager.set_mode(RemoteControlMode.FORCE_CHARGE)
            assert client.write_registers.await_count > 0
            client.write_registers.reset_mock()
            await refresh(dt_util.utcnow())
            assert controller.is_connected and manager.mode == RemoteControlMode.DISABLE
            with pytest.raises(HomeAssistantError):
                await manager.set_mode(RemoteControlMode.FORCE_CHARGE)
            await refresh(dt_util.utcnow())
            await refresh(dt_util.utcnow())
            client.write_registers.assert_not_awaited()
    finally:
        controller.unload()
