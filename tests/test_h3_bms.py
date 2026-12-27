"""Replay H3 Classic readings from a parallel pair with one ECS battery."""

from functools import partial
from unittest.mock import MagicMock

import pytest

from custom_components.foxess_modbus.entities.h3_bms import BatteryProbe


def setup_probe() -> tuple[BatteryProbe, dict[int, int], MagicMock, MagicMock]:
    controller = MagicMock(
        is_connected=True, inverter_details={"entity_id_prefix": "inverter", "unique_id_prefix": "Inverter"}
    )
    words = {
        30018: 407,
        31042: 1,
        31038: 6,
        37002: 1,
        37003: 534,
        37004: 85,
        37632: 835,
        37633: 462,
        37635: 864,
        37636: 0,
    }
    controller.read.side_effect = lambda address, **_kwargs: words.get(address)
    probe = BatteryProbe(controller)
    sensors, binary = MagicMock(), MagicMock()
    probe.when_ready(partial(probe.add_sensors, sensors))
    probe.when_ready(partial(probe.add_binary_sensor, binary))
    return probe, words, sensors, binary


def test_discovery_and_recovery() -> None:
    probe, words, sensors, binary = setup_probe()
    probe.update_callback({30018, 31042})
    sensors.assert_not_called()
    probe.update_callback(set(probe.addresses))
    assert {s.entity_description.key: s.native_value for s in sensors.call_args.args[0]} == {
        "bms_firmware": "2.022",
        "bms_type": 85,
        "bms_design_energy": 8.64,
        "bms_full_charge_capacity": 46.2,
        "battery_stored_energy": 0.501,
    }
    flag = binary.call_args.args[0][0]
    assert flag.is_on is False
    words[31042] = 0
    probe.update_callback({31042})
    assert not flag.available and probe.stored_kwh is None and probe.design_kwh == 8.64
    words.update({31042: 1, 31038: 8, 37636: 1})
    probe.update_callback(set(probe.addresses))
    assert flag.is_on and probe.stored_kwh == 0.668
    sensors.assert_called_once()
    binary.assert_called_once()
    words[37636] = 65535
    assert flag.is_on is None


@pytest.mark.parametrize(("address", "value"), [(31042, 0), (30018, 406), (37002, 0), (37635, 65535), (37003, 0)])
def test_no_battery_or_invalid_data(address: int, value: int) -> None:
    probe, words, sensors, binary = setup_probe()
    words[address] = value
    for _ in range(3):
        probe.update_callback(set(probe.addresses))
    if address in (31042, 30018):
        assert probe.addresses == [31042]
    sensors.assert_not_called()
    binary.assert_not_called()
    assert probe.design_kwh is None


@pytest.mark.parametrize(
    ("address", "value"), [(37003, 535), (37004, 86), (37635, 865), (37632, 0), (37632, 865), (31038, 101)]
)
def test_unknown_format_or_invalid_energy(address: int, value: int) -> None:
    probe, words, sensors, _ = setup_probe()
    words[address] = value
    for _ in range(2):
        probe.update_callback(set(probe.addresses))
    assert probe.stored_kwh is None
    if address in (37003, 37004, 37635):
        assert len(sensors.call_args.args[0]) == 4
