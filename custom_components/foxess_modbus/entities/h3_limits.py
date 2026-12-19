"""Read-only settings for H3 Classic Manager 1.97, based on partxxx's H3 register tests."""

from collections.abc import Callable

from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.const import EntityCategory

from ..common.entity_controller import EntityController
from .h3_load_sensor import H3Manager197Sensor
from .modbus_sensor import ModbusSensorDescription
from .validation import Range


def _window(words: list[int]) -> str | None:
    h1, m1, h2, m2 = words
    if max(h1, h2) > 23 or max(m1, m2) > 59:
        return None
    return f"{h1:02}:{m1:02}-{h2:02}:{m2:02}"


def _group(words: list[int]) -> str | None:
    enabled, start, end, mode, soc, target, power = words
    if enabled == 0:
        return "Disabled"
    window = _window([*divmod(start, 256), *divmod(end, 256)])
    maximum, minimum = divmod(soc, 256)
    if enabled != 1 or window is None or max(maximum, minimum, target) > 100:
        return None
    return f"{window}, mode {mode}, max/min {maximum}/{minimum}%, target {target}%, {power} W"


class _ScheduleSensor(H3Manager197Sensor):
    """Decode a local schedule only after every word has been read."""

    def __init__(
        self,
        controller: EntityController,
        key: str,
        name: str,
        start: int,
        count: int,
        decode: Callable[[list[int]], str | None],
    ) -> None:
        self._decode = decode
        description = ModbusSensorDescription(
            key=key,
            name=name,
            addresses=[],
            entity_category=EntityCategory.DIAGNOSTIC,
            entity_registry_enabled_default=False,
        )
        super().__init__(controller, description, [], list(range(start, start + count)))

    def _address_updated(self) -> None:
        words = []
        for address in self.addresses:
            value = self._controller.read(address, signed=False)
            if value is None:
                break
            words.append(value)
        result = self._decode(words) if len(words) == len(self.addresses) else None
        if result != self._attr_native_value:
            self._attr_native_value = result
            self.schedule_update_ha_state()


def h3_limits(controller: EntityController) -> list[H3Manager197Sensor]:
    """Never infer whether a limit is active from its stored value."""
    result = []
    for key, name, addresses in (
        ("export_power_limit", "Export Power Limit", [46617, 46616]),
        ("import_power_limit", "Import Power Limit", [46502, 46501]),
        ("peak_shaving_threshold_soc", "Peak Shaving Threshold SoC", [46503]),
        ("export_peak_limit", "Export Peak Limit", [46505, 46504]),
    ):
        power = len(addresses) == 2
        description = ModbusSensorDescription(
            key=key,
            name=name,
            addresses=[],
            native_unit_of_measurement="W" if power else "%",
            device_class=SensorDeviceClass.POWER if power else SensorDeviceClass.BATTERY,
            entity_category=EntityCategory.DIAGNOSTIC,
            entity_registry_enabled_default=False,
            signed=power,
            validate=[Range(0, 100000 if power else 100)],
        )
        result.append(H3Manager197Sensor(controller, description, [], addresses))
    result.extend(
        [
            _ScheduleSensor(
                controller,
                "charge_in_low_import",
                "Charge In Low Import",
                46506,
                1,
                lambda v: {0: "No Mode", 1: "NC Mode", 2: "Timing Mode"}.get(v[0]),
            ),
            _ScheduleSensor(
                controller, "time_mode", "Time Mode", 48000, 1, lambda v: {0: "Disabled", 1: "Enabled"}.get(v[0])
            ),
        ]
    )
    for index in (1, 2):
        result.extend(
            [
                _ScheduleSensor(
                    controller,
                    f"low_import_window_{index}",
                    f"Low Import Window {index}",
                    46507 + 4 * (index - 1),
                    4,
                    _window,
                ),
                _ScheduleSensor(
                    controller, f"time_group_{index}", f"Time Group {index}", 48000 + 10 * index, 7, _group
                ),
            ]
        )
    return result
