# Parallel H3 preview

This draft supports a pair of H3 inverters with a shared meter. Installations stay unchanged unless you enable the preview. Configure the meter on the physical master first. Under **Configure → Parallel system (preview)** confirm both devices and enter the nominal battery capacity at each inverter in kWh. Enter zero for an inverter without a battery. Reconfigure after changing group membership or removing the master meter selection.

The **FoxESS Parallel System** device uses existing native measurements. Display unit changes and entity renames do not change the calculation. Keep source entities enabled. A missing measurement, a controller disconnect or three poll intervals without a complete sample makes the affected total unavailable. The two devices poll independently. The latest complete samples can differ in time.

| Measurement                 | Calculation                                                                 |
| --------------------------- | --------------------------------------------------------------------------- |
| Solar power (preview)       | PV1 and PV2 from both inverters                                             |
| Inverter AC power (preview) | Signed R, S and T from each inverter                                        |
| Charge and discharge power  | Separate sums across installed batteries                                    |
| Battery capacity            | Sum of configured nominal capacities                                        |
| Battery state of charge     | Sum of capacity times SoC divided by total capacity                         |
| Estimated stored energy     | Sum of nominal kWh times fractional SoC, before reserves, losses and ageing |

With one 8.64 kWh battery at 8%, the system reports 8% and an estimated 0.6912 kWh. Only the battery host is required for these readings. With no configured batteries only the two power sensors appear.

Household load remains the single master reading. Never add duplicate shared meter readings. Grid totals, solar energy counters, long-term statistics and energy dashboard changes are excluded. Compare both inverters under production against a separate reference before relying on PV or AC sums. Verify daily and lifetime deltas and day rollover separately.
