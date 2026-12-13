# Parallel inverter systems — design preview

This preview covers one explicitly identified parallel group with one master and a shared site meter. Adding several independent inverters to Home Assistant does not enable aggregation. Independent devices retain their existing entities.

The master provides the site meter readings. A slave may repeat a delayed copy over the inter-inverter link. Never sum those copies or silently substitute a slave when the master is offline. Grid and house load remain outside the preview until validated.

A future **Choose master** selector could offer **None** and the configured devices. None would disable aggregation. Selecting a master would still require explicit group membership and verified measurement sources. No selector is implemented yet.

No runtime registration in this draft. No changes to the energy dashboard, existing identifiers or control commands.

- Bind independent PV strings or per-inverter PV totals, never both. Verify each daily and lifetime counter separately using production deltas. Keep long-term energy statistics off until reset timing and source changes are handled.
- Sum AC phases only if each inverter reports its own output. A negative AC reading alone does not establish standby consumption.
- Include only installed batteries. Use the same capacity basis for each bank and reject missing sources. With one battery the site SoC equals that battery's SoC.
- Withhold site load and grid sensors. Verify the signed phase sum from a single site meter before splitting import and export. Compare upstream #1261 readings with a separate reference and the old register set on each inverter.
- Before enabling setup, require explicit opt-in, stable registry bindings, validation of overlaps, per-controller freshness, handling of unit overrides and day rollover, and cleanup when an inverter is removed. An unchanged Home Assistant state timestamp alone does not imply a failed poll.
