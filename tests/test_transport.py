"""Exercise the actual sync clients against local peers with no inverter access."""

import os
import select
import socket
import time
from contextlib import ExitStack
from typing import Any
from unittest.mock import MagicMock

import pytest
from homeassistant.core import HomeAssistant

from custom_components.foxess_modbus.client.modbus_client import ModbusClient
from custom_components.foxess_modbus.client.modbus_client import ModbusClientFailedError
from custom_components.foxess_modbus.common.types import ConnectionType
from custom_components.foxess_modbus.common.types import RegisterType
from custom_components.foxess_modbus.const import RTU_OVER_TCP
from custom_components.foxess_modbus.const import SERIAL
from custom_components.foxess_modbus.const import TCP
from custom_components.foxess_modbus.const import UDP
from custom_components.foxess_modbus.vendor.pymodbus import ExceptionResponse


def _rtu(payload: bytes) -> bytes:
    crc = 65535
    for byte in payload:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0xA001 if crc & 1 else 0)
    return payload + crc.to_bytes(2, "little")


@pytest.mark.parametrize(
    ("protocol", "short"), [(TCP, False), (TCP, True), (UDP, False), (RTU_OVER_TCP, False), (SERIAL, False)]
)
@pytest.mark.usefixtures("socket_enabled")
async def test_local_transport(hass: HomeAssistant, protocol: str, short: bool) -> None:
    with ExitStack() as stack:
        config: dict[str, Any] = {"timeout": 1}
        if protocol == SERIAL:
            master, slave = os.openpty()
            stack.callback(os.close, master)
            stack.callback(os.close, slave)
            config.update(port=os.ttyname(slave), baudrate=9600)
        else:
            kind = socket.SOCK_DGRAM if protocol == UDP else socket.SOCK_STREAM
            server = stack.enter_context(socket.socket(socket.AF_INET, kind))
            server.bind(("127.0.0.1", 0))
            server.settimeout(3)
            if protocol != UDP:
                server.listen()
            config.update(host="127.0.0.1", port=server.getsockname()[1])

        def peer() -> None:
            if protocol in (TCP, RTU_OVER_TCP):
                conn = stack.enter_context(server.accept()[0])
                conn.settimeout(3)
            for request, reply in [
                ("0375400002", "030400df0067"),
                ("0475400001", "0402ffff"),
                ("06b5a70029", "06b5a70029"),
                ("10b5a500020400000097", "10b5a50002"),
                ("03eeee0001", "8302"),
                ("0375400002", "030200df"),
                ("06b5a70029", "06b5a70028"),
                ("10b5a500020400000097", "10b5a50001"),
            ]:
                payload = b"\xf7" + bytes.fromhex(request)
                response = bytes.fromhex(reply)
                # Malformed confirmations use standard framing to test the client independently of repair.
                if not short or reply in ("030200df", "06b5a70028", "10b5a50001"):
                    response = b"\xf7" + response
                if protocol in (SERIAL, RTU_OVER_TCP):
                    expected = _rtu(payload)
                    answer = _rtu(response)
                else:
                    expected = b"\0\0\0\0" + len(payload).to_bytes(2, "big") + payload
                if protocol == UDP:
                    packet, addr = server.recvfrom(256)
                else:
                    packet = b""
                    while len(packet) < len(expected):
                        if protocol == SERIAL:
                            assert select.select([master], [], [], 3)[0]
                            chunk = os.read(master, 256)
                        else:
                            chunk = conn.recv(256)
                        assert chunk
                        packet += chunk
                if protocol in (TCP, UDP):
                    expected = packet[:2] + expected[2:]
                    answer = packet[:4] + len(response).to_bytes(2, "big") + response
                assert packet == expected
                if protocol == SERIAL:
                    os.write(master, answer)
                elif protocol == UDP:
                    server.sendto(answer, addr)
                else:
                    for part in (answer[:3], answer[3:8], answer[8:]):
                        if part:
                            conn.sendall(part)
                            time.sleep(0.005)

        client = ModbusClient(hass, protocol, MagicMock(connection_type=ConnectionType.AUX), config)
        task = hass.async_add_executor_job(peer)
        try:
            assert await client.read_registers(30016, 2, RegisterType.HOLDING, 247) == [223, 103]
            assert await client.read_registers(30016, 1, RegisterType.INPUT, 247) == [65535]
            await client.write_registers(46503, [41], 247)
            await client.write_registers(46501, [0, 151], 247)
            with pytest.raises(ModbusClientFailedError) as caught:
                await client.read_registers(0xEEEE, 1, RegisterType.HOLDING, 247)
            assert isinstance(caught.value.response, ExceptionResponse)
            assert caught.value.response.exception_code == 2
            with pytest.raises(ModbusClientFailedError, match="Unexpected register count"):
                await client.read_registers(30016, 2, RegisterType.HOLDING, 247)
            with pytest.raises(ModbusClientFailedError, match="Unexpected write confirmation"):
                await client.write_registers(46503, [41], 247)
            with pytest.raises(ModbusClientFailedError, match="Unexpected write confirmation"):
                await client.write_registers(46501, [0, 151], 247)
        finally:
            await client.close()
            await task


async def test_limit_timeout_sends_one_frame_and_restores_retries(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    client = ModbusClient(hass, TCP, MagicMock(connection_type=ConnectionType.AUX), {"host": "127.0.0.1", "port": 502})
    sync = client._client  # noqa: SLF001
    sync.socket = MagicMock()
    transaction = sync.transaction
    saved = transaction.retries, transaction.trace_packet
    sync.recv = MagicMock(return_value=b"")
    try:
        with caplog.at_level("DEBUG", logger="custom_components.foxess_modbus.client.modbus_client"):
            with pytest.raises(ModbusClientFailedError):
                await client.write_registers(46501, [0, 151], 247, single_attempt=True)
            sync.socket.send.assert_called_once()
            assert "f7 10 b5 a5 00 02 04 00 00 00 97" in caplog.text
            assert (transaction.retries, transaction.trace_packet) == saved
            sync.socket.send.reset_mock()
            with pytest.raises(ModbusClientFailedError):
                await client.read_registers(46501, 2, RegisterType.HOLDING, 247, single_attempt=True)
            sync.socket.send.assert_called_once()
            assert (transaction.retries, transaction.trace_packet) == saved
    finally:
        await client.close()
