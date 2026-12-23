import logging
import select
import socket
import time
from math import ceil
from typing import Any
from typing import cast

from ..vendor.pymodbus import ConnectionException
from ..vendor.pymodbus import FramerSocket
from ..vendor.pymodbus import ModbusTcpClient
from .frame_repair import MissingUnitIdRepairer

_LOGGER = logging.getLogger(__name__)


class CustomModbusTcpClient(ModbusTcpClient):
    """Custom ModbusTcpClient subclass with some hacks"""

    def __init__(self, delay_on_connect: int | None, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._delay_on_connect = delay_on_connect
        # FoxESS H3 Manager >= 1.93 (Master 2.23) drops the unit-id byte of most responses, see
        # frame_repair.py. The repair only applies to MBAP frames: this class also serves
        # RTU-over-TCP (RTU framer), where byte 6 is payload and must never be touched.
        self._repairer = MissingUnitIdRepairer() if isinstance(self.framer, FramerSocket) else None
        # Keep surplus bytes for callers requesting a fixed size.
        self._rx_buffer = b""

    @property
    def repair_enabled(self) -> bool:
        """True when responses go through the missing-unit-id repair (Modbus TCP only)."""
        return self._repairer is not None

    def send(self, request: Any, addr: tuple[Any, ...] | None = None) -> Any:
        # Called with the framed packet for every (re)transmission: whatever was left unread
        # belongs to an older frame, and the answer to this packet must be inspected again.
        if self._repairer is not None:
            self._rx_buffer = b""
            if isinstance(request, (bytes, bytearray)):
                self._repairer.expect_packet(bytes(request))
            else:
                self._repairer.expect_packet(b"")
        return super().send(request, addr=addr)

    def recv(self, size: int | None) -> Any:
        """Read `size` bytes, transparently re-inserting a missing unit id (Modbus TCP only)."""
        if self._repairer is None:
            return self._recv_raw(size)
        need = None if size is None else size - len(self._rx_buffer)
        if need is None or need > 0:
            self._rx_buffer += self._recv_raw(need)
            # pymodbus needs a validated header before it decides how many bytes remain.
            extra = self._repairer.echo_bytes_needed(self._rx_buffer)
            if size is not None and extra:
                self._rx_buffer += self._recv_raw(extra)
            self._rx_buffer = self._repairer.repair(self._rx_buffer)
        if size is None:
            data, self._rx_buffer = self._rx_buffer, b""
        else:
            data, self._rx_buffer = self._rx_buffer[:size], self._rx_buffer[size:]
        return data

    def connect(self) -> bool:
        was_connected = self.socket is not None
        if not was_connected:
            _LOGGER.debug("Connecting to %s", self.comm_params)
        is_connected = cast(bool, super().connect())
        # pymodbus doesn't disable Nagle's algorithm. This slows down reads quite substantially as the
        # TCP stack waits to see if we're going to send anything else. Disable it ourselves.
        if not was_connected and is_connected:
            assert self.socket is not None
            self.socket.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, True)
            if self._delay_on_connect is not None:
                time.sleep(self._delay_on_connect)
        return is_connected

    # Replacement of ModbusTcpClient to use poll rather than select, see
    # https://github.com/nathanmarlor/foxess_modbus/issues/275
    def _recv_raw(self, size: int | None) -> Any:
        """Read data from the underlying descriptor."""
        if not self.socket:
            raise ConnectionException(str(self))

        # socket.recv(size) waits until it gets some data from the host but
        # not necessarily the entire response that can be fragmented in
        # many packets.
        # To avoid split responses to be recognized as invalid
        # messages and to be discarded, loops socket.recv until full data
        # is received or timeout is expired.
        # If timeout expires returns the read data, also if its length is
        # less than the expected size.
        self.socket.setblocking(0)

        timeout = self.comm_params.timeout_connect

        # If size isn't specified read up to 4096 bytes at a time.
        if size is None:
            recv_size = 4096
        else:
            recv_size = size

        data: list[bytes] = []
        data_length = 0
        started = time.monotonic()
        deadline = started + timeout
        poll = select.poll()
        poll.register(self.socket, select.POLLIN)
        while recv_size > 0:
            # poll takes milliseconds. Use one deadline for all fragments.
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not poll.poll(ceil(remaining * 1000)):
                break
            try:
                recv_data = self.socket.recv(recv_size)
            except BlockingIOError:
                continue
            if not recv_data:
                return self._handle_abrupt_socket_close(size, data, time.monotonic() - started)
            data.append(recv_data)
            data_length += len(recv_data)
            if size is None:
                # RTU framing belongs to pymodbus. For TCP, collect the declared
                # frame before repair, even if the header or echo was split.
                if self._repairer is None:
                    break
                if data_length >= 6:
                    length = int.from_bytes(b"".join(data)[4:6], "big")
                    if not 2 <= length <= 254 or data_length >= 6 + length:
                        break
                    recv_size = 6 + length - data_length
            else:
                recv_size = size - data_length

        return b"".join(data)

    def _check_read_buffer(self) -> bytes | None:
        """Check the socket using the configured timeout in seconds."""
        if self.socket is None:
            return None
        poll = select.poll()
        poll.register(self.socket, select.POLLIN)
        if poll.poll(ceil(max(0, self.comm_params.timeout_connect) * 1000)):
            return cast(bytes, self.socket.recv(1024))
        return None
