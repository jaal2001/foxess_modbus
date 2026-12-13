# FoxESS Modbus fork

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
