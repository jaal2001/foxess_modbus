# Parallel H3 preview

The preview supports a pair of H3, H3 Smart or H3 Pro inverters with a shared meter. Installations stay unchanged unless you enable the preview. Configure the meter on the physical master first. Under **Configure → Parallel system (preview)** confirm both devices and enter the nominal battery capacity at each inverter in kWh. Enter zero for an inverter without a battery. Reconfigure after changing group membership or removing the master meter selection.

The **FoxESS Parallel System** device uses existing native measurements. Display unit changes and entity renames do not change the calculation. Keep source entities enabled. A missing measurement, a controller disconnect or three poll intervals without a complete sample makes the affected total unavailable. The two devices poll independently. The latest complete samples can differ in time.

| Measurement                 | Calculation                                                                 |
| --------------------------- | --------------------------------------------------------------------------- |
| Solar power (preview)       | Enabled PV string powers across both inverters                                             |
| Inverter AC power (preview) | Signed R, S and T from each inverter                                        |
| Charge and discharge power  | Separate sums across installed batteries                                    |
| Battery capacity            | Sum of configured nominal capacities                                        |
| Battery state of charge     | Sum of capacity times SoC divided by total capacity                         |
| Estimated stored energy     | Sum of nominal kWh times fractional SoC, before reserves, losses and ageing |

With one 8.64 kWh battery at 8%, the system reports 8% and an estimated 0.6912 kWh. Only the battery host is required for these readings. With no batteries, the two power readings and four solar and yield counters remain. SoC and stored energy require an inverter-level SoC on every battery host. The preview does not guess the split of battery capacity between multiple banks.

## Energy counters and strings

Beta 11 adds today and lifetime kWh values for solar generation, yield, charging and discharging. Solar and yield each use both inverters. Battery counters and power use only inverters with positive configured capacity. These are sums of device counters, including any history before pairing. Changing battery membership can change lifetime sums. Never add yield to solar generation. Daily values wait for samples from the same Home Assistant local date. Device reset times may still differ.

Each inverter supplies its own set of PV inputs. A user-disabled spare channel is excluded on integration setup. Reload after changing which strings are enabled. Keep all connected channels enabled. A missing or invalid reading on an included input prevents a partial total. The H3 Smart profile exposes up to four channels and H3 Pro up to six. Selecting the meter on these models identifies the master only. The H3 Manager 1.97 register mapping remains limited to the original H3.

Household load remains the single master reading. Never add duplicate shared meter readings. Grid totals, long-term statistics and energy dashboard changes are excluded. The new counters are preview readings. Keep existing Energy dashboard sources until the counters have been verified. Compare both inverters under production against a separate reference before relying on PV or AC sums. Verify daily and lifetime deltas and day rollover separately.
