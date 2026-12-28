"""Timeout, disabled inverter and error reporting regressions."""

from unittest.mock import AsyncMock
from unittest.mock import MagicMock
from unittest.mock import call
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from custom_components.foxess_modbus.client import custom_modbus_tcp_client as tcp
from custom_components.foxess_modbus.common.types import RegisterType
from custom_components.foxess_modbus.inverter_profiles import inverter_connection_type_profile_from_config
from custom_components.foxess_modbus.modbus_controller import ModbusController
from custom_components.foxess_modbus.vendor.pymodbus import ConnectionException
from custom_components.foxess_modbus.vendor.pymodbus import FramerType


def _tcp() -> tcp.CustomModbusTcpClient:
    client = tcp.CustomModbusTcpClient(delay_on_connect=None, host="192.0.2.1", framer=FramerType.SOCKET, timeout=3)
    client.socket = MagicMock()
    return client


def test_fragmented_response_has_one_deadline() -> None:
    client = _tcp()
    client.socket.recv.side_effect = [b"ab", BlockingIOError(), b"cd"]
    with patch.object(tcp, "time") as clock, patch.object(tcp, "select") as selector:
        clock.monotonic.side_effect = [10, 10, 10.5, 12.875]
        poll = selector.poll.return_value.poll
        poll.return_value = [(1, 1)]
        assert client.recv(4) == b"abcd"
        assert poll.call_args_list == [call(3000), call(2500), call(125)]


def test_partial_and_empty_timeout() -> None:
    client = _tcp()
    client.socket.recv.return_value = b"a"
    with patch.object(tcp, "time") as clock, patch.object(tcp, "select") as selector:
        clock.monotonic.side_effect = [0, 0, 2.9995, 5, 5]
        poll = selector.poll.return_value.poll
        poll.side_effect = [[(1, 1)], [], [], []]
        assert client.recv(4) == b"a"
        assert client.recv(1) == b""
        assert client._check_read_buffer() is None  # noqa: SLF001
        assert poll.call_args_list == [call(3000), call(1), call(3000), call(3000)]


def _controller(hass: HomeAssistant, client: MagicMock, name: str) -> ModbusController:
    details = {
        "inverter_base": "H3",
        "inverter_conn": "AUX",
        "inverter_model": "H3-10.0-E",
        "friendly_name": name,
        "entity_id_prefix": name,
        "unique_id_prefix": name,
    }
    client.read_registers = AsyncMock(side_effect=lambda _start, count, *_args: [0] * count)
    client.write_registers = AsyncMock()
    return ModbusController(
        hass, client, inverter_connection_type_profile_from_config(details), details, 247, 10, 100, entry_id="entry"
    )


async def test_disabled_device_skips_only_its_own_io(hass: HomeAssistant) -> None:
    client, peer = MagicMock(), MagicMock()
    first, second = _controller(hass, client, "first"), _controller(hass, peer, "second")
    disabled = MagicMock(identifiers={("foxess_modbus", "H3-10.0-E", "AUX", "first")}, disabled_by="user")
    try:
        with patch(
            "custom_components.foxess_modbus.modbus_controller.dr.async_entries_for_config_entry",
            return_value=[disabled],
        ):
            await first._refresh(dt_util.utcnow())  # noqa: SLF001
            await second._refresh(dt_util.utcnow())  # noqa: SLF001
            assert not first.is_connected and second.is_connected
            with pytest.raises(HomeAssistantError):
                await first.read_registers(30018, 1, RegisterType.HOLDING)
            with pytest.raises(HomeAssistantError):
                await first.write_register(41009, 20)
            client.read_registers.assert_not_called()
            client.write_registers.assert_not_called()
            assert peer.read_registers.await_count > 0
            disabled.disabled_by = None
            await first._refresh(dt_util.utcnow())  # noqa: SLF001
            assert first.is_connected and client.read_registers.await_count > 0
            client.write_registers.assert_not_called()
            first.unload()
            client.read_registers.reset_mock()
            await first._refresh(dt_util.utcnow())  # noqa: SLF001
            client.read_registers.assert_not_called()
    finally:
        first.unload()
        second.unload()


async def test_public_errors_do_not_include_adapter(hass: HomeAssistant) -> None:
    client = MagicMock()
    controller = _controller(hass, client, "master")
    endpoint = "192.0.2.55:502"
    client.read_registers.side_effect = ConnectionException(endpoint)
    client.write_registers.side_effect = ConnectionException(endpoint)
    try:
        with (
            patch(
                "custom_components.foxess_modbus.modbus_controller.dr.async_entries_for_config_entry", return_value=[]
            ),
            patch("custom_components.foxess_modbus.modbus_controller.async_log_entry") as log,
            patch("custom_components.foxess_modbus.modbus_controller.issue_registry.async_create_issue") as issue,
        ):
            for _ in range(5):
                await controller._refresh(dt_util.utcnow())  # noqa: SLF001
            assert controller.current_connection_error and endpoint not in controller.current_connection_error
            assert log.called and endpoint not in log.call_args.kwargs["message"]
            assert issue.called and endpoint not in str(issue.call_args.kwargs["translation_placeholders"])
            with pytest.raises(HomeAssistantError) as error:
                await controller.write_register(41009, 20)
            assert endpoint not in str(error.value)
    finally:
        controller.unload()


@pytest.mark.parametrize(
    ("words", "observed"), [([41], [41]), ([0, 151], [0, 151]), ([0, 151], [0, 150]), ([41], [40])]
)
async def test_limit_readback(hass: HomeAssistant, words: list[int], observed: list[int]) -> None:
    client = MagicMock()
    controller = _controller(hass, client, "test")
    start = 46503 if len(words) == 1 else 46501
    listener = MagicMock(addresses=list(range(start, start + len(words))))
    controller.register_modbus_entity(listener)
    client.read_registers.side_effect = None
    client.read_registers.return_value = observed
    try:
        with patch("custom_components.foxess_modbus.modbus_controller.asyncio") as clock:
            clock.sleep = AsyncMock()
            action = controller.write_verified_limit(start, words, "Limit", "%" if start == 46503 else "W")
            if words == observed:
                await action
            else:
                with pytest.raises(HomeAssistantError, match=f"Requested {words[-1]} .*read {observed[-1]}"):
                    await action
            clock.sleep.assert_awaited_once_with(15)
        client.write_registers.assert_awaited_once_with(start, words, 247, single_attempt=True)
        client.read_registers.assert_awaited_once_with(
            start, len(words), RegisterType.HOLDING, 247, single_attempt=True
        )
        assert controller.read(start + len(words) - 1, signed=False) == observed[-1]
        assert controller.limit_verification_failures == int(words != observed)
        listener.update_callback.assert_called_once_with(set(listener.addresses))
    finally:
        controller.unload()


async def test_failed_limit_read_does_not_repeat_write(hass: HomeAssistant) -> None:
    client = MagicMock()
    controller = _controller(hass, client, "test")
    client.read_registers.side_effect = TimeoutError
    try:
        with patch("custom_components.foxess_modbus.modbus_controller.asyncio") as clock:
            clock.sleep = AsyncMock()
            with pytest.raises(HomeAssistantError, match="readback failed"):
                await controller.write_verified_limit(46501, [0, 151], "Limit", "W")
            assert controller.limit_verification_failures == 1
            client.write_registers.assert_awaited_once()
            client.read_registers.assert_awaited_once()
    finally:
        controller.unload()


async def test_limit_read_survives_overlapping_poll(hass: HomeAssistant) -> None:
    client = MagicMock()
    controller = _controller(hass, client, "test")
    listener = MagicMock(addresses=[46503])
    controller.register_modbus_entity(listener)
    client.read_registers.side_effect = None
    client.read_registers.return_value = [41]

    async def poll() -> list[tuple[int, list[int]]]:
        await controller.write_verified_limit(46503, [41], "SoC", "%")
        return [(46503, [40])]

    try:
        with (
            patch("custom_components.foxess_modbus.modbus_controller.asyncio") as clock,
            patch.object(controller, "_read_all_registers", side_effect=poll),
        ):
            clock.sleep = AsyncMock()
            await controller._refresh(dt_util.utcnow(), manual=True)  # noqa: SLF001
            assert controller.read(46503, signed=False) == 41
        with patch.object(controller, "_read_all_registers", return_value=[(46503, [42])]):
            await controller._refresh(dt_util.utcnow(), manual=True)  # noqa: SLF001
            assert controller.read(46503, signed=False) == 42
    finally:
        controller.unload()


async def test_zero_diagnostics_use_complete_polls_only(hass: HomeAssistant) -> None:
    client = MagicMock()
    controller = _controller(hass, client, "test")
    try:
        with patch.object(controller, "_create_read_ranges", return_value=[(31041, 2), (32000, 8)]):
            client.read_registers.side_effect = [[8, 0], ConnectionException("failed"), [2, 1], [0] * 8]
            await controller.async_request_refresh()
            assert controller.zero_diagnostics.report()["completed_polls"] == 0
            await controller.async_request_refresh()
            assert client.read_registers.await_count == 4
            client.write_registers.assert_not_called()
            report = controller.zero_diagnostics.report()
            assert report["completed_polls"] == 1
            event = report["zero_blocks"]["32000-32007"]["first"]
            assert event["before"] is None and event["after"] is None
            assert event["during"]["state"] == "On Grid"
    finally:
        controller.unload()


@pytest.mark.parametrize("method", ["snapshot", "observe"])
async def test_diagnostics_error_keeps_successful_poll(hass: HomeAssistant, method: str) -> None:
    client = MagicMock()
    controller = _controller(hass, client, "test")
    try:
        with (
            patch.object(controller.zero_diagnostics, method, side_effect=ValueError),
            patch.object(
                controller,
                "_notify_update",
                wraps=controller._notify_update,  # noqa: SLF001
            ) as notify,
        ):
            await controller.async_request_refresh()
            notify.assert_called_once()
            assert controller.is_connected
            client.write_registers.assert_not_called()
    finally:
        controller.unload()
