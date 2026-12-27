"""H3 Classic state codes and unknown values."""

from unittest.mock import MagicMock

import pytest

from custom_components.foxess_modbus.entities.modbus_inverter_state_sensor import h3_inverter_state


@pytest.mark.parametrize(
    ("code", "label"),
    [
        (0, "Waiting"),
        (1, "Self Check"),
        (2, "On Grid"),
        (3, "EPS"),
        (4, "Fault"),
        (5, "Fault"),
        (6, None),
        (7, None),
        (8, "Idle"),
        (65535, None),
        (None, None),
    ],
)
def test_h3_state(code: int | None, label: str | None) -> None:
    controller = MagicMock(inverter_details={"entity_id_prefix": "h3_8", "unique_id_prefix": "H3 8"})
    controller.read.return_value = code
    state = h3_inverter_state(controller)
    assert state.entity_id == "sensor.h3_8_inverter_state"
    assert state.addresses == [31041]
    assert state.native_value == label
    assert state.options == ["Waiting", "Self Check", "On Grid", "EPS", "Fault", "Idle"]
    controller.read.assert_called_once_with(31041, signed=False)
