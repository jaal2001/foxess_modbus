"""Repair Modbus-TCP frames whose RTU unit-id byte is missing.

FoxESS H3 firmware Master 2.23 / Manager 1.93+ (2026-09) drops the first byte (slave
address) of most RTU responses. A Modbus-TCP<->RTU gateway forwards what it got, so
the MBAP frame reaching us is one byte short:

    good:  tid pid 0009 f7 03 06 <6 data bytes>
    short: tid pid 0008    03 06 <6 data bytes>

pymodbus reads byte 6 as the unit id and byte 7 as the function code, so the short
frame decodes as unit 3 / function 6 and is rejected. This module re-inserts the
unit id when the frame is provably the answer to the request we just sent.

Only MBAP (Modbus TCP, socket framer) frames are handled. RTU-over-TCP frames have no
MBAP header and must never be passed here.

Stdlib only, no Home Assistant imports, so it is unit-testable on its own.
"""

import logging

_LOGGER = logging.getLogger(__name__)

_MBAP_LEN = 6  # tid(2) pid(2) length(2); byte 6 is the unit id
_READ_FUNCTION_CODES = (0x03, 0x04)
_WRITE_FUNCTION_CODES = (0x06, 0x10)


class MissingUnitIdRepairer:
    """Stateful repairer: knows which (unit, function code) answer is pending."""

    def __init__(self) -> None:
        self._unit: int | None = None
        self._function_code: int | None = None
        self._transaction_id: int | None = None
        self._register_count: int | None = None
        self._echo: bytes | None = None
        self._done = False
        self.repaired = 0
        self.passed = 0

    def expect(
        self,
        unit: int,
        function_code: int,
        transaction_id: int | None = None,
        register_count: int | None = None,
    ) -> None:
        """Called when a request is sent: the next frame should answer it."""
        self._unit = unit
        self._function_code = function_code & 0x7F
        self._transaction_id = transaction_id
        self._register_count = register_count
        self._echo = None
        self._done = False

    def expect_packet(self, packet: bytes) -> None:
        """Set the expectation from an outgoing MBAP request packet."""
        # Never reuse the previous request when the new packet is incomplete or unsupported.
        self._unit = None
        self._function_code = None
        self._echo = None
        if len(packet) < 12 or packet[2:4] != b"\x00\x00" or int.from_bytes(packet[4:6], "big") != len(packet) - 6:
            return
        function_code = packet[7]
        count = int.from_bytes(packet[10:12], "big")
        if function_code in _READ_FUNCTION_CODES:
            if len(packet) != 12 or not 1 <= count <= 125:
                return
        elif function_code == 0x06:
            if len(packet) != 12:
                return
        elif function_code == 0x10:
            if not 1 <= count <= 123 or len(packet) != 13 + 2 * count or packet[12] != 2 * count:
                return
        else:
            return
        self.expect(
            unit=packet[6],
            function_code=function_code,
            transaction_id=int.from_bytes(packet[:2], "big"),
            register_count=count if function_code in _READ_FUNCTION_CODES else None,
        )
        if function_code in _WRITE_FUNCTION_CODES:
            # FC06 echoes address and value. FC16 echoes start address and register count.
            self._echo = packet[8:12]

    def echo_bytes_needed(self, buffer: bytes) -> int:
        """Only prefetch bytes belonging to a plausible short write confirmation."""
        if self._done or self._echo is None or not 8 <= len(buffer) < 11:
            return 0
        if buffer[6] == self._unit or buffer[6] != self._function_code:
            return 0
        if int.from_bytes(buffer[:2], "big") != self._transaction_id or buffer[2:6] != b"\x00\x00\x00\x05":
            return 0
        return 11 - len(buffer)

    def rearm(self) -> None:
        """Called when the pending request is (re)sent: inspect the next frame again."""
        self._done = False

    def repair(self, buffer: bytes) -> bytes:
        """Inspect a buffer that starts at an MBAP frame boundary and fix it if needed.

        Idempotent per request: once a frame was inspected (repaired or accepted) the
        buffer is returned unchanged until :meth:`expect` or :meth:`rearm` is called again.
        """
        if self._done or self._unit is None or self._function_code is None:
            return buffer
        if len(buffer) < _MBAP_LEN + 2 or self.echo_bytes_needed(buffer):
            return buffer  # nothing to decide yet
        byte6 = buffer[_MBAP_LEN]
        if byte6 == self._unit:
            self._done = True
            self.passed += 1
            return buffer
        if not self._is_short_answer(buffer):
            # Neither ours nor a recognisable short frame (e.g. another client's answer):
            # leave it to pymodbus, which will reject it as before.
            self._done = True
            return buffer
        length = int.from_bytes(buffer[4:6], "big") + 1
        repaired = buffer[:4] + length.to_bytes(2, "big") + bytes([self._unit]) + buffer[_MBAP_LEN:]
        self._done = True
        self.repaired += 1
        _LOGGER.debug(
            "Re-inserted missing unit id %d (fc 0x%02x); repaired=%d passed=%d",
            self._unit,
            self._function_code,
            self.repaired,
            self.passed,
        )
        return repaired

    def _is_short_answer(self, buffer: bytes) -> bool:
        """True only if the buffer is our answer with the unit-id byte missing."""
        assert self._function_code is not None
        byte6 = buffer[_MBAP_LEN]
        if byte6 not in (self._function_code, self._function_code | 0x80):
            return False
        if self._transaction_id is not None and int.from_bytes(buffer[0:2], "big") != self._transaction_id:
            return False
        if buffer[2:4] != b"\x00\x00":  # protocol id
            return False
        length = int.from_bytes(buffer[4:6], "big")
        if self._function_code not in (*_READ_FUNCTION_CODES, *_WRITE_FUNCTION_CODES):
            return False
        if byte6 == self._function_code | 0x80:
            # Without the unit ID an exception contains only the function and exception code.
            return length == 2 and buffer[7] in {1, 2, 3, 4, 5, 6, 8, 10, 11}
        if self._function_code in _WRITE_FUNCTION_CODES:
            return length == 5 and self._echo is not None and buffer[7:11] == self._echo
        byte_count = buffer[7]
        if length != byte_count + 2 or byte_count % 2 or not 2 <= byte_count <= 250:
            return False
        return self._register_count is None or byte_count == 2 * self._register_count
