"""Regression coverage for #1368 and multi-inverter dashboard setup."""

from copy import deepcopy
from typing import Any
from unittest.mock import AsyncMock
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
from homeassistant.components.energy import data
from homeassistant.helpers import entity_registry as er

from custom_components.foxess_modbus import energy_dashboard as dashboard


def inverter(prefix: str, count: int) -> dict[str, str]:
    keys = [
        "solar_energy_total",
        "battery_charge_total",
        "battery_discharge_total",
        "grid_consumption_energy_total",
        "feed_in_energy_total",
    ]
    keys.extend(f"pv{i}_energy_total" for i in range(1, count + 1))
    return {k: f"sensor.{prefix}_{k}" for k in keys}


DEVICES = {"master": inverter("inverter", 2), "peer": inverter("h3_8", 3)}
SITE = {"master": "master", "capacities": {"master": 8.64, "peer": 0}}
REQUEST = {"batteries": ["master", "peer"], "meter": "master"}


@pytest.mark.parametrize("count", [1, 2, 3, 4, 6])
def test_dynamic_strings_and_no_implicit_battery(count: int) -> None:
    result = dashboard.merge_sources([], {"id": inverter("example", count)}, {}, {})
    assert len(result) == count
    assert all(s["type"] == "solar" for s in result)
    data.ENERGY_SOURCE_SCHEMA(result)


def test_native_schema_and_repeated_setup() -> None:
    result = dashboard.merge_sources([], DEVICES, SITE, REQUEST)
    data.ENERGY_SOURCE_SCHEMA(result)
    assert len(result) == 7
    (battery,) = [s for s in result if s["type"] == "battery"]
    assert battery["stat_energy_from"] == "sensor.inverter_battery_discharge_total"
    assert battery["stat_energy_to"] == "sensor.inverter_battery_charge_total"
    (grid,) = [s for s in result if s["type"] == "grid"]
    if dashboard.UNIFIED:
        assert grid["stat_energy_from"] == "sensor.inverter_grid_consumption_energy_total"
        assert grid["stat_energy_to"] == "sensor.inverter_feed_in_energy_total"
        assert "flow_from" not in grid and "flow_to" not in grid
    else:
        assert len(grid["flow_from"]) == len(grid["flow_to"]) == 1
    assert dashboard.merge_sources(result, DEVICES, SITE, REQUEST) == result


def test_preserve_meter_prices_forecast_and_totals() -> None:
    existing: list[dict[str, Any]] = [
        {
            "type": "grid",
            "stat_energy_from": "sensor.external_in",
            "stat_energy_to": "sensor.external_out",
            "number_energy_price": 0.29,
            "number_energy_price_export": 0.07,
        },
        {
            "type": "solar",
            "stat_energy_from": "sensor.inverter_solar_energy_total",
            "config_entry_solar_forecast": ["existing"],
        },
        {"type": "gas", "stat_energy_from": "sensor.gas"},
    ]
    baseline = deepcopy(existing)
    result = dashboard.merge_sources(existing, DEVICES, SITE, REQUEST)
    assert result[:3] == baseline == existing
    assert len(result) == 7
    assert [s for s in result if s["type"] == "grid"] == [existing[0]]
    assert all("inverter_pv" not in s["stat_energy_from"] for s in result)


def test_reject_slave_meter_and_batteryless_pair() -> None:
    site = {"master": "master", "capacities": {"master": 0, "peer": 0}}
    request = {**REQUEST, "meter": "peer", "solar": ["sensor.h3_8_pv3_energy_total"]}
    result = dashboard.merge_sources([], DEVICES, site, request)
    assert len(result) == 1 and result[0]["stat_energy_from"] == "sensor.h3_8_pv3_energy_total"


def test_repair_only_owned_pairs_and_preserve_prices() -> None:
    with patch.object(dashboard, "UNIFIED", False):
        legacy = dashboard.grid_source(
            "sensor.inverter_grid_consumption_energy_total", "sensor.inverter_feed_in_energy_total"
        )
    legacy["flow_from"][0]["number_energy_price"] = 0.29
    legacy["flow_to"][0]["number_energy_price"] = 0.07
    with patch.object(dashboard, "UNIFIED", True):
        repaired = dashboard.merge_sources([legacy], DEVICES, SITE, {"repair_grid": True})
        (grid,) = repaired
        assert grid["stat_energy_from"] == "sensor.inverter_grid_consumption_energy_total"
        assert grid["stat_energy_to"] == "sensor.inverter_feed_in_energy_total"
        assert grid["number_energy_price"] == 0.29
        assert grid["number_energy_price_export"] == 0.07
        assert "flow_from" not in grid and "flow_to" not in grid
        assert dashboard.repair_grid({**legacy, "power": [{}]}, DEVICES) is None
        assert dashboard.repair_grid({**legacy, "cost_adjustment_day": 2}, DEVICES) is None
        assert dashboard.repair_grid(legacy, {}) is None
        assert dashboard.repair_grid({**legacy, "flow_to": []}, DEVICES) is None
    if dashboard.UNIFIED:
        data.ENERGY_SOURCE_SCHEMA(repaired)


def test_registry_uses_renames_and_skips_disabled_inputs() -> None:
    keys = {
        "pv1_power": "a",
        "pv1_energy_total": "b",
        "pv2_power": "c",
        "pv2_energy_total": "d",
        "pv3_energy_total": "e",
    }
    entry = MagicMock(entry_id="entry", runtime_data={"energy_sensors": {"unit": keys}})
    rows = {
        key: MagicMock(entity_id=f"sensor.renamed_{key}", config_entry_id="entry", disabled_by=None)
        for key in keys.values()
    }
    rows["c"].disabled_by = "user"
    rows["e"].config_entry_id = "other"
    with patch.object(er, "async_get") as get_registry:
        get_registry.return_value.async_get_entity_id.side_effect = lambda _domain, _platform, uid: uid
        get_registry.return_value.async_get.side_effect = rows.get
        result = dashboard.available_sensors(MagicMock(), entry)
    assert result["unit"] == {"pv1_power": "sensor.renamed_a", "pv1_energy_total": "sensor.renamed_b"}


async def test_invalid_merge_never_written() -> None:
    manager = MagicMock(data={"energy_sources": [{"type": "bad"}]}, async_update=AsyncMock())
    with (
        patch.object(data, "async_get_manager", AsyncMock(return_value=manager)),
        patch.object(dashboard, "available_sensors", return_value=DEVICES),
        pytest.raises(Exception, match="type|source"),
    ):
        await dashboard.apply_sources(MagicMock(), MagicMock(options={}), {})
    manager.async_update.assert_not_awaited()
