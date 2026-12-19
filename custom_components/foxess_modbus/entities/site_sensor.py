"""Read-only preview for explicitly configured parallel inverter systems. Observe only existing sensor subscriptions."""

import asyncio
import re
from asyncio import TimerHandle
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from math import fsum
from math import isfinite
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.components.sensor import SensorEntity
from homeassistant.components.sensor import SensorEntityDescription
from homeassistant.core import callback
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.util import dt as dt_util

from ..common.entity_controller import EntityController
from ..common.entity_controller import ModbusControllerEntity
from ..common.types import PARALLEL_MODELS
from ..const import DOMAIN
from ..const import H3_METER
from ..const import INVERTER_BASE
from ..const import POLL_RATE
from .modbus_sensor import ModbusSensor


@dataclass(frozen=True)
class SiteSource:
    """One explicitly assigned independent measurement, in the expected unit."""

    entity_id: str
    capacity_kwh: float | None = None


def site_value(sources: tuple[SiteSource, ...], values: list[float], *, soc: bool) -> float | None:
    """Reject partial totals. Only installed batteries may be assigned to SoC."""
    if not sources or len(sources) != len(values) or len({s.entity_id for s in sources}) != len(sources):
        return None
    if not all(isfinite(value) for value in values):
        return None
    if not soc:
        return fsum(values)
    weights = []
    for source, value in zip(sources, values, strict=True):
        capacity = source.capacity_kwh
        if capacity is None or not isfinite(capacity) or capacity <= 0 or not 0 <= value <= 100:
            return None
        weights.append(capacity)
    return fsum(v * w for v, w in zip(values, weights, strict=True)) / fsum(weights)


# Keep statistics disabled while validating the independence of the readings.
def power(key: str, name: str) -> SensorEntityDescription:
    return SensorEntityDescription(
        key=key,
        name=name,
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement="kW",
        suggested_display_precision=3,
    )


def energy(key: str, name: str) -> SensorEntityDescription:
    return SensorEntityDescription(
        key=key,
        name=name,
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement="kWh",
        suggested_display_precision=3,
    )


SITE_METRICS = (
    (power("pv_power", "Solar power (preview)"), ()),
    (energy("solar_energy_today", "Solar energy today"), ("solar_energy_today",)),
    (energy("solar_energy_total", "Solar energy total"), ("solar_energy_total",)),
    (energy("total_yield_today", "Total yield today"), ("total_yield_today",)),
    (energy("total_yield_total", "Total yield total"), ("total_yield_total",)),
    (energy("battery_charge_today", "Battery charge today"), ("battery_charge_today",)),
    (energy("battery_charge_total", "Battery charge total"), ("battery_charge_total",)),
    (energy("battery_discharge_today", "Battery discharge today"), ("battery_discharge_today",)),
    (energy("battery_discharge_total", "Battery discharge total"), ("battery_discharge_total",)),
    (power("inverter_power", "Inverter AC power (preview)"), ("inv_power_R", "inv_power_S", "inv_power_T")),
    (power("battery_charge", "Battery charging power"), ("battery_charge",)),
    (power("battery_discharge", "Battery discharging power"), ("battery_discharge",)),
    (
        SensorEntityDescription(
            key="battery_soc",
            name="Battery state of charge",
            device_class=SensorDeviceClass.BATTERY,
            native_unit_of_measurement="%",
            suggested_display_precision=1,
        ),
        ("battery_soc",),
    ),
    (energy("battery_energy", "Estimated stored energy"), ("battery_soc",)),
    (energy("battery_capacity", "Configured battery capacity"), ()),
)


@dataclass(frozen=True)
class SiteMember:
    controller: EntityController
    sensors: Mapping[str, ModbusSensor]

    def pv_keys(self) -> tuple[str, ...]:
        """Match individual MPPT measurements only, never the derived PV total."""
        return tuple(key for key in self.sensors if re.fullmatch(r"pv[1-9][0-9]*_power", key))


class _Watch(ModbusControllerEntity):
    """Observe completed polls without adding registers or depending on entity names."""

    def __init__(self, owner: "SiteSensor", member: SiteMember, keys: tuple[str, ...]) -> None:
        self.owner = owner
        self.controller = member.controller
        self.sources = [member.sensors[key] for key in keys]
        self.timeout: TimerHandle | None = None
        self.ready = False
        self.active = True
        self.day: date | None = None

    @property
    def addresses(self) -> list[int]:
        return []

    def update_callback(self, changed_addresses: set[int]) -> None:
        # H3 PV sensors switch subscriptions after the manager probe.
        required = {address for source in self.sources for address in source.addresses}
        if required and required <= changed_addresses:
            # Let all sensors finish processing this poll before reading native values.
            self.owner.hass.loop.call_soon(self._sample)

    def _sample(self) -> None:
        if not self.active:
            return
        if self.timeout:
            self.timeout.cancel()
        self.timeout = self.owner.hass.loop.call_later(3 * self.controller.inverter_details[POLL_RATE], self._expire)
        self.day = dt_util.now().date()
        self.ready = True
        self.owner.refresh()

    def _expire(self) -> None:
        self.ready = False
        self.owner.refresh()

    def is_connected_changed_callback(self) -> None:
        if not self.controller.is_connected:
            self._expire()

    def close(self) -> None:
        self.active = False
        if self.timeout:
            self.timeout.cancel()
        self.controller.remove_modbus_entity(self)


class SiteSensor(SensorEntity):
    """Use the native measurements of a selected pair, independent of display units."""

    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(
        self,
        entry_id: str,
        description: SensorEntityDescription,
        members: Mapping[str, SiteMember],
        capacities: Mapping[str, float],
        keys: Mapping[str, tuple[str, ...]],
    ) -> None:
        self.entity_description = description
        self._attr_unique_id = f"site:{entry_id}:{description.key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, f"site:{entry_id}")}, name="FoxESS Parallel System")
        self._capacity = fsum(capacities.values())
        self._watches = [_Watch(self, members[i], inputs) for i, inputs in keys.items() if inputs]
        self._sources = tuple(
            SiteSource(f"{identifier}:{key}", capacities[identifier])
            for identifier, inputs in keys.items()
            for key in inputs
        )
        self._attr_available = not self._watches
        self._attr_native_value = self._capacity if not self._watches else None

    async def async_update(self) -> None:
        """Read the contributing inverters together on a manual refresh."""
        await asyncio.gather(*(watch.controller.async_request_refresh() for watch in self._watches))

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        for watch in self._watches:
            watch.controller.register_modbus_entity(watch)

    async def async_will_remove_from_hass(self) -> None:
        for watch in self._watches:
            watch.close()
        await super().async_will_remove_from_hass()

    @callback
    def refresh(self) -> None:
        values = []
        today = dt_util.now().date() if self.entity_description.key.endswith("_today") else None
        for watch in self._watches:
            if today is not None and watch.day != today:
                break
            if not watch.ready or not watch.controller.is_connected:
                break
            for source in watch.sources:
                reading = source.native_value
                if source.available and isinstance(reading, (int, float)):
                    values.append(float(reading))
        key = self.entity_description.key
        value = site_value(self._sources, values, soc=key in {"battery_soc", "battery_energy"})
        if value is not None and key == "battery_energy":
            value = value * self._capacity / 100
        self._attr_available = value is not None
        self._attr_native_value = value
        self.async_write_ha_state()


def site_sensors(entry_id: str, options: Mapping[str, Any], members: Mapping[str, SiteMember]) -> list[SiteSensor]:
    """Fail closed if a participant or the meter assignment has changed."""
    capacities = options.get("capacities", {})
    if len(members) != 2 or set(capacities) != set(members) or options.get("master") not in members:
        return []
    endpoints = set()
    for identifier, member in members.items():
        details = member.controller.inverter_details
        if details[INVERTER_BASE] not in PARALLEL_MODELS or bool(details.get(H3_METER)) != (
            identifier == options["master"]
        ):
            return []
        if not isfinite(capacities[identifier]) or capacities[identifier] < 0:
            return []
        endpoints.add((details["host"], details["modbus_slave"]))
    if len(endpoints) != 2:
        return []
    batteries = {key: member for key, member in members.items() if capacities[key] > 0}
    sensors = []
    for description, keys in SITE_METRICS:
        participants = batteries if description.key.startswith("battery_") else members
        inputs = {
            identifier: member.pv_keys() if description.key == "pv_power" else keys
            for identifier, member in participants.items()
        }
        if description.key == "pv_power" and not all(inputs.values()):
            continue
        if participants and all(set(inputs[i]) <= member.sensors.keys() for i, member in participants.items()):
            sensors.append(SiteSensor(entry_id, description, participants, capacities, inputs))
    return sensors
