"""Use only the bundled client without replacing Home Assistant's pymodbus modules."""

from .pymodbus import FramerType
from .pymodbus.client import ModbusSerialClient, ModbusTcpClient, ModbusUdpClient
from .pymodbus.constants import ExcCodes
from .pymodbus.exceptions import ConnectionException, ModbusIOException
from .pymodbus.framer.socket import FramerSocket
from .pymodbus.pdu import ExceptionResponse, ModbusPDU
from .pymodbus.pdu.register_message import (
    ReadHoldingRegistersResponse,
    ReadInputRegistersResponse,
    WriteMultipleRegistersResponse,
    WriteSingleRegisterResponse,
)

__all__ = [
    "ConnectionException", "ExcCodes", "ExceptionResponse", "FramerSocket", "FramerType",
    "ModbusIOException", "ModbusPDU", "ModbusSerialClient", "ModbusTcpClient", "ModbusUdpClient",
    "ReadHoldingRegistersResponse", "ReadInputRegistersResponse", "WriteMultipleRegistersResponse",
    "WriteSingleRegisterResponse",
]
