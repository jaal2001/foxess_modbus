"""Append explicitly requested sources after the sensor registry is populated."""

import copy
import re
from typing import Any
from typing import cast

import voluptuous as vol
from homeassistant.components.energy import data
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.selector import selector

from .common.types import FoxConfigEntry
from .const import DOMAIN
from .const import PARALLEL_SITE

REQUEST = "initial_energy_setup"
UNIFIED = "stat_energy_from" in data.GridSourceType.__annotations__
PV_KEY = re.compile(r"pv[1-9][0-9]*_energy_total")
Sensors = dict[str, dict[str, str]]
Source = dict[str, Any]


def available_sensors(hass: HomeAssistant, entry: FoxConfigEntry) -> Sensors:
    """Resolve actual, potentially renamed IDs only for active sensors of the current profile."""
    registry = er.async_get(hass)
    devices: Sensors = {}
    for device, keys in entry.runtime_data.get("energy_sensors", {}).items():
        active = {}
        for key, uid in keys.items():
            entity_id = registry.async_get_entity_id("sensor", DOMAIN, uid)
            row = registry.async_get(entity_id) if entity_id else None
            if row and row.config_entry_id == entry.entry_id and row.disabled_by is None:
                active[key] = row.entity_id
        devices[device] = {
            key: entity_id
            for key, entity_id in active.items()
            if not PV_KEY.fullmatch(key) or key.replace("_energy_total", "_power") in active
        }
    return devices


def selection_fields(
    labels: dict[str, str], batteries: list[str], meters: list[str], master: str = ""
) -> dict[Any, Any]:
    """A missing battery declaration never implies a battery."""
    fields: dict[Any, Any] = {}
    if batteries:
        fields[vol.Optional("batteries", default=batteries if master else [])] = selector(
            {
                "select": {
                    "multiple": True,
                    "mode": "list",
                    "options": [{"value": key, "label": labels[key]} for key in batteries],
                }
            }
        )
    if meters:
        fields[vol.Optional("meter", default=master if master in meters else "none")] = selector(
            {
                "select": {
                    "mode": "dropdown",
                    "translation_key": "energy_meter",
                    "options": [
                        {"value": "none", "label": "none"},
                        *[{"value": key, "label": labels[key]} for key in meters],
                    ],
                }
            }
        )
    return fields


def grid_source(import_id: str, export_id: str) -> Source:
    if UNIFIED:
        return {
            "type": "grid",
            "stat_energy_from": import_id,
            "stat_energy_to": export_id,
            "stat_cost": None,
            "entity_energy_price": None,
            "number_energy_price": None,
            "stat_compensation": None,
            "entity_energy_price_export": None,
            "number_energy_price_export": None,
        }
    return {
        "type": "grid",
        "cost_adjustment_day": 0.0,
        "flow_from": [
            {"stat_energy_from": import_id, "stat_cost": None, "entity_energy_price": None, "number_energy_price": None}
        ],
        "flow_to": [
            {
                "stat_energy_to": export_id,
                "stat_compensation": None,
                "entity_energy_price": None,
                "number_energy_price": None,
            }
        ],
    }


def repair_grid(source: Source, devices: Sensors) -> list[Source] | None:
    """Recognize only complete FoxESS grid pairs written by the old setup flow."""
    if (
        not UNIFIED
        or source.get("type") != "grid"
        or set(source) - {"type", "flow_from", "flow_to", "cost_adjustment_day"}
    ):
        return None
    imports, exports = source.get("flow_from"), source.get("flow_to")
    if not imports or not exports or len(imports) != len(exports) or source.get("cost_adjustment_day", 0) != 0:
        return None
    pairs = {
        (ids["grid_consumption_energy_total"], ids["feed_in_energy_total"])
        for ids in devices.values()
        if "grid_consumption_energy_total" in ids and "feed_in_energy_total" in ids
    }
    rates = {"entity_energy_price", "number_energy_price"}
    converted = []
    for incoming, outgoing in zip(imports, exports, strict=True):
        if set(incoming) - rates - {"stat_energy_from", "stat_cost"} or set(outgoing) - rates - {
            "stat_energy_to",
            "stat_compensation",
        }:
            return None
        pair = incoming.get("stat_energy_from"), outgoing.get("stat_energy_to")
        if pair not in pairs:
            return None
        grid = grid_source(incoming["stat_energy_from"], outgoing["stat_energy_to"])
        grid.update(incoming)
        grid["stat_compensation"] = outgoing.get("stat_compensation")
        for key in rates:
            grid[key + "_export"] = outgoing.get(key)
        converted.append(grid)
    return converted


async def existing_sources(hass: HomeAssistant) -> list[Source]:
    manager = await data.async_get_manager(hass)
    return cast(list[Source], manager.data["energy_sources"]) if manager.data else []


def merge_sources(existing: list[Source], devices: Sensors, site: Source, request: Source) -> list[Source]:
    """Preserve existing sources, including prices, names, rates and forecast settings."""
    if request.get("repair_grid"):
        # A repair must not implicitly add solar strings, meters or batteries.
        return [item for source in existing for item in (repair_grid(source, devices) or [copy.deepcopy(source)])]
    sources = copy.deepcopy(existing)
    used = {s.get(k) for s in sources for k in ("stat_energy_from", "stat_energy_to")}
    selected = request.get("solar")
    for device, sensors in devices.items():
        if sensors.get("solar_energy_total", "") not in used:
            for key, entity_id in sensors.items():
                if PV_KEY.fullmatch(key) and entity_id not in used and (selected is None or entity_id in selected):
                    sources.append(
                        {"type": "solar", "stat_energy_from": entity_id, "config_entry_solar_forecast": None}
                    )
                    used.add(entity_id)
        if device not in request.get("batteries", []) or (site and site.get("capacities", {}).get(device, 0) <= 0):
            continue
        charge = sensors.get("battery_charge_total")
        discharge = sensors.get("battery_discharge_total")
        if charge and discharge and charge not in used and discharge not in used:
            sources.append({"type": "battery", "stat_energy_to": charge, "stat_energy_from": discharge})
            used.update((charge, discharge))
    meter = request.get("meter")
    if (
        meter
        and meter in devices
        and (not site or site.get("master") == meter)
        and not any(s["type"] == "grid" for s in sources)
    ):
        imported = devices[meter].get("grid_consumption_energy_total")
        exported = devices[meter].get("feed_in_energy_total")
        if imported and exported:
            sources.append(grid_source(imported, exported))
    return sources


async def apply_sources(hass: HomeAssistant, entry: FoxConfigEntry, request: Source) -> bool:
    """Read the latest preferences at submission and validate before making a single update."""
    manager = await data.async_get_manager(hass)
    existing = cast(list[Source], manager.data["energy_sources"]) if manager.data else []
    devices = available_sensors(hass, entry)
    sources = merge_sources(existing, devices, entry.options.get(PARALLEL_SITE, {}), request)
    if sources == existing:
        return False
    # Validate a copy so HA schema defaults never rewrite unrelated sources.
    data.ENERGY_SOURCE_SCHEMA(copy.deepcopy(sources))
    await manager.async_update(cast(data.EnergyPreferencesUpdate, {"energy_sources": sources}))
    return True
