"""Cross-check read-only battery telemetry without changing any subscriptions."""

from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from custom_components.foxess_modbus.common.types import Inv
from custom_components.foxess_modbus.common.types import RegisterType
from custom_components.foxess_modbus.entities.entity_descriptions import ENTITIES
from custom_components.foxess_modbus.entities.modbus_number import ModbusNumber
from custom_components.foxess_modbus.entities.modbus_number import ModbusNumberDescription
from custom_components.foxess_modbus.entities.modbus_sensor import ModbusSensor
from custom_components.foxess_modbus.entities.modbus_sensor import ModbusSensorDescription
from tests.test_h3_bms import setup_probe


def make(
    key: str, model: Inv, family: str, words: dict[int, int], *, number: bool = False
) -> ModbusSensor | ModbusNumber:
    controller = MagicMock(inverter_details={"inverter_base": family, "entity_id_prefix": "test"})
    controller.read.side_effect = lambda a, **_kw: words.get(a[0] if isinstance(a, list) else a)
    for desc in ENTITIES:
        if not isinstance(desc, (ModbusNumberDescription, ModbusSensorDescription)):
            continue
        if isinstance(desc, ModbusNumberDescription) == number and desc.key == key:
            entity = desc.create_entity_if_supported(controller, model, RegisterType.HOLDING)
            if isinstance(entity, (ModbusSensor, ModbusNumber)):
                return entity
    raise AssertionError(key)


def read(sensor: ModbusSensor | ModbusNumber) -> float | None:
    with patch.object(sensor, "schedule_update_ha_state"):
        sensor.update_callback(set(sensor.addresses))
        value = sensor.native_value
        assert value is None or isinstance(value, (int, float))
        return value


@pytest.mark.parametrize(("key", "register"), [("min_soc", 41009), ("max_soc", 41010), ("min_soc_on_grid", 41011)])
@pytest.mark.parametrize("number", [False, True])
@pytest.mark.parametrize(
    ("model", "family"), [(Inv.H3_180, "H3"), (Inv.H3_SMART, "H3_SMART"), (Inv.H3_PRO_122, "H3_PRO")]
)
def test_limits(key: str, register: int, number: bool, model: Inv, family: str) -> None:
    words = {30018: 407}
    address = register if family == "H3" else register + 5600
    entity = make(key, model, family, words, number=number)
    assert entity.addresses == [address]
    for value in (0, 9, 10, 100, 101, 11):
        words[address] = value
        assert read(entity) == (value if 10 <= value <= 100 else None)


@pytest.mark.parametrize("number", [True, False])
def test_legacy_limits(number: bool) -> None:
    words = {41009: 0, 41010: 100, 41011: 5}
    entity = make("min_soc", Inv.H1_G1, "H1", words, number=number)
    assert read(entity) == 0
    words.update({41010: 0, 41011: 0})
    assert read(entity) is None
    words[41009] = 5
    assert read(entity) == 5


@pytest.mark.parametrize(
    ("key", "addr"),
    [("batvolt", 31034), ("battery_soh", 31090), ("bms_cell_mv_high", 31134), ("bms_cell_mv_low", 31135)],
)
def test_bad_battery_words(key: str, addr: int) -> None:
    words = {31042: 1, addr: 0}
    entity = make(key, Inv.H3_180, "H3", words)
    assert read(entity) is None
    words[addr] = 96
    assert read(entity) is not None


def test_true_zero_soc_and_unknown_stored_energy() -> None:
    probe, words, _, _ = setup_probe()
    for _ in range(2):
        probe.update_callback(set(probe.addresses))
    soc = make("battery_soc", Inv.H3_180, "H3", words)
    assert read(soc) == 6
    words.update({31038: 0, 31034: 0, 31037: 0, 31035: 0})
    assert read(soc) is None and probe.stored_kwh is None
    for key in ("battery_temp", "bat_current"):
        assert read(make(key, Inv.H3_180, "H3", words)) == 0
    words[31034] = 1700
    assert read(soc) == 0 and probe.stored_kwh == 0
    del words[31034]
    words.update({31134: 0, 31135: 0})
    assert read(soc) is None and probe.stored_kwh is None
    words[31038] = 7
    assert read(soc) == 7 and probe.stored_kwh == pytest.approx(0.5845)


def test_dual_pack_isolation() -> None:
    words = {37002: 1, 37700: 1, 37612: 0, 38310: 0, 37609: 0, 38307: 1700}
    assert read(make("battery_soc_1", Inv.H3_SMART, "H3_SMART", words)) is None
    assert read(make("battery_soc_2", Inv.H3_SMART, "H3_SMART", words)) == 0
