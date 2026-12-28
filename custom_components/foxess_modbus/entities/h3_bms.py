"""Read-only battery discovery for H3 Classic. No serial numbers are requested."""

from collections.abc import Callable

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.components.binary_sensor import BinarySensorEntityDescription
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.components.sensor import SensorEntity
from homeassistant.components.sensor import SensorEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.const import Platform
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from ..common.entity_controller import EntityController
from ..common.entity_controller import ModbusControllerEntity
from .battery_validation import valid_soc
from .h3_load_sensor import _MANAGER
from .h3_load_sensor import _MANAGER_197
from .modbus_entity_mixin import ModbusEntityMixin

_STATUS = 31042
_EXTRA = [31038, 37002, 37003, 37004, 37632, 37633, 37635, 37636]
_DIAGNOSTIC = EntityCategory.DIAGNOSTIC


def positive(word: int | None) -> int | None:
    return word if word is not None and 0 < word < 65535 else None


class BatteryProbe(ModbusControllerEntity):
    """Subscribe only after the existing manager and BMS status probes agree."""

    def __init__(self, controller: EntityController) -> None:
        self.controller = controller
        self._extended = False
        self.design_kwh: float | None = None
        self._listeners: list[Callable[[], None]] = []
        controller.register_modbus_entity(self)

    @property
    def addresses(self) -> list[int]:
        return [_STATUS, *_EXTRA] if self._extended else [_STATUS]

    def read(self, address: int) -> int | None:
        return self.controller.read(address, signed=False)

    @property
    def online(self) -> bool:
        return self._extended and self.controller.is_connected and self.read(_STATUS) == 1 and self.read(37002) == 1

    def when_ready(self, callback: Callable[[], None]) -> None:
        if self.online and self.design_kwh is not None:
            callback()
        else:
            self._listeners.append(callback)

    def update_callback(self, changed_addresses: set[int]) -> None:
        if _STATUS not in changed_addresses and _MANAGER not in changed_addresses:
            return
        supported = self.read(_MANAGER) == _MANAGER_197
        # A transient zero must not erase the last confirmed capacity or remove the entities.
        extended = supported and (self._extended or self.read(_STATUS) == 1)
        if extended != self._extended:
            self.controller.remove_modbus_entity(self)
            self._extended = extended
            self.controller.register_modbus_entity(self)
            return
        if not self.online:
            return
        design = positive(self.read(37635))
        if design is not None and positive(self.read(37003)) and positive(self.read(37004)):
            self.design_kwh = design / 100
            listeners, self._listeners = self._listeners, []
            for callback in listeners:
                callback()

    def is_connected_changed_callback(self) -> None:
        pass

    @property
    def known_capacity_format(self) -> bool:
        return (self.read(37004), self.read(37003), self.read(37635)) == (85, 534, 864)

    @property
    def stored_kwh(self) -> float | None:
        # Only the observed ECS2900-2 combination. Other firmware may already report
        # SoC-adjusted energy. Never multiply an unknown battery's residual by SoC.
        if not self.online or not self.known_capacity_format:
            return None
        full = positive(self.read(37632))
        soc = self.read(31038)
        if (
            full is None
            or full > 864
            or soc is None
            or not 0 <= soc <= 100
            or not valid_soc(self.controller, 31038, soc)
        ):
            return None
        return full * soc / 10000

    def add_binary_sensor(self, add: AddEntitiesCallback) -> None:
        add([ForceChargeSensor(self)])

    def add_sensors(self, add: AddEntitiesCallback) -> None:
        descriptions = [
            SensorEntityDescription(key="bms_firmware", name="BMS Firmware", entity_category=_DIAGNOSTIC),
            SensorEntityDescription(key="bms_type", name="BMS Type Code", entity_category=_DIAGNOSTIC),
            SensorEntityDescription(
                key="bms_design_energy",
                name="Battery Design Energy",
                native_unit_of_measurement="kWh",
                device_class=SensorDeviceClass.ENERGY,
                entity_category=_DIAGNOSTIC,
            ),
            SensorEntityDescription(
                key="bms_full_charge_capacity",
                name="BMS Estimated Full Charge Capacity",
                native_unit_of_measurement="Ah",
                entity_category=_DIAGNOSTIC,
            ),
        ]
        if self.known_capacity_format:
            descriptions.append(
                SensorEntityDescription(
                    key="battery_stored_energy",
                    name="Estimated Stored Energy Before Reserve",
                    native_unit_of_measurement="kWh",
                    device_class=SensorDeviceClass.ENERGY,
                    suggested_display_precision=3,
                )
            )
        add([BatterySensor(self, description) for description in descriptions])


class _BatteryEntity(ModbusEntityMixin):
    """Share the probe's subscription. Keep the registry intact across temporary outages."""

    def __init__(self, probe: BatteryProbe) -> None:
        self.probe = probe
        self._controller = probe.controller

    @property
    def addresses(self) -> list[int]:
        return []

    @property
    def available(self) -> bool:
        return self.probe.online

    def update_callback(self, changed_addresses: set[int]) -> None:
        if _STATUS in changed_addresses or _MANAGER in changed_addresses:
            self.schedule_update_ha_state()


class BatterySensor(_BatteryEntity, SensorEntity):
    def __init__(self, probe: BatteryProbe, description: SensorEntityDescription) -> None:
        super().__init__(probe)
        self.entity_description = description
        self.entity_id = self._get_entity_id(Platform.SENSOR)

    @property
    def native_value(self) -> str | int | float | None:
        if not self.available:
            return None
        match self.entity_description.key:
            case "bms_firmware":
                version = positive(self.probe.read(37003))
                return f"{version >> 8}.{version & 255:03d}" if version is not None else None
            case "bms_type":
                return positive(self.probe.read(37004))
            case "bms_design_energy":
                return self.probe.design_kwh
            case "bms_full_charge_capacity":
                capacity = positive(self.probe.read(37633))
                return capacity / 10 if capacity is not None else None
            case "battery_stored_energy":
                return self.probe.stored_kwh
            case _:
                raise AssertionError(self.entity_description.key)


class ForceChargeSensor(_BatteryEntity, BinarySensorEntity):
    """BMS request flag, independent of inverter work mode or actual charge power."""

    def __init__(self, probe: BatteryProbe) -> None:
        super().__init__(probe)
        self.entity_description = BinarySensorEntityDescription(
            key="bms_force_charge", name="BMS Force Charge Request Flag", entity_category=_DIAGNOSTIC
        )
        self.entity_id = self._get_entity_id(Platform.BINARY_SENSOR)

    @property
    def is_on(self) -> bool | None:
        flag = self.probe.read(37636)
        return bool(flag) if self.available and flag in (0, 1) else None
