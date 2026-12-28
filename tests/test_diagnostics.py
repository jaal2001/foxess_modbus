"""The diagnostic payload must never copy arbitrary user inputs."""

from unittest.mock import MagicMock

import pytest
from homeassistant.core import HomeAssistant

from custom_components.foxess_modbus.diagnostics import async_get_config_entry_diagnostics
from custom_components.foxess_modbus.zero_diagnostics import ZeroDiagnostics


async def test_diagnostics_allowlist(hass: HomeAssistant) -> None:
    private = "private.example"
    controller = MagicMock(
        inverter_details={
            "host": private,
            "friendly_name": private,
            "inverter_base": private,
            "max_read": private,
            "poll_rate": 10,
        },
        device_disabled=False,
    )
    entry = MagicMock(
        version=7,
        pref_disable_polling=False,
        runtime_data={"controllers": [controller], "ready": True},
        options={"parallel_site": {"master": private, "disable_missing_bms": True}},
    )
    result = await async_get_config_entry_diagnostics(hass, entry)
    assert private not in str(result)
    assert "disable_missing_bms" not in result
    assert result["inverters"] == [
        {"family": "unknown", "meter": False, "disabled": False, "poll_interval_seconds": 10, "max_read": None}
    ]


async def test_verification_counter(hass: HomeAssistant) -> None:
    controller = MagicMock(inverter_details={}, device_disabled=False, limit_verification_failures=2)
    entry = MagicMock(
        version=7, pref_disable_polling=False, runtime_data={"controllers": [controller], "ready": True}, options={}
    )
    result = await async_get_config_entry_diagnostics(hass, entry)
    assert result["inverters"][0]["limit_verification_failures"] == 2


@pytest.mark.parametrize(
    ("h3", "words", "state", "bms"),
    [
        (True, [2, 1], "On Grid", "connected"),
        (True, [8, 0], "Idle", "offline_or_initial"),
        (True, [0, 0], "zero_block", "zero_block"),
        (True, [0, 2], "Waiting", "fault"),
        (True, [6, 247], "unknown", "unknown"),
        (False, [2, 1], "unknown", "unknown"),
    ],
)
def test_zero_context(h3: bool, words: list[int], state: str, bms: str) -> None:
    observer = ZeroDiagnostics(h3)
    observer.observe(
        [(31041, words), (32000, [0] * 8), (31007, [0] * 8), (100, [0]), (300, [0, None]), (400, [0, 1])], {}, "first"
    )
    report = observer.report()
    assert report["polls_with_zero_blocks"] == 1
    assert report["multiple_lifetime_rejections"] == 0
    assert report["lifetime_rejection_groups"] == {}
    blocks = report["zero_blocks"]
    assert set(blocks) == {"32000-32007", "31007-31014"} | ({"31041-31042"} if words == [0, 0] else set())
    assert blocks["32000-32007"]["first"]["during"] == {"utc": "first", "state": state, "bms": bms}
    assert blocks["32000-32007"]["by_bms"] == {bms: 1}


async def test_joint_lifetime_rejections(hass: HomeAssistant) -> None:
    observer = ZeroDiagnostics(True)
    controller = MagicMock(
        inverter_details={"inverter_base": "H3", "host": "secret.local"},
        device_disabled=False,
        zero_diagnostics=observer,
    )
    entry = MagicMock(
        version=7, pref_disable_polling=False, runtime_data={"controllers": [controller], "ready": True}, options={}
    )
    solar, yield_total, other = [
        MagicMock(entity_description=MagicMock(key=k), rejected_zero_samples=0)
        for k in ("solar_energy_total", "total_yield_total", "secret.local")
    ]
    observer.counters = [solar, yield_total, other]
    observer.observe([(31041, [2, 1])], observer.snapshot(), "before")
    for n in range(87):
        old = observer.snapshot()
        for sensor in observer.counters:
            sensor.rejected_zero_samples += 1
        observer.observe([(31041, [8, 0]), (32000, [0, 0, 1]), (32015, [0, 0])], old, str(n))
    exported = await async_get_config_entry_diagnostics(hass, entry)
    assert "secret.local" not in str(exported)
    key = "solar_energy_total+total_yield_total"
    pending = exported["inverters"][0]["zero_diagnostics"]["lifetime_rejection_groups"][key]
    assert pending["last"]["after"] is None
    observer.observe([(31041, [2, 1])], observer.snapshot(), "recovered")
    assert pending["last"]["after"] is None
    report = observer.report()
    assert report["completed_polls"] == 89
    assert report["multiple_lifetime_rejections"] == 87
    group = report["lifetime_rejection_groups"][key]
    assert group["polls"] == 87 and group["by_bms"] == {"offline_or_initial": 87}
    assert group["first"]["before"]["state"] == "On Grid"
    assert group["first"]["during"]["utc"] == "0"
    assert group["first"]["after"]["state"] == "Idle"
    assert group["last"]["during"]["utc"] == "86"
    assert group["last"]["after"] == {"utc": "recovered", "state": "On Grid", "bms": "connected"}
    assert group["last"]["zero_blocks"] == ["32015-32016"]


def test_separate_polls_and_missing_context() -> None:
    observer = ZeroDiagnostics(True)
    observer.observe([(31041, [8, 1])], {}, "initial")
    for key in ["solar_energy_total", "total_yield_total"]:
        observer.counters = [MagicMock(entity_description=MagicMock(key=key), rejected_zero_samples=1)]
        observer.observe([(32000, [0, 0, 12])], {key: 0}, "later")
    report = observer.report()
    assert report["multiple_lifetime_rejections"] == report["polls_with_zero_blocks"] == 0
    assert len(report["lifetime_rejection_groups"]) == 2
    assert report["lifetime_rejection_groups"]["solar_energy_total"]["first"]["during"]["state"] == "unknown"


def test_bounded_range_history() -> None:
    observer = ZeroDiagnostics(False)
    for start in range(100):
        observer.observe([(start, [0, 0])], {}, str(start))
    report = observer.report()
    assert len(report["zero_blocks"]) == 65
    assert report["zero_blocks"]["other"]["polls"] == 36
