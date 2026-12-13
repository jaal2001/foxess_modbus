"""Exercise the isolated preview without creating any actual site entities."""

from math import inf
from math import nan
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant

from custom_components.foxess_modbus.entities.site_sensor import SITE_METRICS
from custom_components.foxess_modbus.entities.site_sensor import SiteSensor
from custom_components.foxess_modbus.entities.site_sensor import SiteSource
from custom_components.foxess_modbus.entities.site_sensor import site_value

FIRST = SiteSource("sensor.first", 8.64)
SECOND = SiteSource("sensor.second", 17.28)


def test_weighted_soc() -> None:
    assert site_value((FIRST,), [8], soc=True) == pytest.approx(8)
    assert site_value((FIRST, SECOND), [80, 20], soc=True) == pytest.approx(40)
    assert site_value((FIRST, SECOND), [0, 0], soc=True) == 0
    assert site_value((FIRST, SECOND), [80], soc=True) is None
    assert site_value((SiteSource("sensor.no_capacity"),), [10], soc=True) is None


@pytest.mark.parametrize("bad", [-1, 101, inf, nan])
def test_bad_soc(bad: float) -> None:
    assert site_value((FIRST,), [bad], soc=True) is None


def test_independent_inputs_only() -> None:
    assert site_value((FIRST, SECOND), [0.5, 0.3], soc=False) == pytest.approx(0.8)
    assert site_value((FIRST, FIRST), [1, 1], soc=False) is None
    assert site_value((FIRST, SECOND), [1], soc=False) is None
    assert site_value((FIRST,), [nan], soc=False) is None
    assert site_value((), [], soc=False) is None


async def test_partial_power_unavailable(hass: HomeAssistant) -> None:
    sensor = SiteSensor("entry", SITE_METRICS[0], (FIRST, SECOND))
    sensor.hass = hass
    attrs = {"unit_of_measurement": "kW"}
    hass.states.async_set(FIRST.entity_id, "0", attrs)
    hass.states.async_set(SECOND.entity_id, "0.5", attrs)
    await sensor.async_added_to_hass()
    assert sensor.available and sensor.native_value == 0.5
    with patch.object(SiteSensor, "async_write_ha_state"):
        hass.states.async_set(SECOND.entity_id, "unavailable", attrs)
        await hass.async_block_till_done()
        assert not sensor.available and sensor.native_value is None
        hass.states.async_set(SECOND.entity_id, "5", {"unit_of_measurement": "W"})
        await hass.async_block_till_done()
        assert not sensor.available
        hass.states.async_set(SECOND.entity_id, "0", attrs)
        await hass.async_block_till_done()
        assert sensor.available and sensor.native_value == 0
    await sensor.async_will_remove_from_hass()
