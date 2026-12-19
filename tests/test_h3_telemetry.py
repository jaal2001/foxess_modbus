"""H3 Classic telemetry on both sides of the manager 1.93 boundary."""

from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from custom_components.foxess_modbus.common.types import Inv
from custom_components.foxess_modbus.common.types import RegisterType
from custom_components.foxess_modbus.entities.entity_descriptions import ENTITIES
from custom_components.foxess_modbus.entities.h3_limits import h3_limits
from custom_components.foxess_modbus.entities.h3_load_sensor import H3Manager197Sensor
from custom_components.foxess_modbus.entities.h3_pv_sensor import H3PVSensor
from custom_components.foxess_modbus.entities.h3_pv_sensor import PVDescription
from custom_components.foxess_modbus.entities.h3_pv_sensor import pv_diagnostics
from custom_components.foxess_modbus.entities.h3_pv_sensor import uses_new_pv_map
from custom_components.foxess_modbus.entities.modbus_sensor import ModbusSensor


def controller_for(registers: dict[int, int], model: str = "H3") -> MagicMock:
    controller = MagicMock()
    controller.inverter_details = {"inverter_base": model, "entity_id_prefix": "unit", "unique_id_prefix": "Unit"}

    def read(address: int | list[int], *, signed: bool) -> int | None:
        if isinstance(address, int):
            return registers.get(address)
        if not address or any(a not in registers for a in address):
            return None
        raw = sum(registers[a] << (16 * i) for i, a in enumerate(address))
        bits = len(address) * 16
        return raw - (1 << bits) if signed and raw >= (1 << (bits - 1)) else raw

    controller.read.side_effect = read
    return controller


def sensors(controller: MagicMock, model: Inv = Inv.H3_180) -> dict[str, ModbusSensor]:
    result = {}
    for factory in ENTITIES:
        if isinstance(factory, PVDescription):
            sensor = factory.create_entity_if_supported(controller, model, RegisterType.HOLDING)
            if isinstance(sensor, ModbusSensor):
                result[factory.key] = sensor
    return result


@pytest.mark.parametrize("version", [None, 0, 197, 0x0192, 0x019A, 0xFFFF])
def test_legacy_or_invalid(version: int | None) -> None:
    assert not uses_new_pv_map(version)


@pytest.mark.parametrize("version", [0x193, 0x195, 0x197, 0x200])
def test_pv_map(version: int) -> None:
    registers = {30018: version, 39070: 5179, 39071: 20, 39072: 3562, 39073: 30, 39281: 0, 39282: 108}
    controller = controller_for(registers)
    items = sensors(controller)
    with patch.object(H3PVSensor, "schedule_update_ha_state"):
        for item in items.values():
            item.update_callback(set(item.addresses))
    assert items["pv1_voltage"].native_value == pytest.approx(517.9)
    assert items["pv1_current"].native_value == pytest.approx(0.2)
    assert items["pv2_voltage"].native_value == pytest.approx(356.2)
    assert items["pv2_current"].native_value == pytest.approx(0.3)
    assert items["pv2_power"].native_value == pytest.approx(0.108)
    assert items["pv1_power"].native_value is None
    assert [s.addresses for s in pv_diagnostics(controller)] == [[39330, 39329], [39334, 39333], [39119, 39118]]
    assert all(not s.entity_description.entity_registry_enabled_default for s in pv_diagnostics(controller))


@pytest.mark.parametrize(
    ("h10", "h8", "legacy", "total"), [(151, 108, 69, 259), (141, 107, 51, 248), (145, 111, 62, 256)]
)
def test_parallel_samples(h10: int, h8: int, legacy: int, total: int) -> None:
    watts = 0.0
    for actual, old in ((h10, legacy), (h8, 0)):
        controller = controller_for({30018: 407, 31002: old, 39119: old, 39279: 0, 39280: actual})
        sensor = sensors(controller)["pv1_power"]
        assert sensor.addresses == [39280, 39279]
        with patch.object(H3PVSensor, "schedule_update_ha_state"):
            sensor.update_callback(set(sensor.addresses))
        value = sensor.native_value
        assert isinstance(value, int | float)
        watts += value * 1000
    assert watts == pytest.approx(total)


def test_switch_subscriptions() -> None:
    registers = {31001: 3, 39071: 20}
    controller = controller_for(registers)
    sensor = sensors(controller)["pv1_current"]
    identity = sensor.entity_id, sensor.unique_id
    with patch.object(H3PVSensor, "schedule_update_ha_state"):
        for version, address, value in [(0x192, 31001, 0.3), (0x197, 39071, 0.2), (0x192, 31001, 0.3)]:
            registers[30018] = version
            sensor.update_callback({30018})
            assert sensor.native_value is None
            assert sensor.addresses == [address]
            sensor.update_callback({address})
            assert sensor.native_value == pytest.approx(value)
            assert identity == (sensor.entity_id, sensor.unique_id)
    controller.write_register.assert_not_called()
    controller.write_registers.assert_not_called()


def test_excluded_profiles() -> None:
    assert sensors(controller_for({30018: 407}, "AC3"))["pv1_power"].addresses == [31002]
    assert sensors(controller_for({30018: 407}), Inv.H3_PRE180)["pv1_power"].addresses == [31002]


@pytest.mark.parametrize("watts", [0, 150, 100000])
def test_limit_readings(watts: int) -> None:
    high, low = divmod(watts, 65536)
    registers = {
        30018: 407,
        46616: 0,
        46617: 60000,
        46501: high,
        46502: low,
        46503: 40,
        46504: 0,
        46505: 0,
        46506: 0,
        48000: 0,
    }
    registers.update(dict.fromkeys(range(46507, 46515), 0))
    for start in [48010, 48020]:
        registers.update(dict(enumerate([0, 0, 0, 0, 25610, 10, 0], start)))
    controller = controller_for(registers)
    items = h3_limits(controller)
    with patch.object(H3Manager197Sensor, "schedule_update_ha_state"):
        for sensor in items:
            assert not sensor.entity_description.entity_registry_enabled_default
            sensor.update_callback(set(registers))
        assert {s.entity_description.key: s.native_value for s in items} == {
            "export_power_limit": 60000,
            "import_power_limit": watts,
            "peak_shaving_threshold_soc": 40,
            "export_peak_limit": 0,
            "charge_in_low_import": "No Mode",
            "time_mode": "Disabled",
            "time_group_1": "Disabled",
            "time_group_2": "Disabled",
            "low_import_window_1": "00:00-00:00",
            "low_import_window_2": "00:00-00:00",
        }
        registers[30018] = 0x195
        for sensor in items:
            sensor.update_callback({30018})
            assert not sensor.available and not sensor.addresses and sensor.native_value is None
    controller.write_register.assert_not_called()
    controller.write_registers.assert_not_called()


def test_window_and_missing_word() -> None:
    registers = {30018: 407, 46507: 10, 46508: 30, 46509: 11, 46510: 45, 46617: 60000}
    controller = controller_for(registers)
    items = {s.entity_description.key: s for s in h3_limits(controller)}
    with patch.object(H3Manager197Sensor, "schedule_update_ha_state"):
        window = items["low_import_window_1"]
        window.update_callback(set(registers))
        assert window.native_value == "10:30-11:45"
        registers[46508] = 60
        window.update_callback(set(registers))
        assert window.native_value is None
        export = items["export_power_limit"]
        export.update_callback(set(registers))
        assert export.native_value is None
