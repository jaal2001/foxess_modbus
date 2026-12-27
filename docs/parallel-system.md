# Parallel H3 systems

The integration supports a pair of H3, H3 Smart or H3 Pro inverters with a shared meter. Installations stay unchanged unless you enable site sensors. Configure the meter on the physical master first. Under **Configure → Parallel System** confirm both devices and enter the nominal battery capacity at each inverter in kWh. Enter zero for an inverter without a battery. Reconfigure after changing group membership or removing the master meter selection.

The **FoxESS Parallel System** device uses existing native measurements. Display unit changes and entity renames do not change the calculation. Keep source entities enabled. A missing measurement, a controller disconnect or three poll intervals without a complete sample makes the affected total unavailable. The two devices poll independently. The latest complete samples can differ in time.

| Measurement                                          | Calculation                                                                 |
| ---------------------------------------------------- | --------------------------------------------------------------------------- |
| Solar Power                                          | Enabled PV string powers across both inverters                              |
| Inverter AC Power                                    | Signed R, S and T from each inverter                                        |
| Battery Charging Power and Battery Discharging Power | Separate sums across installed batteries                                    |
| Configured Battery Capacity                          | Sum of configured nominal capacities                                        |
| Battery State of Charge                              | Sum of capacity times SoC divided by total capacity                         |
| Estimated Stored Energy                              | Sum of nominal kWh times fractional SoC, before reserves, losses and ageing |

With one 8.64 kWh battery at 8%, the system reports 8% and an estimated 0.6912 kWh. Only the battery host is required for these readings. With no batteries, the two power readings and four solar and yield counters remain. SoC and stored energy require an inverter-level SoC on every battery host. The integration does not infer the split of battery capacity between multiple banks.

## Energy counters and strings

The parallel system includes today and lifetime kWh values for solar generation, yield, charging and discharging. Solar and yield each use both inverters. Battery counters and power use only inverters with positive configured capacity. These are sums of device counters, including any history before pairing. Changing battery membership can change lifetime sums. Never add yield to solar generation. Daily values wait for samples from the same Home Assistant local date. Device reset times may still differ.

Each inverter supplies its own set of PV inputs. A user-disabled spare channel is excluded on integration setup. Reload after changing which strings are enabled. Keep all connected channels enabled. A missing or invalid reading on an included input prevents a partial total. The H3 Smart profile exposes up to four channels and H3 Pro up to six. Selecting the meter on these models identifies the master only. The H3 Manager 1.97 register mapping remains limited to the original H3.

Household load remains the single master reading. Never add duplicate shared meter readings. Enabling site sensors does not edit grid totals, long-term statistics or the Energy Dashboard. The separate [Energy Dashboard option](../README.md#energy-dashboard-1176) can add individual inverter sources. Keep existing Energy dashboard sources until the counters have been verified. Compare both inverters under production against a separate reference before relying on PV or AC sums. Verify daily and lifetime deltas and day rollover separately.

## H3 Classic PV measurements

On each H3 Classic with the current profile, the connection probe reads manager register 30018 (BCD). From 1.93, PV1 and PV2 use 39070–39073 for voltage and current and 39279–39282 for signed high-word-first string power. Older, unknown and explicitly pre-1.80 profiles keep the legacy map. A map switch clears the readings until the next successful poll. With automatic polling off, refresh twice after connecting. Existing IDs and accumulated energy remain in place. Historical undercounting is not corrected.

The inverter and site totals use the string readings. With manager 1.97 on a parallel H3-10.0-E and H3-8.0-E, the three low-light pairs measured 151 + 108, 141 + 107 and 145 + 111 W. The old PV1 register reported only 69, 51 and 62 W on the first unit and zero on the second. MPPT1 tracked each new string within 5 W. Full production and daily energy still need field validation.

Optional diagnostics (disabled by default) expose MPPT1 and MPPT2 power at 39329–39330 and 39333–39334, and PV Input Power Register at 39118–39119. The latter also returned zero during production. These three measurements are excluded from totals. The [experimental register reference by partxxx](https://github.com/partxxx/foxess_modbus_V1.05.04.00/blob/hacs-install/docs/unified-map-entities.md) documents the alternative map. PV register selection has no effect on control settings. See the [hardware matrix](compatibility.md) for the separate optional controls.
