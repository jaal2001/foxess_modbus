"""Reproduce the two simultaneous 51.8 kWh jumps reported on upstream #1349."""

from unittest.mock import AsyncMock
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
from homeassistant.exceptions import HomeAssistantError

from custom_components.foxess_modbus.entities.battery_counter import BatteryCounter
from custom_components.foxess_modbus.entities.modbus_sensor import BatteryEnergySensor
from tests.test_lifetime_energy import counter
from tests.test_lifetime_energy import device


@pytest.mark.parametrize("direction", ["charge", "discharge"])
@pytest.mark.parametrize(("period", "before"), [("total", 14559), ("today", 0)])
async def test_offset_review_restart_and_recovery(direction: str, period: str, before: int) -> None:
    controller = device()
    controller.inverter_capacity = 6000
    store = MagicMock(async_save=AsyncMock(), async_load=AsyncMock(return_value=None))

    def make() -> BatteryEnergySensor:
        sensor = counter(controller, f"battery_{direction}_{period}")
        assert isinstance(sensor, BatteryEnergySensor)
        sensor.store = store
        return sensor

    def poll(raw: int, expected: float | None) -> None:
        controller.read.return_value = raw
        sensor.update_callback(set(sensor.addresses))
        assert sensor.native_value == expected

    with patch.object(BatteryEnergySensor, "schedule_update_ha_state"):
        sensor = make()
        poll(before, before / 10)
        poll(before + 518, None)
        assert sensor.extra_state_attributes["counter_status"] == "blocked"
        data = sensor.extra_restore_state_data
        sensor = make()
        with patch.object(sensor, "async_get_last_extra_data", AsyncMock(return_value=data)):
            await sensor.async_added_to_hass()
        poll(before + 519, None)
        await sensor.async_correct(51.8)
        assert sensor.native_value == (before + 1) / 10
        store.async_load.return_value = store.async_save.await_args.args[0]
        data = sensor.extra_restore_state_data
        sensor = make()
        with patch.object(sensor, "async_get_last_extra_data", AsyncMock(return_value=data)):
            await sensor.async_added_to_hass()
        poll(before + 520, (before + 2) / 10)
        await sensor.async_correct(51.8)
        assert sensor.native_value == (before + 2) / 10
        await sensor.async_correct(0)
        assert sensor.native_value == (before + 520) / 10
        controller.write_registers.assert_not_called()


def test_deadline_and_outage() -> None:
    g = BatteryCounter(False)
    assert g.read(1455.9, 0, "a", 6000) == 1455.9
    assert g.read(1507.7, 20, "a", 6000) is None
    assert g.read(1507.7, 86400, "b", 6000) is None
    assert g.read(1456, 86401, "b", 6000) == 1456
    assert g.read(1508, 172800, "c", 6000) == 1508


@pytest.mark.parametrize("correct", [True, False])
def test_midnight(correct: bool) -> None:
    g = BatteryCounter(True)
    g.read(0, 0, "a", 10000)
    assert g.read(51.8, 20, "a", 10000) is None
    decision = {}
    if correct:
        decision = g.decision(51.8, 30, "a", "token")
        g.restore({}, decision)
    assert g.read(51.8, 40, "b", 10000) is None
    assert g.read(0.1, 50, "b", 10000) == 0.1
    assert g.offset == 0
    g.restore({"native_value": 0.1, "reference_time": 50, "day": "b", "revision": g.revision}, decision)
    assert g.read(0.2, 60, "b", 10000) == 0.2


def test_decision_validation() -> None:
    g = BatteryCounter(False)
    g.read(10, 0, "a", 10000)
    with pytest.raises(HomeAssistantError):
        g.decision(1, 1, "a", "token")
    assert g.read(50, 20, "a", 10000) is None
    for value in (float("nan"), float("inf"), -1, 51):
        with pytest.raises(HomeAssistantError):
            g.decision(value, 21, "a", "token")
    assert g.read(10.1, 30, "a", 10000) == 10.1


def test_daily_zero_does_not_replace_offset_or_jump_reference() -> None:
    guard = BatteryCounter(True)
    assert guard.read(3.6, 0, "a", 6000) == 3.6
    assert guard.read(0, 10, "a", 6000) is None
    assert guard.read(3.6, 20, "a", 6000) == 3.6
    assert guard.read(55.4, 30, "a", 6000) is None
    assert guard.read(0, 40, "a", 6000) is None
    with pytest.raises(HomeAssistantError):
        guard.decision(0, 40, "a", "invalid")
    assert guard.read(55.4, 50, "a", 6000) is None
    guard.restore({}, guard.decision(51.8, 50, "a", "new"))
    assert guard.read(0, 60, "a", 6000) is None
    assert guard.read(55.5, 70, "a", 6000) == 3.7
    assert guard.read(0, 80, "b", 6000) == 0
