# Site entities — design preview

No runtime registration in this draft. No changes to the energy dashboard, existing identifiers or control commands.

- Bind independent PV strings or per-inverter PV totals, never both. Verify each daily and lifetime counter separately using production deltas. Keep long-term energy statistics off until reset timing and source changes are handled.
- Sum AC phases only if each inverter reports its own output. A negative AC reading alone does not establish standby consumption.
- Include only installed batteries. Use the same capacity basis for each bank and reject missing sources. With one battery the site SoC equals that battery's SoC.
- Withhold site load and grid sensors. Verify the signed phase sum from a single site meter before splitting import and export. Compare upstream #1261 readings with a separate reference and the old register set on each inverter.
- Before enabling setup, require explicit opt-in, stable registry bindings, validation of overlaps, per-controller freshness, handling of unit overrides and day rollover, and cleanup when an inverter is removed. An unchanged Home Assistant state timestamp alone does not imply a failed poll.
