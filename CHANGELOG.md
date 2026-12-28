# FoxESS Modbus fork

## 1.18.0b7

- Reject invalid zero battery readings and cross-check empty SoC against cached voltages.
- Check SoC limits on sensors and controls using the active register map and H3 firmware.
- Guard nine hardware lifetime counters against large increases and decreases. Review persistent jumps or confirmed resets using the [existing local correction action](README.md#energy-counter-jumps-1180b7).

## 1.18.0b6

- Add per-inverter diagnostics for [upstream #1349](https://github.com/nathanmarlor/foxess_modbus/issues/1349). Separate all-zero responses from lifetime counter rejections within the same poll.
- Include timestamps and adjacent H3 Classic state and BMS observations. No additional requests, writes, entities or changes to sensor filtering.

## 1.18.0b5

- Let Home Assistant combine device and entity names once across all inverter platforms.
- Use consistent parallel sensor names and remove the preview wording from the configuration dialog and power labels. Existing entity IDs and custom names remain in place. See [upgrade notes](docs/migration.md#upgrading-to-1180b5).

## 1.18.0b4

- Add readable Inverter State on H3 Classic. Keep the existing numeric state code in Diagnostics and reuse the same register.
- Clarify BMS labels and document full charge capacity, the request flag and the stored energy estimate. Existing entity IDs, calculations and write paths stay unchanged.

## 1.18.0b3

- Detect connected H3 Classic batteries on Manager 1.97. Add BMS diagnostics and a provisional stored energy estimate for the observed ECS2900-2 configuration.
- Suggest the detected design capacity during parallel setup. Preserve saved capacities, existing energy sensors and write verification.

## 1.18.0b2

- Verify the four H3 Classic limit controls with one direct read 15 seconds after a successful write acknowledgement. Polling continues during the wait. The action reports a mismatch or failed readback to Home Assistant.
- Display the actual readback and guard against older polling results. Disable automatic transport retries for these writes and verification reads.
- Count verification failures per inverter and log framed limit writes at debug level. Both export controls remain experimental.

## 1.18.0b1

- Bundle [PyModbus 3.16.3](VENDOR.md) under the integration namespace. Leave Home Assistant's Modbus client loaded throughout setup.
- Adapt request parameters, exceptions and TCP framing. Keep the missing unit ID workaround specific to Modbus TCP. Reject mismatched register counts and write confirmations.
- Add local transport tests for TCP, UDP, serial RTU and RTU over TCP. Hardware validation is pending. No changes to register mappings or entity IDs.

## 1.17.6

- Fix [#1368](https://github.com/nathanmarlor/foxess_modbus/issues/1368) by using the grid schema of the installed Home Assistant version. Validate the complete source list before updating it. Offer explicit conversion of recognized legacy FoxESS grid pairs.
- Preserve existing sources, including independent meters, tariffs and forecasts. Repeat setup without adding duplicate sources.
- [Select enabled PV strings and battery-equipped inverters](README.md#energy-dashboard-1176) from Configure → Energy Dashboard. For configured parallel pairs, exclude 0 kWh members from battery sources and use only the shared meter master.
- Initial dashboard setup remains optional. Upgrades leave dashboard preferences unchanged.

## 1.17.5

- Suppress same-day zero readings after a positive value on eight daily energy counters ([upstream #1349](https://github.com/nathanmarlor/foxess_modbus/issues/1349#issuecomment-7945517148)). Preserve the battery jump baseline and confirmed deductions.
- Use the local calendar date and restore data across restarts. Wait for a changed reading when yesterday's value lingers after midnight. Suppress partial parallel totals.
- Report rejected daily zero samples in diagnostics. Raw registers, entity IDs and historical statistics are unchanged.

## 1.17.4

- Hold implausible positive jumps on register-backed battery charge and discharge counters (today and lifetime). This covers the 51.8 kWh BMS update incident reported in [upstream #1349](https://github.com/nathanmarlor/foxess_modbus/issues/1349#issuecomment-7913689743).
- Expose pending readings as unknown and suppress dependent parallel totals. Resume automatically when readings return to the accepted range.
- Add an [admin action](README.md#battery-counter-jumps-1174) to confirm a local offset or accept the raw reading per sensor. Daily offsets expire on rollover. Inverter registers and existing statistics are unchanged.

## 1.17.3

- Treat transient zero readings on nine register-backed lifetime energy counters as unknown after a positive reading ([upstream #1349](https://github.com/nathanmarlor/foxess_modbus/issues/1349)). Keep initial zeros and daily resets. Accept the next positive reading after a genuine reset.
- Preserve the last positive reference through Home Assistant restore data. Suppress partial parallel totals and expose rejected sample counts in diagnostics.
- Tested against 81 paired solar and yield drops in a six-day history replay. Raw reads, entity IDs, state classes, inverter writes and previous statistics are unchanged.

## 1.17.2

Changes since 1.17.1. See the [hardware matrix](docs/compatibility.md) and [upgrade guide](docs/migration.md).

- H3 Classic uses per-string PV readings from Manager 1.93 on the current profile. Manager 1.97 adds opt-in signed household readings on the metered unit and read-only limit and schedule diagnostics.
- The metered Classic master supports optional Import Power Limit and Peak Shaving Threshold SoC controls with hardware readback. **Export Power Limit and Export Peak Limit remain experimental** and now carry that label in the UI. All four start disabled. Upgrades preserve existing choices.
- The [parallel system](docs/parallel-system.md) combines power, weighted battery SoC and daily and lifetime energy for two inverters sharing a meter. Household load is counted once. Existing Energy dashboard sources remain unchanged.
- Improve TCP framing, multi-register polling, invalid address recovery and PV unit conversion. Respect disabled devices and manual polling. Require a fresh forced-mode request after a communication failure.
- Restrict user-initiated raw register actions to administrators. Validate input, reduce exposed connection details and publish ZIP checksums.
- Migrate legacy device identifiers in place, add entry diagnostics and simplify battery sensor selection. Back up Home Assistant before upgrading.

## 1.17.2b15

- Add four optional, initially disabled H3 Classic Manager 1.97 limit controls for metered inverters. In parallel systems only the configured master receives controls. Preserve existing sensors and read-only schedules.

## 1.17.2b14

- Use signed 32-bit household power on the metered H3 Classic with Manager 1.97. Keep phase AC power on the original map to preserve negative values.
- Add ten optional read-only diagnostics per H3 Classic for stored power limits, peak shaving and time settings. No changes to write commands.

## 1.17.2b13

- Switch H3 Classic PV telemetry to per-string readings on Manager 1.93 and later. Preserve entity IDs and use the same inputs for parallel totals.

## 1.17.2b12

- Disable redundant read-only setting sensors on first registration. Existing registry choices remain unchanged.

## 1.17.2b11

- Add daily and lifetime solar, yield, battery charge and battery discharge counters to the optional parallel preview. Use existing native kWh readings. Keep long-term statistics off during validation.
- Discover PV inputs per inverter. Allow H3 Smart and H3 Pro in parallel pairs without changing load register selection or inverter controls.

## 1.17.2b10

- Replace automatic BMS sensor management with a single optional selection across inverters. Existing registry choices survive upgrades, reloads and capacity changes.
- Use the battery sensors actually supported by each inverter profile. Preserve power and site sensors.

## 1.17.2b9

- Optionally disable eight BMS sensors for a parallel H3 inverter configured with zero battery capacity. Restore them when capacity is positive or the option is cleared. Preserve user-disabled sensors.
- Use config entry runtime data and explicit platform concurrency limits. Provide entry diagnostics with a limited set of operational fields.

## 1.17.2b8

- Respect the entry polling preference and support manual register and site updates. Block new forced modes without automatic watchdog refresh.
- Use hub and local polling metadata. Migrate legacy inverter keys in place. Take a full Home Assistant backup before installing.
- Add a separate Home Assistant 2026.12.2 test environment and [quality review](docs/ha-2026-12.md).

## 1.17.2b7

- Use millisecond socket waits with a monotonic receive deadline for fragmented TCP responses.
- Pause polling and reject register requests for disabled devices ([upstream #1049](https://github.com/nathanmarlor/foxess_modbus/issues/1049)). Use Home Assistant's per-entry reload lock for rapid options changes ([upstream #192](https://github.com/nathanmarlor/foxess_modbus/issues/192)).
- Update remote control flags after successful writes and contain periodic write errors. A failed operation still requires a new request. Watchdog durations and power limits are unchanged.
- Omit raw transport errors from public connection state, repair messages, logbook and register action responses. Debug logs can still contain network details.

## 1.17.2b6

- Require administrator access for user-initiated raw register actions. Validate addresses, lengths and values before I/O. Internal calls without a user context remain supported.
- Resolve active controllers for each action. Reject stale or ambiguous targets and invalid charge period layouts.
- Pin workflow actions, validate version tags and publish a SHA-256 file. Add an offline integrity check for the unchanged vendored pymodbus package.

## 1.17.2b5

- [#1355](https://github.com/nathanmarlor/foxess_modbus/issues/1355). Clear the pending forced mode on a failed poll or remote write. Recovery requires a fresh command. An existing inverter command may persist until its watchdog expires.
- [#1333](https://github.com/nathanmarlor/foxess_modbus/issues/1333). Convert PV string states to the total sensor's native unit before adding them. Invalid units yield an unknown total. Historical statistics are untouched.
- Adapt [#1354](https://github.com/nathanmarlor/foxess_modbus/pull/1354) by Moohan. Document the read action, correct service descriptions and update contribution instructions.

## 1.17.2b4

- [Fork #6](https://github.com/jaal2001/foxess_modbus/pull/6). Optional preview of seven site sensors for two parallel H3 inverters sharing one meter. Use configured capacities to weight battery SoC. PV and AC totals still need live daylight validation.

## 1.17.2b3

- Adapt [upstream #1261](https://github.com/nathanmarlor/foxess_modbus/pull/1261) by nitramf. Opt in on the metered H3 only. Manager 1.97 uses 31127 for household power and 31129, 31131, 31133 for the existing R/S/T entities. Other versions keep the old phase mapping. No changes to energy counters or write commands.

## 1.17.2b2

- Adapt the TCP response repair from [upstream #1253](https://github.com/nathanmarlor/foxess_modbus/pull/1253) by jrx-code. Validate exception lengths and match short FC06/FC16 acknowledgements against the original request before restoring a missing unit ID. No changes to outgoing commands, RTU framing, register maps or firmware profiles. Hardware testing is pending.

## 1.17.2b1

- Add the Marketplace solar and batteries category, include the project license in the release ZIP and check German translations in CI.
- Keep contiguous multi-register values together at normal read boundaries when the adapter limit permits. Preserve genuine zero readings.
- Avoid repeatedly reading known invalid gaps and retry intact values together after an illegal address. Based on [upstream #1319](https://github.com/nathanmarlor/foxess_modbus/pull/1319) by partxxx. No changes to register definitions or write commands.

## 1.17.1

- [#3](https://github.com/jaal2001/foxess_modbus/pull/3) corrected maintainer, documentation, issue and installation links. Marketplace ownership is unchanged.

## 1.17.0

- First regular fork release. Integration code matches the beta. [#2](https://github.com/jaal2001/foxess_modbus/pull/2) fixed draft release permissions.

## 1.17.0b3

- Based on upstream v1.17.0b2. [#1](https://github.com/jaal2001/foxess_modbus/pull/1) added inverter management, German setup dialogs, Home Assistant compatibility fixes and qualified fallback entity IDs. Includes upstream contributions from #1352, #1350, #1318 and #1346.
