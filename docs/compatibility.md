# Compatibility matrix through 1.18.0b7

## 1.18.0b7 reading safeguards

- H3 Classic Manager 1.97 and unified SoC limit registers use 10–100%. Legacy settings permit individual zero limits.
- Battery validation depends on available voltage readings for the same battery. No extra reads. Batteryless units can report unknown voltage.
- All profiles with hardware lifetime counters use jump protection. Confirm actual resets locally once the raw counter is positive. See [counter review](../README.md#energy-counter-jumps-1180b7).
- Tested with simulated registers and a Home Assistant upgrade from beta 6. Hardware validation pending.

## 1.18.0b6 zero diagnostics

All profiles report response ranges and lifetime guard decisions. Only H3 Classic decodes 31041 and 31042 when present. A simulated H3 pair reproduced simultaneous solar and yield rejections on the batteryless peer. Read ranges and sampled counter states matched Beta 5. Hardware correlation is pending. See [diagnostic fields](../README.md#investigating-zero-readings-1349).

## 1.18.0b4 inverter state

H3 Classic only, both sides of the 1.80 profile boundary. Holding register 31041 follows the [FoxESS AIO-H3 protocol, page 8](https://api.library.loxone.com/downloader/file/1066/AIO-H3%C2%A0Hybrid%C2%A0Inverter%C2%A0modbus%C2%A0Protocol_20220710.pdf#page=8). Codes 0, 2 and 8 were observed on H3 Classic hardware before this release. Other documented codes were tested with simulated reads. Codes 6 and 7 remain unmapped. H3 Smart and Pro keep their existing status bitfields.

On the observed ECS2900-2, register 37633 varied from 46.2 to 44.6 Ah during discharge. Register 37636 was clear during part of a low-SoC charge. Neither reading establishes a charging reason.

## 1.18.0b3 battery discovery

H3 Classic Manager 1.97 only. Replayed H3-10.0-E with one ECS2900-2 and H3-8.0-E without a battery. Hardware validation of this build is pending. No new controls.

- Gate extended polling on 31042. Require 37002 = 1 and valid firmware, type and design capacity for discovery.
- Observed 37003 = 534 (2.022), 37004 = 85, 37635 = 864 (8.64 kWh), 37633 = 462 (46.2 Ah). Register 37636 is interpreted as a request flag. Its charging transitions still need confirmation.
- The provisional estimate uses 37632 × 31038 / 10000 kWh only for the observed firmware, type and design. The original 31123 reading remains available. See [upstream observations](https://github.com/nathanmarlor/foxess_modbus/issues/887#issuecomment-3184845076).

## 1.18.0b2 limit verification

On 1.18.0b1, the H3-10.0-E master acknowledged an FC16 change from 150 to 151 W but held 150 W at both the 2 and 15 second checks. Other runs retained 151 W after a restore request. Manual restoration to 150 W was confirmed. The cause remains open. FC06 changed the threshold from 40 to 41% and back. The H3-8.0-E secondary retained its settings.

Beta 2 detects failed readback on the four master controls. Hardware validation of this change is pending. The 15 second delay is measured from acknowledgement. Existing export checks still read the companion limit before writing.

## 1.18.0b1 transport beta

PyModbus 3.16.3 runs alongside the Home Assistant 2026.12.3 Modbus dependency (3.13.1). Local TCP, UDP, RTU over TCP and serial pseudo-terminal tests cover FC03, FC04, FC06, FC16 and illegal addresses. TCP tests include fragmented replies with and without the unit ID. No physical inverter was used for these tests.

For a manual upgrade, back up and replace the entire component directory. Restart Home Assistant and check both inverters for fresh readings and communication errors. Restore the previous directory and restart to roll back.

## Stable releases

Field results describe one parallel installation running the 1.17.2 betas. The 1.17.6 dashboard changes do not change the inverter register map or write logic. Simulation covers software behavior only.

## Energy Dashboard

| Environment              | Coverage                                                                                                                                                                      |
| ------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Home Assistant 2026.12.2 | Unified grid schema, battery validation, explicit legacy grid conversion, existing external meter and tariff retention. Simulated Classic pair and Classic with Smart or Pro. |
| Home Assistant 2025.8    | Legacy grid schema, initial setup, options, enabled sensors and repeat setup in the primary test suite.                                                                       |

See the [source selection and repair guide](../README.md#energy-dashboard-1176). Physical string wiring and battery presence require user confirmation.

## Inverters and transport

| Device or profile                    | Firmware and connection                                                                                      | Evidence and scope                                                                                                         |
| ------------------------------------ | ------------------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------- |
| H3-10.0-E, master                    | Manager 1.97, DSP master 2.23, slave 1.03. Elfin EW11, Modbus TCP, unit 247                                  | Field readings with a shared meter and 8.64 kWh battery. Two master settings tested below.                                 |
| H3-8.0-E, secondary                  | Same firmware and unit ID, separate Elfin EW11 TCP endpoint                                                  | Field readings without a local meter or battery. No direct writes tested.                                                  |
| H3 Classic, other Manager versions   | Current profile from Manager 1.93 uses the new PV map. Older or unknown versions retain legacy PV addresses. | New limit controls and signed household map require exactly 1.97. Explicit pre-1.80 profiles retain their legacy behavior. |
| H3 Smart and H3 Pro                  | Separate model profiles                                                                                      | Simulated parallel totals with a Classic master. The new Classic controls do not apply.                                    |
| Other inverter families and adapters | Existing model profiles                                                                                      | No new hardware validation claimed for this release.                                                                       |

Both units used separate connections. Select the inverter by its Home Assistant device or unique name. Unit ID alone cannot distinguish the pair.

## H3 Classic limit registers

| Setting                    | Holding registers | Master        | Secondary | Write status                                                                         |
| -------------------------- | ----------------- | ------------- | --------- | ------------------------------------------------------------------------------------ |
| Peak Shaving Threshold SoC | 46503             | 40 → 41 → 40% | 40%       | FC06 field readback including restore                                                |
| Import Power Limit         | 46501–46502       | 150 → 151 W   | 0 W       | FC16 field readback at 151 W. Restore to 150 W reported without a final raw reading. |
| Export Power Limit         | 46616–46617       | 60000 W       | 60000 W   | **Experimental**. Writes simulated only.                                             |
| Export Peak Limit          | 46504–46505       | 0 W           | 0 W       | **Experimental**. Writes simulated only.                                             |

Tests ran in Self Use. The secondary retained its observed values during both master tests. Later synchronization, persistence across power cycles and physical power regulation remain unverified. The FC16 sample was [0, 151] in high-word-first order. No nonzero high word was exercised on hardware. The [1.95 upstream report](https://github.com/nathanmarlor/foxess_modbus/pull/1281) concerns a different installation.

For a read-only check, compare the diagnostics with `foxess_modbus.read_registers` using `type: holding` on each device. Read five words starting at 46501 and two at 46616. Record each device separately. After a change allow at least one full polling interval and more than five seconds for cached writes to expire. Do not change grid settings to reproduce these observations.

## Measurement coverage

- PV1 under low light measured 161 W and 106 W, with 267 W reported for the pair. Full production and counter rollover remain unverified. See [parallel sensors](parallel-system.md).
- Household power uses the metered master once. Signed phase values may briefly differ from a reconstructed balance during load changes. No independent per-phase reference was available.
- With only the master battery configured, 8% of 8.64 kWh gave 0.6912 kWh. Multi-battery weighting is covered by software tests.
- Time groups and low-import windows are diagnostic only. The limits do not select a work mode or enable a schedule.

## Home Assistant test scope

| Environment               | Coverage                                                                                      |
| ------------------------- | --------------------------------------------------------------------------------------------- |
| HA 2025.8, Python 3.13    | Primary automated suite and entity snapshots                                                  |
| HA 2026.12.2, Python 3.14 | Separate [compatibility harness](ha-2026-12.md), simulated pair, registry upgrade and restart |

Keep a full backup before migration. See [installation and rollback](migration.md). The [initial upstream review](upstream-review.md) records earlier decisions and open questions.
