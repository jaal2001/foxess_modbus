"""Local protection for hardware lifetime and daily battery energy counters."""

from dataclasses import dataclass
from math import isfinite
from typing import Any

from homeassistant.components.sensor import SensorExtraStoredData
from homeassistant.exceptions import HomeAssistantError

from .daily_counter import suppress_daily_sample

BATTERY_COUNTERS = frozenset(
    {"battery_charge_total", "battery_discharge_total", "battery_charge_today", "battery_discharge_today"}
)


@dataclass
class CounterData(SensorExtraStoredData):
    reference_time: float | None
    blocked_at: float | None
    day: str
    revision: str
    rejected: float | None

    def as_dict(self) -> dict[str, Any]:
        return {
            **super().as_dict(),
            "reference_time": self.reference_time,
            "blocked_at": self.blocked_at,
            "day": self.day,
            "revision": self.revision,
            "rejected": self.rejected,
        }


@dataclass
class BatteryCounter:
    daily: bool
    reference: float | None = None
    reference_time: float | None = None
    blocked_at: float | None = None
    raw: float | None = None
    offset: float = 0
    day: str = ""
    revision: str = ""
    rejected: float | None = None

    def restore(self, state: dict[str, Any], correction: dict[str, Any]) -> None:
        self.offset = correction.get("offset", 0)
        self.revision = correction.get("revision", "")
        if self.revision != state.get("revision", ""):
            state = correction
        self.day = state.get("day", "")
        if self.daily and self.day != correction.get("day"):
            self.offset = 0
        self.rejected = state.get("rejected")
        self.reference = state.get("native_value")
        self.reference_time = state.get("reference_time")
        self.blocked_at = state.get("blocked_at")

    def read(self, raw: float | None, now: float, day: str, watts: int) -> float | None:
        if raw is None:
            self.raw = None
            return None
        self.raw = raw = round(raw, 6)
        # Do not let a transient zero reset the jump baseline or enable a correction.
        if self.daily and suppress_daily_sample(raw, day, self.reference, self.day):
            self.raw = None
            return None
        if self.daily and self.day != day:
            # Some inverters report yesterday's last sample briefly after midnight.
            prior = self.rejected if self.rejected is not None else self.reference
            if (self.offset or self.blocked_at is not None) and prior is not None and raw >= prior and raw > 0:
                return None
            self.offset = 0
            self.reference = self.reference_time = self.blocked_at = None
        self.day = day
        if self.reference is not None and not self.daily and raw < self.reference:
            # A permanent reset cannot be distinguished from a bad sample automatically.
            if self.blocked_at is None:
                self.blocked_at = now
                self.rejected = raw
            return None
        if self.reference is not None and self.reference_time is not None:
            # Keep the original deadline during an incident. Waiting must never validate a persistent jump.
            elapsed = max(0.0, (self.blocked_at if self.blocked_at is not None else now) - self.reference_time)
            allowance = 1.0 + 2 * max(watts, 10000) * elapsed / 3600000
            if raw - self.reference > allowance or raw < self.offset or (self.offset and raw < self.reference):
                if self.blocked_at is None:
                    self.blocked_at = now
                    self.rejected = raw
                return None
        if raw < self.offset:
            self.blocked_at = now
            return None
        self.rejected = None
        self.reference, self.reference_time, self.blocked_at = raw, now, None
        return round(raw - self.offset, 6)

    def decision(self, offset: float, now: float, day: str, revision: str) -> dict[str, Any]:
        if self.raw is None or (self.daily and day != self.day):
            raise HomeAssistantError("Wait for a current energy counter reading")
        if self.blocked_at is None and not self.offset:
            raise HomeAssistantError("No blocked jump or active correction for this counter")
        if not isfinite(offset) or not 0 <= offset <= self.raw:
            raise HomeAssistantError("The offset must be between zero and the raw reading")
        return {
            "offset": offset,
            "revision": revision,
            "day": self.day,
            "native_value": self.raw,
            "reference_time": now,
        }
