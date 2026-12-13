"""Offline acceptance checks for upstream frame matching. No socket access."""

import pytest

from custom_components.foxess_modbus.client.frame_repair import MissingUnitIdRepairer


@pytest.mark.parametrize(
    ("request_hex", "response_hex"),
    [
        ("0064 0000 0006 f7 03 7540 0003", "0064 0000 0003 83 02 00"),
        ("0011 0000 0006 f7 06 a033 000a", "0011 0000 0005 06 a034 000b"),
        ("0011 0000 0006 f7 06 a033 000a", "0011 0000 0003 06 a033"),
    ],
    ids=["invalid-exception-length", "wrong-echo-address-and-value", "invalid-echo-length"],
)
def test_unconfirmed_replies_are_not_rewritten(request_hex: str, response_hex: str) -> None:
    repairer = MissingUnitIdRepairer()
    repairer.expect_packet(bytes.fromhex(request_hex))
    response = bytes.fromhex(response_hex)
    assert repairer.repair(response) == response


def test_no_echo_without_request_or_after_invalid_packet() -> None:
    repairer = MissingUnitIdRepairer()
    short = bytes.fromhex("0011 0000 0005 06 a033 000a")
    repairer.expect(247, 6)
    assert repairer.repair(short) == short
    repairer.expect_packet(bytes.fromhex("0011 0000 0006 f7 06 a033 000a"))
    assert repairer.repair(short[:8]) == short[:8]
    repairer.expect_packet(b"")
    assert repairer.repair(short) == short


def test_wrong_multiple_write_count_is_untouched() -> None:
    repairer = MissingUnitIdRepairer()
    repairer.expect_packet(bytes.fromhex("0011 0000 000b f7 10 a033 0002 04 000a 000b"))
    short = bytes.fromhex("0011 0000 0005 10 a033 0001")
    assert repairer.repair(short) == short
