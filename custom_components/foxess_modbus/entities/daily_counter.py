"""Local calendar rules for register-backed daily energy counters."""

from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import SensorExtraStoredData

DAILY_ENERGY_KEYS = frozenset(
    {
        "solar_energy_today",
        "total_yield_today",
        "battery_charge_today",
        "battery_discharge_today",
        "feed_in_energy_today",
        "grid_consumption_energy_today",
        "input_energy_today",
        "load_energy_today",
    }
)


@dataclass
class DailyCounterData(SensorExtraStoredData):
    day: str

    def as_dict(self) -> dict[str, Any]:
        return {**super().as_dict(), "day": self.day}


def suppress_daily_sample(value: float, day: str, previous: float | None, previous_day: str) -> bool:
    """Keep yesterday's unchanged positive value pending until the first distinct reading."""
    if previous is None or previous <= 0 or not previous_day:
        return False
    if day == previous_day:
        return value == 0
    return value == previous
