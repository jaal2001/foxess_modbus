"""Read-only site sensor preview. No automatic discovery or setup."""

from dataclasses import dataclass
from math import fsum
from math import isfinite

from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.components.sensor import SensorEntity
from homeassistant.components.sensor import SensorEntityDescription
from homeassistant.components.sensor import SensorStateClass
from homeassistant.core import Event
from homeassistant.core import callback
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.event import EventStateChangedData
from homeassistant.helpers.event import async_track_state_change_event

from ..const import DOMAIN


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


def power(key: str, name: str) -> SensorEntityDescription:
    return SensorEntityDescription(
        key=key,
        name=name,
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement="kW",
        state_class=SensorStateClass.MEASUREMENT,
    )


SITE_METRICS = (
    power("pv_power", "Solar power"),
    power("inverter_power", "Inverter AC power"),
    power("battery_charge", "Battery charging power"),
    power("battery_discharge", "Battery discharging power"),
    SensorEntityDescription(
        key="battery_soc",
        name="Battery state of charge",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement="%",
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorEntityDescription(
        key="solar_energy_today",
        name="Solar energy today",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement="kWh",
    ),
    SensorEntityDescription(
        key="solar_energy_total",
        name="Lifetime solar energy",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement="kWh",
    ),
)


class SiteSensor(SensorEntity):
    """Observe an explicit set of source entities without polling Modbus."""

    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, entry_id: str, description: SensorEntityDescription, sources: tuple[SiteSource, ...]) -> None:
        self.entity_description = description
        self._sources = sources
        self._attr_unique_id = f"site:{entry_id}:{description.key}"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, f"site:{entry_id}")}, name="FoxESS Site")
        self._attr_available = False

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(
            async_track_state_change_event(self.hass, [s.entity_id for s in self._sources], self._changed)
        )
        self._refresh()

    @callback
    def _changed(self, _event: Event[EventStateChangedData]) -> None:
        self._refresh()
        self.async_write_ha_state()

    def _refresh(self) -> None:
        values = []
        for source in self._sources:
            state = self.hass.states.get(source.entity_id)
            if state is None or state.attributes.get("unit_of_measurement") != self.native_unit_of_measurement:
                break
            try:
                values.append(float(state.state))
            except ValueError:
                break
        value = site_value(self._sources, values, soc=self.entity_description.key == "battery_soc")
        self._attr_available = value is not None
        self._attr_native_value = value
