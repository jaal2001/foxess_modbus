"""Cross-check only cached register values. Never subscribe to extra addresses."""

from ..common.entity_controller import EntityController
from ..common.types import InverterModel
from ..const import INVERTER_BASE

# SoC -> pack voltage, highest and lowest cell voltage. Keep separate BMS banks isolated.
_PACKS = {
    11036: (11034, 11045, 11046),
    31038: (31034, 31134, 31135),
    37612: (37609, 37619, 37620),
    38310: (38307, 38317, 38318),
}
_LIMITS = {"min_soc", "max_soc", "min_soc_on_grid"}


def valid_limit(controller: EntityController, key: str, address: int, value: float) -> bool:
    """The unified map specifies 10..100. Retain the legacy range on other profiles."""
    if key not in _LIMITS:
        return True
    if address in (46609, 46610, 46611) or (
        controller.inverter_details.get(INVERTER_BASE) == InverterModel.H3
        and controller.read(30018, signed=False) == 0x0197
    ):
        return 10 <= value <= 100
    # A legacy minimum can be zero, but all three limits at zero is suspect.
    return value != 0 or any(controller.read(a, signed=False) != 0 for a in (41009, 41010, 41011))


def valid_soc(controller: EntityController, address: int, value: float) -> bool:
    """Allow real empty packs. Reject a zero corroborated by invalid voltage telemetry."""
    if value != 0:
        return True
    if address == 31024:
        # H1 G2 and recent KH use the newer BMS map alongside legacy SoC.
        if controller.inverter_details.get(INVERTER_BASE) not in (
            InverterModel.H1_G2,
            InverterModel.AC1_G2,
            InverterModel.KH,
        ):
            return True
        address = 37612
    if address not in _PACKS:
        return True
    voltage, high, low = _PACKS[address]
    pack = controller.read(voltage, signed=False)
    if pack is not None:
        return pack != 0
    return controller.read(high, signed=False) != 0 or controller.read(low, signed=False) != 0
