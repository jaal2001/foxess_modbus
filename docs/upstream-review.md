# Historical upstream review, 2026-12-13

Archived before the 1.17.2 changes. See the [current matrix](compatibility.md) and [changelog](../CHANGELOG.md) for subsequent fixes, including #1355.

Numbers below refer to [upstream issues](https://github.com/nathanmarlor/foxess_modbus/issues) and [pull requests](https://github.com/nathanmarlor/foxess_modbus/pulls). Scope is the fork through PR #4. A reported symptom is not proof of the same fault on every model.

## Home Assistant

- The test environment pins HA 2025.8, Python 3.13, pyserial 3.5 and vendored pymodbus 3.6.9. Keep this baseline while validating a separate 2026.12 environment. The matching test harness is a constraint. Do not equate Hassfest with runtime testing.
- #1321 and #1326 already have the signature check for IntegrationSensor.device_class and registry.async_get in services/utils.py. The deprecated aliases from #1318 and #1350 are gone.
- #1243 and #1279 describe dictionary mutation during import. The vendor loader already snapshots sys.modules. It still temporarily mutates global import state. Reproduce concurrent startup before further loader changes.
- #1303 shows Home Assistant importing the integration. Client connection checks already run in an executor. #1295 concerns POSIX USB serial on a different fork. Local smoke tests on macOS with HA 2026.12.2, Python 3.14.11 and pyserial 3.5 passed integration and platform imports and a bidirectional pollserial pseudo-terminal test. This does not cover Linux USB adapters or full Home Assistant startup.
- The [category](https://developers.home-assistant.io/docs/creating_integration_manifest/#categories) is energy.solar_batteries. Existing [shared brand files](https://github.com/home-assistant/brands/tree/master/custom_integrations/foxess_modbus) remain external. No new redistribution rights assumed. Retain the upstream MIT notice and vendored dependency notices.

## Polling and data

- #1217/#1218. Upstream #1319 handles invalid gaps and contiguous fallback values. The fork also handles normal batch boundaries. A one-register adapter limit, mandatory individual reads or a rejected pair can still split a value. Compare timestamps and request counts before and after the beta.
- #1287 and #1012. A change to total_increasing could interpret a transient dip as a reset. Capture raw values and resets before changing state classes. Zero may be valid. #1018 describes P3 channel timing. Compare timestamps rather than forcing identical update times.
- #1231 concerns an H3 Smart. Compare phase sum, signs, scaling and meter placement against the actual H3 before replacing any sensor. #1049 needs a disabled-device polling trace. #192 describes rapid configuration reloads. Distinguish client shutdown from consecutive writes. Client calls already use a per-client lock.
- **#1355 remains open.** The remote control manager retains the requested mode and calls `_update` on reconnection. A forced mode may resume without a fresh command. Do not test forced modes on a live installation to reproduce this. A policy change needs isolated tests of disconnect, watchdog expiry, first reconnect and explicit re-arming. No new writes or policy changes in this beta.

## Firmware decisions

| Upstream        | Finding and decision                                                                                                                                                                                                                                                     |
| --------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| #1253           | Transaction, protocol, function and byte count checks exist. The repairer is installed for socket framing before device identification. Require captures from both firmware generations and replay of complete, partial, coalesced and ambiguous frames before adoption. |
| #1261           | Evidence from an H3-10.0-E does not establish 31127/31129/31131/31133 for every H3. Compare against 31029–31031 and an independent meter before choosing a profile.                                                                                                      |
| #1281           | Depends on H3_193. Defer writable limits and peak shaving until profile and scaling are verified.                                                                                                                                                                        |
| #1245 and #1282 | H3 Smart time groups cannot be assumed on older H3. #1282 conflicts and depends on #1253 and #1245. Register 48000 reportedly requires FC16 on Manager 1.95. Do not switch all FC06 writes globally.                                                                     |
| #1286           | H3 Pro and P3 Pro reports about zero headroom do not establish that ignoring the limit is safe elsewhere. Leave control logic unchanged.                                                                                                                                 |
| #1336           | A reported 100000 W default could be a sentinel. Validate reading and writing separately before extending the writable range.                                                                                                                                            |
| #949            | Draft with an explicit request to wait for rebase. Excluded.                                                                                                                                                                                                             |

## Parallel system evidence

Record model, role, manager/master/slave firmware, adapter protocol and polling interval per inverter. Collect simultaneous timestamped readings during generation, at night and during normal battery activity. Include PV, inverter output, battery power, SoC, usable capacities, import/export, load, daily and lifetime meters and an independent site reference. Remove addresses and serial numbers.

Only combine confirmed independent channels. Use one authoritative site meter. Weight SoC by verified usable capacity, require compatible units and mark aggregates unavailable on missing or stale input. Keep individual entities and dashboard sources intact. No aggregate sensors or shared control until field evidence is available.
