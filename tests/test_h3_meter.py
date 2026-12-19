"""Regression tests for the H3 meter option and firmware-dependent register subscriptions."""

from unittest.mock import MagicMock
from unittest.mock import patch

import pytest

from custom_components.foxess_modbus.common.types import Inv
from custom_components.foxess_modbus.common.types import RegisterType
from custom_components.foxess_modbus.entities.entity_descriptions import ENTITIES
from custom_components.foxess_modbus.entities.h3_load_sensor import H3LoadSensor
from custom_components.foxess_modbus.entities.h3_load_sensor import LoadPowerDescription
from custom_components.foxess_modbus.entities.modbus_sensor import ModbusSensor

FACTORIES = {item.key: item for item in ENTITIES if isinstance(item, LoadPowerDescription)}


def _controller(model: str = "H3", *, enabled: bool = True) -> MagicMock:
    controller = MagicMock()
    controller.inverter_details = {
        "inverter_base": model,
        "h3_meter": enabled,
        "entity_id_prefix": "unit",
        "unique_id_prefix": "Unit",
    }
    controller.read.return_value = None
    return controller


@pytest.mark.parametrize(
    ("key", "legacy", "modern", "watts"),
    [
        ("load_power_R", [31029], 39220, 654),
        ("load_power_S", [31030], 39222, 1484),
        ("load_power_T", [31031], 39224, 73),
        ("load_power", [], 39226, 2211),
    ],
)
def test_meter_registers(key: str, legacy: list[int], modern: int, watts: int) -> None:
    controller = _controller()
    sensor = FACTORIES[key].create_entity_if_supported(controller, Inv.H3_180, RegisterType.HOLDING)
    assert isinstance(sensor, H3LoadSensor)
    identity = sensor.entity_id, sensor.unique_id
    assert sensor.addresses == legacy
    registers = {30018: 407, modern: watts}
    controller.read.side_effect = lambda addr, **_kw: registers.get(addr if isinstance(addr, int) else addr[0])
    with patch.object(H3LoadSensor, "schedule_update_ha_state"):
        sensor.update_callback({30018})
        assert sensor.addresses == [modern, modern - 1]
        sensor.update_callback({modern})
        assert sensor.native_value == pytest.approx(watts / 1000)
        registers[modern] = 0
        sensor.update_callback({modern})
        assert sensor.native_value == 0
        registers[30018] = 0x0195
        sensor.update_callback({30018})
        assert sensor.addresses == legacy
        assert sensor.native_value is None
        assert (sensor.entity_id, sensor.unique_id) == identity
    controller.write_register.assert_not_called()
    controller.write_registers.assert_not_called()


@pytest.mark.parametrize("version", [None, 0, 197, 0x0180, 0x0193, 0x0198])
def test_unverified_firmware_keeps_legacy_mapping(version: int | None) -> None:
    controller = _controller()
    controller.read.return_value = version
    phase = FACTORIES["load_power_R"].create_entity_if_supported(controller, Inv.H3_180, RegisterType.HOLDING)
    total = FACTORIES["load_power"].create_entity_if_supported(controller, Inv.H3_180, RegisterType.HOLDING)
    assert isinstance(phase, H3LoadSensor) and isinstance(total, H3LoadSensor)
    phase.update_callback({30018})
    total.update_callback({30018})
    assert phase.addresses == [31029] and not total.available


@pytest.mark.parametrize(
    ("base", "profile", "enabled"),
    [("H3", Inv.H3_180, False), ("H3", Inv.H3_PRE180, True), ("AC3", Inv.H3_180, True)],
)
def test_opt_out_and_other_profiles(base: str, profile: Inv, enabled: bool) -> None:
    controller = _controller(base, enabled=enabled)
    controller.read.return_value = 407
    phase = FACTORIES["load_power_R"].create_entity_if_supported(controller, profile, RegisterType.HOLDING)
    assert isinstance(phase, ModbusSensor) and phase.addresses == [31029]
    assert FACTORIES["load_power"].create_entity_if_supported(controller, profile, RegisterType.HOLDING) is None
