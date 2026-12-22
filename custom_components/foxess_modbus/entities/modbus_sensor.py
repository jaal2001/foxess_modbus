"""Sensor"""

import logging
from collections import deque
from dataclasses import dataclass
from dataclasses import field
from datetime import date
from datetime import datetime
from decimal import Decimal
from typing import Any
from typing import Callable
from typing import cast
from uuid import uuid4

from homeassistant.components.sensor import RestoreSensor
from homeassistant.components.sensor import SensorEntity
from homeassistant.components.sensor import SensorEntityDescription
from homeassistant.components.sensor import SensorExtraStoredData
from homeassistant.const import Platform
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import StateType
from homeassistant.util import dt as dt_util

from ..common.entity_controller import EntityController
from ..common.types import Inv
from ..common.types import RegisterType
from ..const import ROUND_SENSOR_VALUES
from .base_validator import BaseValidator
from .battery_counter import BATTERY_COUNTERS
from .battery_counter import BatteryCounter
from .battery_counter import CounterData
from .daily_counter import DAILY_ENERGY_KEYS
from .daily_counter import DailyCounterData
from .daily_counter import suppress_daily_sample
from .entity_factory import ENTITY_DESCRIPTION_KWARGS
from .entity_factory import EntityFactory
from .inverter_model_spec import ModbusAddressesSpec
from .modbus_entity_mixin import ModbusEntityMixin

_LOGGER = logging.getLogger(__name__)


# Only hardware lifetime energy registers. Daily counters and remaining battery energy may legitimately reach zero.
LIFETIME_ENERGY_KEYS = frozenset(
    {
        "solar_energy_total",
        "total_yield_total",
        "battery_charge_total",
        "battery_discharge_total",
        "feed_in_energy_total",
        "grid_consumption_energy_total",
        "input_energy_total",
        "load_power_total",
        "bms_watthours_total",
    }
)


@dataclass(kw_only=True, **ENTITY_DESCRIPTION_KWARGS)
class ModbusSensorDescription(SensorEntityDescription, EntityFactory):  # type: ignore[misc]
    """Custom sensor description"""

    addresses: list[ModbusAddressesSpec]
    scale: float | None = None
    round_to: float | None = None
    post_process: Callable[[float], float] | None = None
    validate: list[BaseValidator] = field(default_factory=list)
    signed: bool = True

    @property
    def entity_type(self) -> type[Entity]:
        return SensorEntity

    def create_entity_if_supported(
        self,
        controller: EntityController,
        inverter_model: Inv,
        register_type: RegisterType,
    ) -> Entity | None:
        addresses = self._addresses_for_inverter_model(self.addresses, inverter_model, register_type)
        round_to = self.round_to if controller.inverter_details.get(ROUND_SENSOR_VALUES, False) else None
        if self.key in BATTERY_COUNTERS and addresses is not None:
            return BatteryEnergySensor(controller, self, addresses, round_to)
        if self.key in DAILY_ENERGY_KEYS and addresses is not None:
            return DailyEnergySensor(controller, self, addresses, round_to)
        sensor_type = LifetimeEnergySensor if self.key in LIFETIME_ENERGY_KEYS else ModbusSensor
        return sensor_type(controller, self, addresses, round_to) if addresses is not None else None

    def serialize(self, inverter_model: Inv, register_type: RegisterType) -> dict[str, Any] | None:
        addresses = self._addresses_for_inverter_model(self.addresses, inverter_model, register_type)
        if addresses is None:
            return None

        return {
            "type": "sensor",
            "key": self.key,
            "name": self.name,
            "addresses": addresses,
            "scale": self.scale,
            "signed": self.signed,
        }


class ModbusSensor(ModbusEntityMixin, SensorEntity):
    """Sensor class."""

    def __init__(
        self,
        controller: EntityController,
        entity_description: ModbusSensorDescription,
        # Array of registers which this value is split over, from lower-order bits to higher-order bits
        # (usually high address, low address)
        addresses: list[int],
        round_to: float | None,
    ) -> None:
        """Initialize the sensor."""

        self._controller = controller
        self.entity_description = entity_description
        self._addresses = addresses
        self._round_to = round_to
        self._moving_average_filter: deque[float] | None = deque(maxlen=6) if round_to is not None else None
        self.entity_id = self._get_entity_id(Platform.SENSOR)

    def _calculate_native_value(self) -> int | float | None:
        return self.read_validated_value()

    def read_validated_value(self) -> int | float | None:
        """Return the scaled register reading before applying any counter corrections."""
        entity_description = cast(ModbusSensorDescription, self.entity_description)
        original = self._controller.read(self._addresses, signed=entity_description.signed)

        if original is None:
            return None

        value: float | int = original

        if entity_description.scale is not None:
            value = value * entity_description.scale
        if entity_description.post_process is not None:
            value = entity_description.post_process(float(value))
        if not self._validate(entity_description.validate, value, original):
            return None

        return value

    def _round_native_value(self, value: StateType | date | datetime | Decimal) -> Any:
        def nearest_multiple(value: float, round_to: float) -> float:
            return round_to * round(value / round_to)

        # The aim here is to reduce the amount of data send to HA's database:
        # - Filter out small amounts of noise
        # - Still respond quickly if the value changes by a large amount
        # - Avoid sitting close, but not quite on, the actual value for an extended period
        # - If the value ramps slowly from one point to another, break this into a series of larger steps
        #
        # To do this, we combine snapping rounding with a moving average filter.
        # With snapping rounding, we maintain a bit of hysteresis. If we round to the nearest 20, then we'll only
        # change value once we get more than 20 away from the previous value, whereupon we'll round to the nearest 20.
        # For example, if the previous value is 100, values from 80-120 will all round to 100. Once we get above 120,
        # we'll round to the nearest 20 (e.g. 120-129 will round to 120, 130-149 will round to 140).
        #
        # When we receive a new value, we add it to the moving average. If the output of the moving average is more than
        # round_to from the last value, we flush the filter and set the current value to the new value, rounded to
        # round_to. Flushing the filter means that we don't slowly ramp to a new value, which will create even more
        # data points: the opposite of what we're trying to achieve!

        if self._round_to is not None:
            assert self._moving_average_filter is not None
            assert self._moving_average_filter.maxlen is not None

            if value is None or not isinstance(value, float):
                self._moving_average_filter.clear()
            else:
                self._moving_average_filter.append(value)
                # If it's empty, fill it
                while len(self._moving_average_filter) < self._moving_average_filter.maxlen:
                    self._moving_average_filter.append(value)
                average_value = sum(self._moving_average_filter) / len(self._moving_average_filter)

                if self._attr_native_value is None or not isinstance(self._attr_native_value, float):
                    value = nearest_multiple(value, self._round_to)
                else:
                    if abs(self._attr_native_value - average_value) >= self._round_to:
                        value = nearest_multiple(value, self._round_to)
                        for _ in range(self._moving_average_filter.maxlen):
                            self._moving_average_filter.append(value)
                    else:
                        value = self._attr_native_value

        return value

    def update_callback(self, changed_addresses: set[int]) -> None:
        # If we're using rounding and a filter, we need to respond to every update, even if the register hasn't changed
        if self._round_to is None:
            super().update_callback(changed_addresses)
        else:
            self._address_updated()

    def _address_updated(self) -> None:
        new_value = self._round_native_value(self._calculate_native_value())
        if new_value != self._attr_native_value:
            self._attr_native_value = new_value
            super()._address_updated()

    @property
    def addresses(self) -> list[int]:
        return self._addresses


class DailyEnergySensor(ModbusSensor, RestoreSensor):
    """Preserve the accepted local date through missing values and restarts."""

    _day = ""
    _reference: float | None = None
    rejected_zero_samples = 0

    async def async_added_to_hass(self) -> None:
        previous = await self.async_get_last_extra_data()
        if previous is not None:
            state = previous.as_dict()
            value = state.get("native_value")
            if state.get("native_unit_of_measurement") == self.native_unit_of_measurement and isinstance(
                value, (int, float)
            ):
                self._day = state.get("day", "")
                self._reference = value
        await super().async_added_to_hass()

    @property
    def extra_restore_state_data(self) -> DailyCounterData:
        return DailyCounterData(self._reference, self.native_unit_of_measurement, self._day)

    def _calculate_native_value(self) -> int | float | None:
        value = super()._calculate_native_value()
        if value is None:
            return None
        day = dt_util.now().date().isoformat()
        if suppress_daily_sample(value, day, self._reference, self._day):
            if value == 0:
                self.rejected_zero_samples += 1
            return None
        self._day, self._reference = day, value
        return value


class LifetimeEnergySensor(ModbusSensor, RestoreSensor):
    """Treat a zero following a positive lifetime reading as missing data (#1349)."""

    _last_positive: int | float | None = None
    rejected_zero_samples: int = 0

    async def async_added_to_hass(self) -> None:
        # Seed the guard before subscribing. Never publish a restored value as a fresh sample.
        previous = await self.async_get_last_sensor_data()
        if previous is not None and previous.native_unit_of_measurement == self.native_unit_of_measurement:
            value = previous.native_value
            if isinstance(value, (int, float)) and value > 0:
                self._last_positive = value
        await super().async_added_to_hass()

    @property
    def extra_restore_state_data(self) -> SensorExtraStoredData:
        # Preserve the guard even if HA shuts down during an outage.
        return SensorExtraStoredData(self._last_positive, self.native_unit_of_measurement)

    def _calculate_native_value(self) -> int | float | None:
        value = super()._calculate_native_value()
        if value == 0 and self._last_positive is not None:
            self.rejected_zero_samples += 1
            return None
        # A reset or rollover may legitimately produce a smaller positive reading.
        if value is not None and value > 0:
            self._last_positive = value
        return value


class BatteryEnergySensor(LifetimeEnergySensor):
    """Hold implausible raw increments until recovery or an explicit local decision."""

    store: Store[dict[str, Any]] | None = None
    saving = False

    def __init__(
        self,
        controller: EntityController,
        entity_description: ModbusSensorDescription,
        addresses: list[int],
        round_to: float | None,
    ) -> None:
        super().__init__(controller, entity_description, addresses, round_to)
        self.guard = BatteryCounter(entity_description.key.endswith("_today"))

    async def async_added_to_hass(self) -> None:
        saved = await self.async_get_last_extra_data()
        state = saved.as_dict() if saved else {}
        if state.get("native_unit_of_measurement") != self.native_unit_of_measurement:
            state = {}
        correction = await self.store.async_load() if self.store else None
        self.guard.restore(state, correction or {})
        await ModbusSensor.async_added_to_hass(self)

    @property
    def extra_restore_state_data(self) -> CounterData:
        g = self.guard
        return CounterData(
            g.reference, self.native_unit_of_measurement, g.reference_time, g.blocked_at, g.day, g.revision, g.rejected
        )

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        g = self.guard
        if g.blocked_at is None and not g.offset:
            return {}
        return {
            "counter_status": "blocked" if g.blocked_at is not None else "corrected",
            "raw_kwh": g.raw,
            "reference_kwh": g.reference,
            "offset_kwh": g.offset,
        }

    def _calculate_native_value(self) -> int | float | None:
        raw = self.read_validated_value()
        g = self.guard
        if not g.daily and raw == 0 and g.reference is not None and g.reference > 0:
            self.rejected_zero_samples += 1
            g.raw = None
            return None
        now = dt_util.now()
        watts = self._controller.inverter_capacity
        result = g.read(raw, now.timestamp(), now.date().isoformat(), watts if isinstance(watts, int) else 0)
        if g.daily and raw == 0 and result is None:
            self.rejected_zero_samples += 1
        return result

    def _address_updated(self) -> None:
        old = self.extra_state_attributes
        value = self._attr_native_value
        super()._address_updated()
        if value == self._attr_native_value and old != self.extra_state_attributes:
            self.schedule_update_ha_state()

    async def async_correct(self, offset: float) -> None:
        if self.store is None or self.saving or not self.available:
            raise HomeAssistantError("Battery counter unavailable or busy")
        now = dt_util.now()
        decision = self.guard.decision(offset, now.timestamp(), now.date().isoformat(), uuid4().hex)
        self.saving = True
        try:
            await self.store.async_save(decision)
            self.guard.restore({}, decision)
            self._address_updated()
            self.schedule_update_ha_state()
        finally:
            self.saving = False
