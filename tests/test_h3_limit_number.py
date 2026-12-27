from unittest.mock import AsyncMock
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
from homeassistant.exceptions import HomeAssistantError

from custom_components.foxess_modbus.common.types import RegisterType
from custom_components.foxess_modbus.entities.h3_limit_number import H3LimitNumber
from custom_components.foxess_modbus.entities.h3_limit_number import limit_controls
from custom_components.foxess_modbus.number import async_setup_entry


def device() -> MagicMock:
    controller = MagicMock(is_connected=True)
    controller.inverter_details = {
        "inverter_base": "H3",
        "inverter_conn": "AUX",
        "h3_meter": True,
        "entity_id_prefix": "test",
    }
    controller.read.return_value = 407
    controller.write_verified_limit = AsyncMock()
    controller.write_register = AsyncMock()
    controller.write_registers = AsyncMock()
    controller.read_registers = AsyncMock(return_value=[0, 1000])
    return controller


async def test_master_only() -> None:
    entry = MagicMock(data={"inverters": {"a": {}, "b": {}}}, options={"parallel_site": {"master": "b"}})
    entry.runtime_data = {"controllers": [device(), device()]}
    add = MagicMock()
    with patch("custom_components.foxess_modbus.number.create_entities", side_effect=[[], []]):
        await async_setup_entry(MagicMock(), entry, add)
    assert add.call_args_list[0].args[0] == []
    controls = add.call_args_list[1].args[0]
    assert len(controls) == 4
    assert all(not n.entity_description.entity_registry_enabled_default for n in controls)


@pytest.mark.parametrize(
    ("index", "value", "start"), [(0, 60000, 46616), (1, 150, 46501), (2, 40, 46503), (3, 900, 46504)]
)
async def test_limit_write(index: int, value: int, start: int) -> None:
    controller = device()
    control = limit_controls(controller)[index]
    controller.read.side_effect = lambda addr, **_kwargs: 407 if addr == 30018 else 40
    with patch.object(H3LimitNumber, "async_write_ha_state"):
        await control.async_set_native_value(value)
    controller.write_verified_limit.assert_awaited_once_with(
        start, [value] if index == 2 else [0, value], control.entity_description.name, "%" if index == 2 else "W"
    )
    if index in (0, 3):
        controller.read_registers.assert_awaited_once_with(46504 if index == 0 else 46616, 2, RegisterType.HOLDING)


@pytest.mark.parametrize(
    ("index", "value"), [(0, 999), (3, 1001), (1, -1), (1, 60001), (2, 9), (2, 101), (1, 0.5), (1, float("nan"))]
)
async def test_no_invalid_write(index: int, value: float) -> None:
    controller = device()
    control = limit_controls(controller)[index]
    controller.read.side_effect = lambda addr, **_kwargs: 407 if addr == 30018 else 40
    with pytest.raises(HomeAssistantError):
        await control.async_set_native_value(value)
    controller.write_register.assert_not_called()
    controller.write_registers.assert_not_called()
    controller.write_verified_limit.assert_not_called()


async def test_manager_change() -> None:
    controller = device()
    controller.read.return_value = None
    control = limit_controls(controller)[0]
    assert not control.addresses and not control.available
    with patch.object(H3LimitNumber, "schedule_update_ha_state"):
        controller.read.return_value = 407
        control.update_callback({30018})
        assert control.addresses == [46617, 46616]
        controller.read.return_value = 405
        control.update_callback({30018})
        assert not control.addresses
    with pytest.raises(HomeAssistantError):
        await control.async_set_native_value(1000)
    controller.write_registers.assert_not_called()
    controller.write_verified_limit.assert_not_called()
    controller.inverter_details["h3_meter"] = False
    assert not limit_controls(controller)


def test_experimental_labels_preserve_control_ids() -> None:
    controls = limit_controls(device())
    assert {control.entity_id for control in controls if "(experimental)" in str(control.entity_description.name)} == {
        "number.test_export_power_limit",
        "number.test_export_peak_limit",
    }
    assert {control.entity_id for control in controls} == {
        "number.test_export_power_limit",
        "number.test_import_power_limit",
        "number.test_peak_shaving_threshold_soc",
        "number.test_export_peak_limit",
    }
