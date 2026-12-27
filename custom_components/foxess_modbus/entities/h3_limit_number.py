"""Optional H3 Classic controls based on partxxx's tests in upstream PR 1281."""

import asyncio

from homeassistant.components.number import NumberMode
from homeassistant.const import EntityCategory
from homeassistant.exceptions import HomeAssistantError

from ..common.types import Inv
from ..common.types import InverterModel
from ..common.types import RegisterType
from ..const import H3_METER
from ..const import INVERTER_BASE
from ..inverter_profiles import inverter_connection_type_profile_from_config
from ..modbus_controller import ModbusController
from .h3_limits import LIMITS
from .h3_load_sensor import _MANAGER
from .h3_load_sensor import _MANAGER_197
from .modbus_number import ModbusNumber
from .modbus_number import ModbusNumberDescription


def limit_controls(controller: ModbusController) -> list["H3LimitNumber"]:
    details = controller.inverter_details
    if details.get(INVERTER_BASE) != InverterModel.H3 or not details.get(H3_METER):
        return []
    profile = inverter_connection_type_profile_from_config(details)
    if profile.get_inv(controller) != Inv.H3_180 or profile.register_type != RegisterType.HOLDING:
        return []
    lock = asyncio.Lock()
    return [H3LimitNumber(controller, lock, key, name, addresses) for key, name, addresses in LIMITS]


class H3LimitNumber(ModbusNumber):
    """Subscribe only after the manager probe confirms the register map."""

    def __init__(
        self, controller: ModbusController, lock: asyncio.Lock, key: str, name: str, addresses: list[int]
    ) -> None:
        self._device = controller
        self._lock = lock
        self._target = addresses
        power = len(addresses) == 2
        self._minimum, self._maximum = (0, 60000) if power else (10, 100)
        if key in ("export_power_limit", "export_peak_limit"):
            name = f"{name} (experimental)"
        description = ModbusNumberDescription(
            key=key,
            name=f"Set {name}",
            addresses=[],
            mode=NumberMode.BOX,
            native_unit_of_measurement="W" if power else "%",
            native_min_value=self._minimum,
            native_max_value=self._maximum,
            native_step=1,
            entity_category=EntityCategory.CONFIG,
            entity_registry_enabled_default=False,
        )
        super().__init__(controller, description, self._selected())

    def _selected(self) -> list[int]:
        return self._target if self._device.read(_MANAGER, signed=False) == _MANAGER_197 else []

    def update_callback(self, changed_addresses: set[int]) -> None:
        if _MANAGER in changed_addresses and self._addresses != (selected := self._selected()):
            self._device.remove_modbus_entity(self)
            self._addresses = selected
            self._device.register_modbus_entity(self)
            self.schedule_update_ha_state()
        elif self._addresses:
            super().update_callback(changed_addresses)

    @property
    def native_value(self) -> float | None:
        value = super().native_value if self._addresses else None
        return value if value is not None and self._minimum <= value <= self._maximum else None

    @property
    def available(self) -> bool:
        return super().available and self.native_value is not None

    async def async_set_native_value(self, value: float) -> None:
        if not self._minimum <= value <= self._maximum or not float(value).is_integer():
            raise HomeAssistantError("Expected a whole number within the configured range")
        async with self._lock:
            self._check_ready()
            start = self._target[-1]
            if start in (46616, 46504):
                # The companion entity may be disabled. Read its setting directly.
                other = 46504 if start == 46616 else 46616
                words = await self._device.read_registers(other, 2, RegisterType.HOLDING)
                if len(words) != 2 or words[0] != 0 or not 0 <= words[1] <= 60000:
                    raise HomeAssistantError("Invalid companion export limit")
                export, peak = (value, words[1]) if start == 46616 else (words[1], value)
                if peak > export:
                    raise HomeAssistantError("Export peak limit cannot exceed export power limit")
                self._check_ready()
            # All supported limits fit in the low word. FC16 sends the high word first.
            words = [int(value)] if len(self._target) == 1 else [0, int(value)]
            await self._device.write_verified_limit(
                start, words, str(self.entity_description.name), "%" if len(words) == 1 else "W"
            )

    def _check_ready(self) -> None:
        if not self._device.inverter_details.get(H3_METER) or not self._selected() or not self.available:
            raise HomeAssistantError("H3 limit control is unavailable")
