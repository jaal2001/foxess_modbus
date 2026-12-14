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

[Migration, updates and rollback](docs/migration.md) · [Changelog](CHANGELOG.md) · [Compatibility review](docs/compatibility.md)

This is [jaal2001's fork](https://github.com/jaal2001/foxess_modbus) of [Nathan Marlor's integration](https://github.com/nathanmarlor/foxess_modbus). Report issues with this fork [here](https://github.com/jaal2001/foxess_modbus/issues).

### New installations

1. In Home Assistant, open **Settings → Marketplace → Add from link** and enter `jaal2001/foxess_modbus`. Connect GitHub if prompted.
2. Check the repository owner before installing. Restart Home Assistant after installation.
3. Go to **Settings → Devices & services → Add integration** and select **FoxESS - Modbus**.

### Existing installations

Both repositories use the same domain, `foxess_modbus`. If the [Marketplace](https://www.home-assistant.io/integrations/marketplace/) already manages the original, it will block installing the fork alongside it. Keep the existing configuration entry to preserve your setup.

For a manual test, back up Home Assistant and disable automatic updates for the original first. Extract the `foxess_modbus.zip` asset from [Releases][releases] into a temporary directory. Move the old integration folder outside `custom_components`, then put the extracted files in `config/custom_components/foxess_modbus/`. Check that `manifest.json` is directly inside that folder. Restart Home Assistant and verify your existing devices and energy sources. Manual replacement leaves Marketplace ownership unchanged, so an upstream update can overwrite the fork.

To add another inverter later, go to Settings > Devices and Services > FoxESS - Modbus > Configure > Add another inverter. If you have more than one inverter, you can remove one from the same menu. Your other inverters and their entities are left unchanged.

### Home Assistant 2026.12 and Beta 8

Create a full Home Assistant backup before upgrading. Beta 8 updates legacy device identifiers in place. Restoring only the old integration directory does not restore the device registry. Keep the existing config entry. See the [compatibility review](docs/ha-2026-12.md).

Automatic polling follows the entry's system option. Disable it only when you want manual reads. Use `homeassistant.update_entity` on a register sensor to refresh its inverter or on the parallel PV power sensor to refresh both. The configured capacity is static. Live parallel totals still expire after three polling intervals without a fresh sample. Explicit register actions remain available to authorized callers.

Force Charge and Force Discharge require automatic polling. A reload clears the local request. An existing command may continue on the inverter until its watchdog expires. End forced operation before upgrading or switching polling off.

### Optional battery sensors in Beta 9

Under **Parallel system (preview)**, keep the site sensors enabled and enter each inverter's installed capacity. Only select **Disable eight battery and BMS sensors at 0 kWh** if zero means no battery is installed. This applies to either inverter at zero capacity. It affects battery SoC, SoH, temperature, minimum and maximum cell temperatures and voltages, and remaining energy. Automations depending on those sensors will stop receiving their states. Power sensors and the shared meter are unaffected.

Clear the option or set a positive capacity after adding a battery. Sensors disabled by the integration return with the same IDs. Manually disabled sensors stay disabled. Download diagnostics from the integration entry to check polling, device families, meter assignment and the option. Review the complete Home Assistant download before sharing it.

### H3 household power (beta)

In **Configure → Configure existing inverter → Advanced settings**, enable **Use H3 site meter (Manager 1.97)** only on the H3 physically connected to the meter. Leave this off on the slave, even if it reports the same total. This option is off by default and limited to one inverter per entry.

With the current H3 profile, the first poll checks Manager register 30018. Only 1.97 selects 31127 for total load and 31129/31131/31133 for R/S/T. Allow a second poll for the new readings. The existing phase IDs are preserved. Other versions keep the old phase mapping. Disable the option to revert. The new load power sensor measures kW. The existing load energy counter remains in kWh. Verify against an independent meter before relying on these readings.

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
