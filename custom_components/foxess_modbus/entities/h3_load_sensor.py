"""Opt-in H3 meter mapping based on nathanmarlor/foxess_modbus#1261 by nitramf."""

from dataclasses import dataclass

from homeassistant.helpers.entity import Entity

from ..common.entity_controller import EntityController
from ..common.entity_controller import ModbusControllerEntity
from ..common.types import Inv
from ..common.types import InverterModel
from ..common.types import RegisterPollType
from ..common.types import RegisterType
from ..const import H3_METER
from ..const import INVERTER_BASE
from ..const import ROUND_SENSOR_VALUES
from .entity_factory import ENTITY_DESCRIPTION_KWARGS
from .modbus_sensor import ModbusSensor
from .modbus_sensor import ModbusSensorDescription

_MANAGER = 30018
_MANAGER_197 = 0x0197


class ManagerProbe(ModbusControllerEntity):
    """Keep the connection-time register enabled even if the version sensor is disabled."""

    @property
    def addresses(self) -> list[int]:
        return [_MANAGER]

    @property
    def register_poll_type(self) -> RegisterPollType:
        return RegisterPollType.ON_CONNECTION

    def update_callback(self, changed_addresses: set[int]) -> None:
        pass

    def is_connected_changed_callback(self) -> None:
        pass


@dataclass(kw_only=True, **ENTITY_DESCRIPTION_KWARGS)
class LoadPowerDescription(ModbusSensorDescription):  # type: ignore[misc]
    h3_meter_address: int

    def create_entity_if_supported(
        self, controller: EntityController, inverter_model: Inv, register_type: RegisterType
    ) -> Entity | None:
        details = controller.inverter_details
        if (
            inverter_model != Inv.H3_180
            or register_type != RegisterType.HOLDING
            or details.get(INVERTER_BASE) != InverterModel.H3
            or not details.get(H3_METER)
        ):
            return super().create_entity_if_supported(controller, inverter_model, register_type)

        legacy = self._addresses_for_inverter_model(self.addresses, inverter_model, register_type)
        return H3LoadSensor(controller, self, legacy or [])


class H3Manager197Sensor(ModbusSensor):
    """Keep the same entity, switching register subscriptions only on firmware changes."""

    def __init__(
        self, controller: EntityController, description: ModbusSensorDescription, legacy: list[int], modern: list[int]
    ) -> None:
        rounding = description.round_to if controller.inverter_details.get(ROUND_SENSOR_VALUES) else None
        super().__init__(controller, description, legacy, rounding)
        self._legacy = legacy
        self._modern = modern
        if controller.read(_MANAGER, signed=False) == _MANAGER_197:
            self._addresses = self._modern

    @property
    def available(self) -> bool:
        return bool(self._addresses) and super().available

    def update_callback(self, changed_addresses: set[int]) -> None:
        if _MANAGER in changed_addresses:
            firmware = self._controller.read(_MANAGER, signed=False)
            selected = self._modern if firmware == _MANAGER_197 else self._legacy
            if selected != self._addresses:
                self._controller.remove_modbus_entity(self)
                self._addresses = selected
                self._controller.register_modbus_entity(self)
                # The new subscription will be filled on the next poll.
                self._attr_native_value = None
                if self._moving_average_filter is not None:
                    self._moving_average_filter.clear()
                self.schedule_update_ha_state()
                return
        if self._addresses:
            super().update_callback(changed_addresses)


class H3LoadSensor(H3Manager197Sensor):
    """The controller expects the low word first, at the higher address."""

    def __init__(self, controller: EntityController, description: LoadPowerDescription, legacy: list[int]) -> None:
        high = description.h3_meter_address
        super().__init__(controller, description, legacy, [high + 1, high])
