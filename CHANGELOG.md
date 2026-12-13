# FoxESS Modbus fork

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
