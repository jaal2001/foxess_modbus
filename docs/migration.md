# Installing and updating an existing system

For a new installation, use the [README](../README.md). Existing installations use the same domain and directory as upstream. Never delete the configuration entry to switch repositories.

## Upgrading to 1.18.0b5

Home Assistant combines the device name and the entity label once. Existing user names, entity IDs and unique IDs stay in place. Automations that compare the displayed name as text may need updating. Prefer entity IDs for these comparisons.

Existing parallel power IDs keep the `_preview` suffix if they already have it. With default names, new installations use `sensor.foxess_parallel_system_solar_power` and `sensor.foxess_parallel_system_inverter_ac_power`. Keep your existing IDs to preserve dashboard references and history.

## Upgrading to 1.17.2

Keep the existing entry and take a full backup. Upgrades from 1.17.1 can migrate legacy device identifiers. A folder backup alone cannot reverse registry changes. Stop forced operation before updating. Check automations that use raw register actions or rely on forced operation resuming after communication failures.

From Beta 15, both H3 Classic export controls gain an experimental label. Existing IDs and choices are retained. If previously enabled, review any automations and disable these controls unless deliberately testing them. Read-only diagnostics remain available separately. Check the [compatibility matrix](compatibility.md) for field evidence and the [parallel system](parallel-system.md) before choosing dashboard sources.

## What has been tested

A manual replacement with v1.17.0 and a multi-inverter hardware test were reported successful on one installation. Automated tests cover configuration reloads, restarts, device and entity identity, rejected duplicates and optional retention after removal. They do not prove that every external consumer or historical statistic survived on your system.

The [Marketplace](https://www.home-assistant.io/integrations/marketplace/) refuses a second repository with the same installed domain. Manual replacement leaves the original update source in place. There is no verified in-place Marketplace ownership transfer. Do not edit Home Assistant storage files.

## Before changing files

1. Make a full Home Assistant backup and save a copy off the host. Include external databases in your separate backup plan. Record the current version and retain the original installation files.
2. Record device and entity IDs, energy dashboard sources, meter readings and active automations. Check TimescaleDB, Grafana and evcc baselines if used.
3. Disable automatic updates for the original repository. Schedule downtime while no forced charge or discharge is active. Pause external control automations during testing.
4. Download the **foxess_modbus.zip** asset for the desired [release](https://github.com/jaal2001/foxess_modbus/releases). Verify its SHA-256 against the release asset digest. Choose a beta only for deliberate testing.

## Manual replacement and updates

1. Extract the archive in an empty staging directory outside `custom_components`. Its root contains `manifest.json`. Check the domain and version before proceeding.
2. During the maintenance window, move the existing `config/custom_components/foxess_modbus` folder outside `custom_components`. Move the staged folder into its place. The final path must be `config/custom_components/foxess_modbus/manifest.json`. Do not mix versions.
3. Restart Home Assistant. Verify the existing entry loads, existing IDs and device links match, and readings update before adding hardware. Stop if Home Assistant asks for fresh setup.
4. Under **Settings → Devices & services → FoxESS - Modbus → Configure → Add another inverter**, enter the second adapter's actual protocol, host, port and slave ID. Use a distinct name and prefix. Check firmware profile and polling interval separately for each device.
5. Verify both devices after another restart. Check logs, statistics, automations and external consumers. Keep existing energy sources until shared meter values have been identified. Restore only the intended automations after verification.

For subsequent manual updates repeat the backup and replacement steps. Confirm the repository owner before accepting any Marketplace update.

## Rollback

Restore the matching pre-change backup if setup, data or IDs changed. A full restore can discard changes made since the backup. For a file-only rollback before configuration changes, restore the saved original folder during downtime and restart. Check the original configuration and dashboard against the baseline. Returning to upstream may remove management options added by this fork.
