"""Bounded, in-memory evidence from completed polls for upstream issue #1349."""

from collections import Counter
from collections.abc import Sequence
from copy import deepcopy
from dataclasses import dataclass
from dataclasses import field
from typing import Any

from .entities.modbus_inverter_state_sensor import H3_INVERTER_STATES
from .entities.modbus_sensor import LIFETIME_ENERGY_KEYS
from .entities.modbus_sensor import LifetimeEnergySensor

Context = dict[str, str]
Blocks = Sequence[tuple[int, Sequence[int | None]]]


@dataclass
class _Occurrences:
    count: int = 0
    by_bms: Counter[str] = field(default_factory=Counter)
    first: dict[str, Any] | None = None
    last: dict[str, Any] | None = None

    def add(self, event: dict[str, Any]) -> None:
        self.count += 1
        self.by_bms[event["during"]["bms"]] += 1
        if self.first is None:
            self.first = event
        self.last = event

    def report(self) -> dict[str, Any]:
        return {"polls": self.count, "by_bms": dict(self.by_bms), "first": self.first, "last": self.last}


class ZeroDiagnostics:
    """Track actual zero responses separately from lifetime guard decisions."""

    def __init__(self, h3: bool) -> None:
        self._h3 = h3
        self.counters: list[LifetimeEnergySensor] = []
        self._previous: Context | None = None
        self._pending: dict[str, Any] | None = None
        self._blocks: dict[str, _Occurrences] = {}
        self._groups: dict[str, _Occurrences] = {}
        self._polls = 0
        self._zero_polls = 0
        self._joint = 0

    def snapshot(self) -> dict[str, int]:
        return {
            sensor.entity_description.key: sensor.rejected_zero_samples
            for sensor in self.counters
            if sensor.entity_description.key in LIFETIME_ENERGY_KEYS
        }

    @staticmethod
    def _record(table: dict[str, _Occurrences], key: str, event: dict[str, Any]) -> None:
        # Splits after illegal-address responses can change the set of ranges.
        if key not in table and len(table) >= 64:
            key = "other"
        if key not in table:
            table[key] = _Occurrences()
        table[key].add(event)

    def observe(self, blocks: Blocks, previous_counts: dict[str, int], timestamp: str) -> None:
        """Run once after synchronous sensor callbacks. Never read cached status words."""
        zeros = []
        context = {"utc": timestamp, "state": "unknown", "bms": "unknown"}
        for start, words in blocks:
            end = start + len(words)
            empty = len(words) >= 2 and all(word == 0 for word in words)
            if empty:
                zeros.append(f"{start}-{end - 1}")
            if self._h3 and start <= 31041 < end:
                state = words[31041 - start]
                context["state"] = (
                    "zero_block" if empty else H3_INVERTER_STATES.get(state if state is not None else -1, "unknown")
                )
            if self._h3 and start <= 31042 < end:
                bms = words[31042 - start]
                context["bms"] = (
                    "zero_block"
                    if empty
                    else {0: "offline_or_initial", 1: "connected", 2: "fault"}.get(
                        bms if bms is not None else -1, "unknown"
                    )
                )

        self._polls += 1
        if self._pending is not None:
            self._pending["after"] = context
            self._pending = None
        rejected = sorted(key for key, count in self.snapshot().items() if count > previous_counts.get(key, count))
        if zeros or rejected:
            event = {
                "before": self._previous,
                "during": context,
                "after": None,
                "zero_blocks": zeros[:64],
                "rejected_lifetime": rejected,
            }
            self._pending = event
            if zeros:
                self._zero_polls += 1
                for block in zeros:
                    self._record(self._blocks, block, event)
            if rejected:
                self._joint += int(len(rejected) >= 2)
                self._record(self._groups, "+".join(rejected), event)
        self._previous = context

    def report(self) -> dict[str, Any]:
        """Do not let the next poll mutate an exported report."""
        return deepcopy(
            {
                "completed_polls": self._polls,
                "polls_with_zero_blocks": self._zero_polls,
                "multiple_lifetime_rejections": self._joint,
                "zero_blocks": {key: value.report() for key, value in self._blocks.items()},
                "lifetime_rejection_groups": {key: value.report() for key, value in self._groups.items()},
            }
        )
