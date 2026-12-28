"""Regression coverage for transient zero states in hardware counters (#1349)."""

from datetime import datetime
from unittest.mock import AsyncMock
from unittest.mock import MagicMock
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from homeassistant.components.sensor import RestoreSensor
from homeassistant.components.sensor import SensorEntity
from homeassistant.components.sensor import SensorExtraStoredData

from custom_components.foxess_modbus.common.types import Inv
from custom_components.foxess_modbus.common.types import RegisterType
from custom_components.foxess_modbus.diagnostics import async_get_config_entry_diagnostics
from custom_components.foxess_modbus.entities.daily_counter import DAILY_ENERGY_KEYS
from custom_components.foxess_modbus.entities.entity_descriptions import ENTITIES
from custom_components.foxess_modbus.entities.modbus_battery_sensor import ModbusBatterySensor
from custom_components.foxess_modbus.entities.modbus_sensor import LIFETIME_ENERGY_KEYS
from custom_components.foxess_modbus.entities.modbus_sensor import LifetimeEnergySensor
from custom_components.foxess_modbus.entities.modbus_sensor import ModbusSensor
from custom_components.foxess_modbus.entities.modbus_sensor import ModbusSensorDescription


def counter(controller: MagicMock, key: str) -> ModbusSensor:
    bms = key.startswith("bms_")
    for item in ENTITIES:
        if isinstance(item, ModbusSensorDescription) and item.key == key:
            entity = item.create_entity_if_supported(
                controller, Inv.H1_G1 if bms else Inv.H3_180, RegisterType.INPUT if bms else RegisterType.HOLDING
            )
            if isinstance(entity, ModbusSensor):
                return entity
    raise AssertionError(key)


def device() -> MagicMock:
    device = MagicMock(is_connected=True, device_disabled=False)
    device.inverter_details = {"entity_id_prefix": "test", "inverter_base": "H3"}
    return device


@pytest.mark.parametrize("key", sorted(LIFETIME_ENERGY_KEYS))
def test_lifetime_zero_burst_and_reset(key: str) -> None:
    controller = device()
    sensor = counter(controller, key)
    assert isinstance(sensor, LifetimeEnergySensor)
    if key == "bms_watthours_total":
        assert isinstance(sensor, ModbusBatterySensor)
    with patch.object(sensor, "schedule_update_ha_state"):

        def update(raw: int | None) -> None:
            controller.read.side_effect = lambda address, **_kw: raw if isinstance(address, list) else 1
            sensor.update_callback(set(sensor.addresses))

        update(0)
        assert sensor.native_value == 0
        update(10)
        original = sensor.native_value
        assert original
        update(None)
        assert sensor.native_value is None
        for _ in range(200):
            update(0)
            assert sensor.native_value is None
        assert sensor.rejected_zero_samples == 200
        update(10)
        assert sensor.native_value == original
        update(1)
        assert sensor.native_value is None
        assert sensor.extra_state_attributes["counter_status"] == "blocked"
        update(10)
        assert sensor.native_value == original
        # A spike followed by a plausible sample must not replace the baseline.
        update(60000)
        assert sensor.native_value is None
        update(11)
        assert sensor.native_value == pytest.approx(float(original) * 1.1)


@pytest.mark.parametrize(
    "key",
    [
        "solar_energy_today",
        "total_yield_today",
        "battery_charge_today",
        "battery_discharge_today",
        "feed_in_energy_today",
        "grid_consumption_energy_today",
        "input_energy_today",
        "load_energy_today",
    ],
)
async def test_day_rollover(key: str) -> None:
    controller = device()
    sensor = counter(controller, key)
    tz = ZoneInfo("Europe/Berlin")

    def poll(raw: int | None, expected: float | None) -> None:
        controller.read.return_value = raw
        sensor.update_callback(set(sensor.addresses))
        assert sensor.native_value == (pytest.approx(expected) if expected is not None else None)

    with (
        patch.object(ModbusSensor, "schedule_update_ha_state"),
        patch("custom_components.foxess_modbus.entities.modbus_sensor.dt_util.now") as now,
    ):
        now.return_value = datetime(2026, 12, 21, 0, 1, tzinfo=tz)
        poll(0, 0)
        now.return_value = datetime(2026, 12, 21, 18, 0, tzinfo=tz)
        poll(87, 8.7)
        for _ in range(5):
            poll(0, None)
        poll(None, None)
        assert isinstance(sensor, RestoreSensor)
        saved = sensor.extra_restore_state_data
        sensor = counter(controller, key)
        with patch.object(sensor, "async_get_last_extra_data", AsyncMock(return_value=saved)):
            await sensor.async_added_to_hass()
        poll(0, None)
        poll(87, 8.7)
        entry = MagicMock(
            runtime_data={"ready": True, "controllers": [controller], "daily_sensors": [[sensor]]}, options={}
        )
        report = await async_get_config_entry_diagnostics(MagicMock(), entry)
        assert report["inverters"][0]["rejected_daily_zero_samples"] == {key: 1}
        now.return_value = datetime(2026, 12, 22, 0, 1, tzinfo=tz)
        poll(87, None)
        now.return_value = datetime(2026, 12, 22, 0, 45, tzinfo=tz)
        poll(87, None)
        poll(0, 0)
        poll(0, 0)
        poll(1, 0.1)
        poll(0, None)
        now.return_value = datetime(2026, 12, 23, 11, 45, tzinfo=tz)
        poll(12, 1.2)
        poll(0, None)


def test_daily_coverage() -> None:
    assert {
        d.key for d in ENTITIES if isinstance(d, ModbusSensorDescription) and d.key.endswith("_today")
    } == DAILY_ENERGY_KEYS


async def test_restore_during_bad_read_and_diagnostics() -> None:
    controller = device()
    original = counter(controller, "solar_energy_total")
    assert isinstance(original, LifetimeEnergySensor)
    with patch.object(original, "schedule_update_ha_state"):
        for value in (123, 0):
            controller.read.return_value = value
            original.update_callback(set(original.addresses))
    assert original.native_value is None
    restored = counter(controller, "solar_energy_total")
    assert isinstance(restored, LifetimeEnergySensor)
    with patch.object(restored, "async_get_last_extra_data", AsyncMock(return_value=original.extra_restore_state_data)):
        await restored.async_added_to_hass()
    assert restored.native_value is None
    restored.update_callback(set(restored.addresses))
    assert restored.native_value is None
    entry = MagicMock(
        runtime_data={"ready": True, "controllers": [controller], "lifetime_sensors": [[restored]]}, options={}
    )
    report = await async_get_config_entry_diagnostics(MagicMock(), entry)
    assert report["inverters"][0]["rejected_lifetime_zero_samples"] == {"solar_energy_total": 1}


def test_only_hardware_lifetime_energy_uses_guard() -> None:
    keys = {
        d.key
        for d in ENTITIES
        if isinstance(d, ModbusSensorDescription) and d.entity_type == SensorEntity and d.key.endswith("_total")
    }
    assert keys == LIFETIME_ENERGY_KEYS


async def test_beta6_reference_and_confirmed_replacement() -> None:
    controller = device()
    sensor = counter(controller, "solar_energy_total")
    assert isinstance(sensor, LifetimeEnergySensor)
    previous = SensorExtraStoredData(100.0, "kWh")
    store = MagicMock(async_save=AsyncMock(), async_load=AsyncMock(return_value=None))
    sensor.store = store
    with patch.object(sensor, "async_get_last_extra_data", AsyncMock(return_value=previous)):
        await sensor.async_added_to_hass()
    with patch.object(sensor, "schedule_update_ha_state"):
        controller.read.return_value = 5
        sensor.update_callback(set(sensor.addresses))
        assert sensor.native_value is None
        assert sensor.extra_state_attributes["reference_kwh"] == 100
        await sensor.async_correct(0)
        assert sensor.native_value == 0.5
        assert sensor.extra_state_attributes == {}
        store.async_save.assert_awaited_once()
        controller.write_registers.assert_not_called()


async def test_solar_block_survives_reload() -> None:
    controller = device()
    sensor = counter(controller, "solar_energy_total")
    assert isinstance(sensor, LifetimeEnergySensor)
    with patch.object(ModbusSensor, "schedule_update_ha_state"):
        for raw in (1000, 1518):
            controller.read.return_value = raw
            sensor.update_callback(set(sensor.addresses))
        assert sensor.native_value is None
        restored = counter(controller, "solar_energy_total")
        assert isinstance(restored, LifetimeEnergySensor)
        with patch.object(
            restored, "async_get_last_extra_data", AsyncMock(return_value=sensor.extra_restore_state_data)
        ):
            await restored.async_added_to_hass()
        restored.update_callback(set(restored.addresses))
        assert restored.native_value is None
        controller.read.return_value = 1001
        restored.update_callback(set(restored.addresses))
        assert restored.native_value == 100.1
