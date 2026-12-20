"""Exercise the parallel sensor lifecycle and partial measurements."""

from datetime import timedelta
from math import inf
from math import nan
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from custom_components.foxess_modbus.entities.site_sensor import SiteMember
from custom_components.foxess_modbus.entities.site_sensor import SiteSensor
from custom_components.foxess_modbus.entities.site_sensor import SiteSource
from custom_components.foxess_modbus.entities.site_sensor import site_sensors
from custom_components.foxess_modbus.entities.site_sensor import site_value

FIRST = SiteSource("sensor.first", 8.64)
SECOND = SiteSource("sensor.second", 17.28)


def test_weighted_soc() -> None:
    assert site_value((FIRST,), [8], soc=True) == pytest.approx(8)
    assert site_value((FIRST, SECOND), [80, 20], soc=True) == pytest.approx(40)
    assert site_value((FIRST, SECOND), [0, 0], soc=True) == 0
    assert site_value((FIRST, SECOND), [80], soc=True) is None
    assert site_value((SiteSource("sensor.no_capacity"),), [10], soc=True) is None


@pytest.mark.parametrize("bad", [-1, 101, inf, nan])
def test_bad_soc(bad: float) -> None:
    assert site_value((FIRST,), [bad], soc=True) is None


def test_independent_inputs_only() -> None:
    assert site_value((FIRST, SECOND), [0.5, 0.3], soc=False) == pytest.approx(0.8)
    assert site_value((FIRST, FIRST), [1, 1], soc=False) is None
    assert site_value((FIRST, SECOND), [1], soc=False) is None
    assert site_value((FIRST,), [nan], soc=False) is None
    assert site_value((), [], soc=False) is None


def _member(host: str, meter: bool) -> SiteMember:
    controller = MagicMock()
    controller.inverter_details = {
        "inverter_base": "H3",
        "h3_meter": meter,
        "host": host,
        "modbus_slave": 247,
        "poll_rate": 10,
    }
    sensors = {}
    for index, key in enumerate(
        [
            "pv1_power",
            "pv2_power",
            "battery_soc",
            "battery_charge",
            "battery_discharge",
            "inv_power_R",
            "inv_power_S",
            "inv_power_T",
        ]
    ):
        sensors[key] = MagicMock(addresses=[index], native_value=8 if key == "battery_soc" else 0.25, available=True)
    return SiteMember(controller, sensors)


def test_no_implicit_parallel_group() -> None:
    members = {"a": _member("one", True), "b": _member("two", False)}
    options = {"master": "a", "capacities": {"a": 8.64, "b": 0}}
    assert not site_sensors("entry", {}, members)
    assert not site_sensors("entry", options, {"a": members["a"]})
    assert not site_sensors("entry", dict(options, master="b"), members)
    assert not site_sensors("entry", options, {**members, "b": _member("one", False)})
    assert not site_sensors("entry", options, {**members, "b": _member("two", True)})
    assert not site_sensors("entry", options, {**members, "c": _member("three", False)})
    no_banks = site_sensors("entry", dict(options, capacities={"a": 0, "b": 0}), members)
    assert {sensor.entity_description.key for sensor in no_banks} == {"pv_power", "inverter_power"}


async def test_partial_power_unavailable(hass: HomeAssistant) -> None:
    master, peer = _member("one", True), _member("two", False)
    options = {"master": "a", "capacities": {"a": 8.64, "b": 0}}
    sensors = {s.entity_description.key: s for s in site_sensors("entry", options, {"a": master, "b": peer})}
    assert set(sensors) == {
        "pv_power",
        "inverter_power",
        "battery_charge",
        "battery_discharge",
        "battery_soc",
        "battery_energy",
        "battery_capacity",
    }
    pv = sensors["pv_power"]
    with patch.object(SiteSensor, "async_write_ha_state"):
        for sensor in sensors.values():
            sensor.hass = hass
            await sensor.async_added_to_hass()
            for watch in sensor._watches:  # noqa: SLF001
                assert not watch.addresses
                if watch.controller is master.controller:
                    watch.update_callback(set(range(8)))
        await hass.async_block_till_done()
        assert not pv.available
        assert sensors["battery_soc"].native_value == pytest.approx(8)
        assert sensors["battery_energy"].native_value == pytest.approx(0.6912)
        assert sensors["battery_capacity"].native_value == 8.64
        second = pv._watches[1]  # noqa: SLF001
        second.update_callback({0})
        await hass.async_block_till_done()
        assert not pv.available
        second.update_callback({0, 1})
        await hass.async_block_till_done()
        assert pv.available and pv.native_value == 1
        second._expire()  # noqa: SLF001
        assert not pv.available and pv.native_value is None
        second.update_callback({0, 1})
        await hass.async_block_till_done()
        assert pv.available
        setattr(second.sources[0], "available", False)  # noqa: B010
        pv.refresh()
        assert not pv.available
        assert sensors["battery_soc"].available
        for sensor in sensors.values():
            await sensor.async_will_remove_from_hass()
            assert all(not watch.active for watch in sensor._watches)  # noqa: SLF001


@pytest.mark.parametrize(("model", "count"), [("H3", 2), ("H3_SMART", 3), ("H3_SMART", 4), ("H3_PRO", 6)])
async def test_dynamic_strings(hass: HomeAssistant, model: str, count: int) -> None:
    first, second = _member("a", True), _member("b", False)
    second.controller.inverter_details["inverter_base"] = model
    inputs = dict(second.sensors)
    for n in range(3, count + 1):
        inputs[f"pv{n}_power"] = MagicMock(addresses=[n + 10], native_value=0.25, available=True)
    inputs["pv_power_now"] = MagicMock(native_value=500, available=True)
    inputs["pv1_energy_total"] = MagicMock(native_value=600, available=True)
    inputs["pv1_voltage"] = MagicMock(native_value=700, available=True)
    members = {"a": first, "b": SiteMember(second.controller, inputs)}
    opts = {"master": "a", "capacities": {"a": 0, "b": 0}}
    pv = next(x for x in site_sensors("entry", opts, members) if x.entity_description.key == "pv_power")
    pv.hass = hass
    with patch.object(SiteSensor, "async_write_ha_state"):
        await pv.async_added_to_hass()
        for watch in pv._watches:  # noqa: SLF001
            watch.update_callback(set(range(20)))
        await hass.async_block_till_done()
        assert pv.native_value == 0.25 * (2 + count)
        setattr(inputs[f"pv{count}_power"], "native_value", None)  # noqa: B010
        pv.refresh()
        assert not pv.available
        await pv.async_will_remove_from_hass()


@pytest.mark.parametrize("peer_capacity", [0, 10])
async def test_energy_counters(hass: HomeAssistant, peer_capacity: int) -> None:
    keys = [
        "solar_energy_today",
        "solar_energy_total",
        "total_yield_today",
        "total_yield_total",
        "battery_charge_today",
        "battery_charge_total",
        "battery_discharge_today",
        "battery_discharge_total",
    ]
    members = {}
    for i, host in enumerate(("a", "b")):
        m = _member(host, i == 0)
        readings = dict(m.sensors)
        for n, k in enumerate(keys):
            readings[k] = MagicMock(native_value=(i + 1) * (n + 1), addresses=[20 + n], available=True)
        members[host] = SiteMember(m.controller, readings)
    options = {"master": "a", "capacities": {"a": 8.64, "b": peer_capacity}}
    sensors = {s.entity_description.key: s for s in site_sensors("entry", options, members)}
    assert len(sensors) == 15
    with patch.object(SiteSensor, "async_write_ha_state"):
        for n, key in enumerate(keys):
            sensor = sensors[key]
            sensor.hass = hass
            await sensor.async_added_to_hass()
            for watch in sensor._watches:  # noqa: SLF001
                watch.update_callback({20 + n})
        await hass.async_block_till_done()
        for n, key in enumerate(keys):
            sensor = sensors[key]
            assert sensor.native_unit_of_measurement == "kWh"
            assert sensor.native_value == (n + 1) * (1 if not peer_capacity and key.startswith("battery_") else 3)
        # A rejected zero on one unit must never become a partial site total.
        total = sensors["solar_energy_total"]
        peer = members["b"].sensors["solar_energy_total"]
        setattr(peer, "native_value", None)  # noqa: B010
        total.refresh()
        assert not total.available and total.native_value is None
        setattr(peer, "native_value", 4)  # noqa: B010
        total.refresh()
        assert total.available and total.native_value == 6
        today = sensors["solar_energy_today"]
        today._watches[0].day = dt_util.now().date() - timedelta(days=1)  # noqa: SLF001
        today.refresh()
        assert not today.available
        sensors["solar_energy_total"]._watches[1]._expire()  # noqa: SLF001
        assert not sensors["solar_energy_total"].available
        for key in keys:
            await sensors[key].async_will_remove_from_hass()
