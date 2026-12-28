# FoxESS - Modbus

[![GitHub Release][releases-shield]][releases]
[![BuyMeCoffee][buymecoffeebadge]][buymecoffee]
[![Community Forum][forum-shield]][forum]

\*\* **This project is not endorsed by, directly affiliated with, maintained, authorized, or sponsored by FoxESS** \*\*

## Introduction

A Home Assistant custom component which communicates with FoxESS H-series inverters and derivatives without using FoxESS's cloud.

This means that you're not reliant on FoxESS's cloud infrastructure, so HA keeps working when the cloud goes down.
You can also read solar production etc in real-time, rather than once every 5 minutes.

Depending on your inverter model, you can also set charge periods, work mode, min/max SoC.
See [Supported Features](https://github.com/nathanmarlor/foxess_modbus/wiki/Supported-Features).

Supported models:

- FoxESS H1 (including AC1, AIO-H1 and G2)
- FoxESS H3 (including AC3 and AOI-H3)
- FoxESS H3 PRO
- FoxESS P1
- FoxESS KH
- Kuara H3
- Sonnenkraft SK-HWR
- STAR
- Solavita SP
- a-TroniX AX
- a-Tronix AX Plus
- Enpal
- 1KOMMA5°
- EKD Ampere.StoragePro E3
- Solarwatt Vision
- WEG SIW200H US (FoxESS H1-US, split-phase; read-only sensors)

You will need a direct connection to your inverter.
In most cases, this means buying a modbus to ethernet/USB adapter and wiring this to a port on your inverter.
See the documentation for details.

**[See the wiki](https://github.com/nathanmarlor/foxess_modbus/wiki) for how-to articles and FAQs.**

## Installation

[Migration, updates and rollback](docs/migration.md) · [Changelog](CHANGELOG.md) · [Compatibility matrix](docs/compatibility.md)

This is [jaal2001's fork](https://github.com/jaal2001/foxess_modbus) of [Nathan Marlor's integration](https://github.com/nathanmarlor/foxess_modbus). Report issues with this fork [here](https://github.com/jaal2001/foxess_modbus/issues).

### New installations

1. In Home Assistant, open **Settings → Marketplace → Add from link** and enter `jaal2001/foxess_modbus`. Connect GitHub if prompted.
2. Check the repository owner before installing. Restart Home Assistant after installation.
3. Go to **Settings → Devices & services → Add integration** and select **FoxESS - Modbus**.

### Existing installations

Both repositories use the same domain, `foxess_modbus`. If the [Marketplace](https://www.home-assistant.io/integrations/marketplace/) already manages the original, it will block installing the fork alongside it. Keep the existing configuration entry to preserve your setup.

For a manual test, back up Home Assistant and disable automatic updates for the original first. Extract the `foxess_modbus.zip` asset from [Releases][releases] into a temporary directory. Move the old integration folder outside `custom_components`, then put the extracted files in `config/custom_components/foxess_modbus/`. Check that `manifest.json` is directly inside that folder. Restart Home Assistant and verify your existing devices and energy sources. Manual replacement leaves Marketplace ownership unchanged, so an upstream update can overwrite the fork.

To add another inverter later, go to Settings > Devices and Services > FoxESS - Modbus > Configure > Add another inverter. If you have more than one inverter, you can remove one from the same menu. Your other inverters and their entities are left unchanged.

### Home Assistant 2026.12 and upgrades to 1.17.2

Create a full Home Assistant backup before upgrading. The integration updates legacy device identifiers in place. Restoring only the old integration directory does not restore the device registry. Keep the existing config entry. See the [compatibility review](docs/ha-2026-12.md).

Automatic polling follows the entry's system option. Disable it only when you want manual reads. Use `homeassistant.update_entity` on a register sensor to refresh its inverter or on the parallel PV power sensor to refresh both. The configured capacity is static. Live parallel totals still expire after three polling intervals without a fresh sample. Explicit register actions remain available to authorized callers.

Force Charge and Force Discharge require automatic polling. A reload clears the local request. An existing command may continue on the inverter until its watchdog expires. End forced operation before upgrading or switching polling off.

### Energy Dashboard (1.17.6)

Upgrading leaves the dashboard alone. Open **FoxESS - Modbus → Configure → Energy Dashboard** to add missing sources. Review the selection before saving.

- Choose the connected PV strings. The list uses registered energy sensors from the loaded model and excludes disabled string power or energy sensors. Renamed sensors keep their IDs. An unused but enabled input can appear even when its power is zero. Deselect spare inputs. If the inverter's solar energy total is already used, its strings are skipped.
- Select only inverters with a battery. A configured parallel system preselects positive capacities and excludes 0 kWh members. Outside a configured pair the battery selection starts empty. Both charge and discharge energy sensors must be enabled.
- An existing grid source always takes priority. If there is no grid source, choose one inverter with a meter. For a configured parallel pair only the meter master is offered. With an independent utility meter, keep that source and leave the inverter meter unselected.
- This is an additive operation. Deselecting an existing source leaves it in place. Check manually for equivalent template sensors and third-party totals before adding inputs. The integration cannot detect which physical strings they cover.

For example, with PV1 on both inverters, a battery on the master only and an existing utility meter, select the two PV1 energy counters and only the master battery. The existing grid and its tariffs stay in place.

During initial setup, the optional checkbox adds all enabled strings once, after registration. Select batteries and at most one meter explicitly. Leave the checkbox off to choose individual inputs later. Daily counters and parallel system sensors are never added.

**Repairing [#1368](https://github.com/nathanmarlor/foxess_modbus/issues/1368).** If Energy settings fail with a missing `stat_energy_from` key, open the integration's Energy Dashboard option. On modern Core versions a recognized old FoxESS grid configuration offers a separate conversion. Confirm to preserve the existing meter pairs and import/export prices in the current format. Reopen the option afterwards to add sources. Conversion requires matching enabled FoxESS import/export pairs. Unknown fields, unmatched meters and nonzero daily cost adjustments are left alone. Check old duplicate sources manually. No history is rewritten.

### Battery readings and settings (1.18.0b7)

A zero pack voltage, cell voltage or battery health reading shows as `unknown`. A batteryless inverter can show additional unknown values. Zero current, power and temperature remain valid. A zero SoC is rejected when the corresponding pack voltage is zero, or when pack voltage is missing and both cell voltage extremes are zero. Stored energy uses the same SoC check. An isolated false zero can pass if supporting readings are missing or plausible. These checks use cached registers only.

Min SoC, Max SoC and Min SoC on Grid use 10–100% for registers 46609–46611 and H3 Classic reporting Manager 1.97. Legacy settings allow individual zeros but reject a complete zero triplet at 41009–41011. The checks apply to readings on sensors and controls. Write behavior is unchanged.

### Lifetime energy readings

From 1.17.3, a lifetime energy register that returns zero after a positive reading shows `unknown`. A dependent parallel total becomes unavailable until all required inputs are valid again. Check for a numeric state in automations. Converting missing readings to zero would reintroduce the drop.

The filter covers solar generation, yield, battery charge and discharge, grid import, feed-in, input energy, load energy (`load_power_total`) and BMS energy throughput where these come from Modbus registers. Daily counters use the separate calendar check below. The lifetime filter excludes locally integrated PV string counters.

- A new counter can start at zero. Home Assistant restore data can seed the guard after restart. On first installation or without saved data the first positive reading starts protection.
- Repeating zero for several minutes still counts as missing. A lower positive reading requires review if it persists. After a confirmed meter reset, wait for a positive value and follow the steps below with `offset_kwh: 0` to accept the new baseline.
- In the integration diagnostics, `rejected_lifetime_zero_samples` counts suppressed readings per inverter and sensor since the last setup. Several polls can belong to one incident. Raw register actions remain unfiltered. Existing recorder data and statistics are unchanged.

### Investigating zero readings (#1349)

Download the integration diagnostics before reloading the entry or restarting Home Assistant. Each inverter has its own in-memory `zero_diagnostics` section. It observes successful controller refreshes, including manual refreshes. Failed polls and raw service reads are excluded.

- `completed_polls` counts refreshes. `polls_with_zero_blocks` counts those containing at least one all-zero response of two or more words. `zero_blocks` groups these by inclusive register range. Nighttime PV or unused features can legitimately produce zeros.
- `multiple_lifetime_rejections` counts polls where at least two lifetime counters rejected a zero. `lifetime_rejection_groups` groups exact combinations, including single counters. Look for `solar_energy_total+total_yield_total` to check coincidence on the H3. A shared poll can contain several Modbus responses.
- Each group records a count, a BMS breakdown and the first and last occurrence. `before`, `during` and `after` describe consecutive successful polls in UTC. The first or next sample can be missing. Consecutive bad polls may appear next to each other.
- Only H3 Classic decodes state and BMS status from the current reads. A fully zeroed status block gives `zero_block`. BMS status 0 gives `offline_or_initial`, 1 gives `connected`, 2 gives `fault`. Missing or unrecognized context gives `unknown`.
- Counts start over at setup. Each table retains 64 distinct keys and pools further keys under `other`. Events list up to 64 ranges. No register payloads, serial numbers or network identifiers are included. Review timestamps before sharing.

### Daily energy readings (1.17.5)

Once a hardware daily counter reports a positive reading, a zero on the same Home Assistant local date produces `unknown`. A dependent parallel total becomes unavailable. A returning positive reading is checked against the previous valid baseline. This protects the eight daily energy counters for solar, yield, battery charge and discharge, grid import and export, input and load. The check runs before battery jump detection.

After a date change, an unchanged positive reading from yesterday stays unknown until a different reading arrives. A zero is accepted even if the inverter resets late. A changed positive reading can start a new day if polling missed the reset. A genuine same-day reset to zero is indistinguishable from a fault. A new day with exactly the same reading can temporarily remain unknown. Keep the inverter and Home Assistant clocks aligned.

The previous accepted raw value and local date use Home Assistant restore data when available. Without a dated reference the first valid reading establishes the baseline. Diagnostics list suppressed zeros under `rejected_daily_zero_samples` per inverter since setup. Avoid replacing unknown states with zero in templates. Existing statistics are unchanged.

### Energy counter jumps (1.18.0b7)

All nine hardware lifetime counters and both daily battery counters check positive increments against elapsed time. The allowance is 1 kWh plus twice the rated inverter power (minimum rating used for this check 10 kW) multiplied by elapsed hours. This is a conservative heuristic. The first reading without a timed reference (including an upgrade from an older restore format), small increases and changes during long outages can escape detection. A high grid or house load relative to inverter capacity can trigger review.

A suspect reading shows `unknown` and a dependent parallel total becomes unavailable. The allowance stops growing at the first suspect sample. A return to the accepted range restores normal reporting. Home Assistant restore data preserves the last reference and pending review when available.

1. Inspect `counter_status`, `raw_kwh`, `reference_kwh` and `offset_kwh` under Developer Tools → States. Check independent readings and any firmware changes. The reference is the last accepted **raw** value. The current difference can include real usage.
2. If the discrepancy persists, an administrator can use **Resolve energy counter jump** under Developer Tools → Actions. Select the affected inverter sensor. Review each counter separately. Enter the full confirmed local deduction, including any previous offset. Entering zero accepts the current raw reading and removes the correction. Both decisions can affect future statistics.
3. Check the corrected value and the next increment. For a confirmed 51.8 kWh shift from 1455.9 to 1507.7 kWh the example below restores 1455.9 kWh. At 1507.8 kWh the sensor reports 1456.0 kWh.

```yaml
action: foxess_modbus.resolve_battery_counter
data:
  entity_id: sensor.inverter_battery_discharge_total
  offset_kwh: 51.8
```

The action keeps its original service ID for compatibility. It only accepts blocked or corrected counters. Confirmed deductions are saved locally per entry, inverter and sensor. A daily deduction clears on a lower reading or zero after the Home Assistant date changes. A stale previous-day value stays unknown until then. A lifetime deduction persists across restarts. A decrease while corrected requires review, for example after a device replacement. If the device itself reverses the shift, verify its reading before setting the deduction to zero.

Raw Modbus reads and existing recorder statistics are unchanged. The action does not write to the inverter or repair a spike already recorded. Back up Home Assistant before changing integrations. Removing the entry or downgrading can expose the uncorrected reading.

### Read-only copies of settings

For most settings, new installations use the editable `number` entity by default. The matching read-only `sensor` starts disabled for minimum SoC, minimum SoC on grid, maximum SoC, maximum charge and discharge currents, and import and export power limits where supported.

Upgrades preserve existing entity IDs and enabled states. To keep a read-only display or collect sensor statistics, enable the corresponding sensor under **Entities**. Before disabling an existing sensor, check dashboards, automations and history consumers. Changing a number can write to the inverter.

### One-time battery sensor setup

Open **Configure → Set up battery sensors**. Select the inverters without batteries and submit once. A shared meter is optional. Inverters with a saved capacity of 0 kWh are preselected. Those with a positive capacity are excluded. Without configured capacities the selection starts empty.

Only the selected inverters' battery management system (BMS) sensors are disabled. Power, meter and site sensors remain available. Automations that use disabled sensors stop receiving their states. Manage individual sensors in Home Assistant under **Entities**, including after installing a battery. A restart, update or capacity change never reapplies the selection.

Upgrading from Beta 9 preserves existing entity settings. The previous automatic option is ignored. Diagnostics include polling, device families and meter assignment. Review the complete Home Assistant download before sharing it.

### H3 household power

In **Configure → Configure existing inverter → Advanced settings**, enable **Inverter connected to the shared meter** only on the inverter physically connected to the meter. See [parallel power and energy sensors](docs/parallel-system.md). Leave this off on the slave, even if it reports the same total. This option is off by default and limited to one inverter per entry.

With the current H3 profile, the first poll checks Manager register 30018. Only 1.97 selects signed 32-bit readings at 39225–39226 for total load and 39219–39224 for R/S/T. Allow a second poll for the new readings. The existing phase IDs are preserved. Other versions keep the old phase mapping. Disable the option to revert. The new load power sensor measures kW. The existing load energy counter remains in kWh. Verify against an independent meter before relying on these readings.

### H3 Classic inverter state

Inverter State reads the same holding register (31041) as Inverter State Code. Both are available with or without a battery. The numeric sensor retains its ID and moves to Diagnostics. For a prefix of `inverter`, use `sensor.inverter_inverter_state` for the label and `sensor.inverter_state_code` for the code.

| Code | Inverter State |
| ---- | -------------- |
| 0    | Waiting        |
| 1    | Self Check     |
| 2    | On Grid        |
| 3    | EPS            |
| 4, 5 | Fault          |
| 8    | Idle           |

Unmapped codes give an unknown label. Check the raw code to distinguish the two fault codes. On Grid describes the grid connection and can occur during charging or discharging. Register 31041 does not identify a protective charge.

### H3 Classic battery diagnostics

On Manager 1.97, allow at least two successful polls for discovery. Only inverters with a detected battery get these extra BMS diagnostics.

- BMS Firmware and BMS Type Code identify the pack firmware and its numeric type.
- Battery Design Energy (37635, kWh) is the nominal energy used for the initial setup suggestion.
- BMS Estimated Full Charge Capacity (37633, Ah) is the BMS estimate for a full pack. It can change during discharge. A short-term drop alone does not measure degradation. Use the separate SoH reading for battery health.
- BMS Force Charge Request Flag (37636) reports the BMS request bit. It cannot identify the source of charging power. Charging can occur while this flag is off.

Parallel setup suggests the detected design energy. Saved capacities, including zero, take precedence. Existing battery and site sensors keep their formulas and history.

Estimated Stored Energy Before Reserve is experimental. For the observed ECS2900-2 (type 85, BMS 2.022, design 8.64 kWh), it treats register 37632 as full energy and multiplies it by SoC. At 6% and 8.35 kWh this gives 0.501 kWh before any reserve. Compare at higher SoC before relying on it. If 37632 tracks SoC itself, the estimate will be too low. Other combinations omit this estimate.

### H3 Classic limit controls

On the current H3 Classic profile with the meter option enabled, four optional configuration entities start disabled. In a configured parallel pair only the designated metered master gets controls. Enable individual **Set** entities as needed. They require Manager 1.97 and a valid reading. Enabling them sends no settings. Each explicit change targets one inverter. Verify the result on its display and record the original setting before editing.

| Control                               | Accepted input | Hardware evidence on Manager 1.97     |
| ------------------------------------- | -------------- | ------------------------------------- |
| Set Import Power Limit                | 0–60000 W      | 150 → 151 W read back on the master   |
| Set Peak Shaving Threshold SoC        | 10–100%        | 40 → 41 → 40% read back on the master |
| Set Export Power Limit (experimental) | 0–60000 W      | Read only in the field                |
| Set Export Peak Limit (experimental)  | 0–60000 W      | Read only in the field                |

**Leave both experimental export controls disabled during normal operation.** Existing choices from Beta 15 survive upgrades. Use the separate diagnostic sensors to monitor limits without enabling writes. The experimental label applies only to these H3 Classic controls.

Inputs must be whole numbers. The accepted range does not establish a permitted grid limit. Export Peak Limit must stay within Export Power Limit. The integration checks the companion register before either export write. A stored import setting alone does not confirm a grid charging cap. See the [field results and limitations](docs/compatibility.md#h3-classic-limit-registers).

In 1.18.0b2 each of these four number actions waits 15 seconds after acknowledgement, then reads the target once. Allow time for the action to finish. Limit changes on the same controller run sequentially while normal polling continues. A mismatch raises a Home Assistant error and updates the entities from the readback. A failed read leaves the result unconfirmed. Neither operation retries automatically. A timeout does not prove that the setting stayed unchanged. Check the actual setting before issuing another command.

Diagnostics include a per-inverter `limit_verification_failures` count of mismatches and failed readbacks since setup. Enable debug logging for `custom_components.foxess_modbus.client.modbus_client` to see outgoing FC06 and FC16 limit frames. They include device addresses and settings. Raw register services and other number entities retain their existing behavior.

### H3 Classic read-only limits and schedules

On Manager 1.97, enable individual diagnostics under **Entities** as needed. Export Power Limit and Import Power Limit show the stored settings in W. Export Peak Limit is a separate peak shaving setting. Peak Shaving Threshold SoC, Charge In Low Import, two Low Import Windows, Time Mode and two Time Groups are also available. A stored limit or a configured window does not establish that it is active. Check Time Mode separately from the individual group flags. All ten diagnostics start disabled on each current-profile H3 Classic. On unverified firmware they stay unavailable and do not subscribe to the new settings registers.

The [register comparison by partxxx](https://github.com/partxxx/foxess_modbus_V1.05.04.00/blob/641c0e99622fc8c10173b89cb3ec73d7287931b4/docs/build-summary.md) and [peak shaving proposal](https://github.com/nathanmarlor/foxess_modbus/pull/1281) informed these readings. The existing controls and AC phase measurements retain their original registers.

### Remote control after a communication failure

From 1.17.2b5 the first failed polling cycle or failed remote control write clears the integration's Force Charge or Force Discharge request for that inverter. This can happen before the device appears unavailable. After a successful poll, explicitly select the forced mode again if needed. Review automations that send new commands after recovery.

The integration does not send a stop command over a lost connection or switch to Self Use on recovery. A command already accepted by the inverter may remain active until its watchdog expires. Native fallback settings and inverter schedules are separate.

## Usage

1. Navigate to Settings -> Devices & Services to find:

![Usage](images/usage.png)

2. Select '1 device' to find all Modbus readings:

![Example](images/example.png)

## Charge Periods

If your inverter supports setting charge periods, you can install the [Charge Periods lovelace card](https://github.com/nathanmarlor/foxess_modbus_charge_period_card):

![Charge Periods](images/charge-periods.png)

## Services

### Register action access

From 1.17.2b6, calls to `read_registers` and `write_registers` carrying a Home Assistant user ID require an administrator. Home Assistant internal calls without a user ID remain allowed. Review scripts and automations that expose these actions to other users. Standard entities and charge period actions retain their existing permissions. Only loaded physical inverters can be selected.

Use decimal addresses from 0 to 65535. A read covers 1 to 125 registers and a write contains 1 to 123 comma-separated integers from -32768 to 65535. The last address must also fit. Device and adapter limits may be lower. Invalid requests are rejected before communication.

### Read Registers

The `foxess_modbus.read_registers` action reads one or more input or holding registers for debugging. Specify the inverter, start address, register count and register type (`input` or `holding`). The action returns a `values` mapping of register addresses to their values, or an `error` message if the read fails.

For example, to read the manager register on an H3, replace the example name with the inverter's unique friendly name or device ID in Developer Tools → Actions. Select the physical inverter, not the parallel system device.

```yaml
action: foxess_modbus.read_registers
data:
  inverter: "Inverter"
  start_address: 30018
  count: 1
  type: holding
```

A sample response is `{"values":{"30018":407}}`. Invalid targets can raise an action error before a read takes place.

### Write Service

A service to write any modbus address is available, similar to the native Home Assistant service. To use a service, navigate to Developer Tools -> Actions and select it from the drop-down.

![Service](images/svc-write.png)

### Update Charge Periods

Updates one of the two charge periods (if supported by your inverter).

![Service](images/svc-charge-1.png)

### Update All Charge Periods

Sets all charge periods in one service call. The service "Update Charge Period" is easier for end-users to use.

![Service](images/svc-charge-2.png)

---

[buymecoffee]: https://www.buymeacoffee.com/nathanmarlor
[buymecoffeebadge]: https://img.shields.io/badge/buy%20me%20a%20coffee-donate-yellow.svg?style=for-the-badge
[forum-shield]: https://img.shields.io/badge/community-forum-brightgreen.svg?style=for-the-badge
[forum]: https://community.home-assistant.io/
[releases-shield]: https://img.shields.io/github/release/jaal2001/foxess_modbus.svg?style=for-the-badge
[releases]: https://github.com/jaal2001/foxess_modbus/releases
