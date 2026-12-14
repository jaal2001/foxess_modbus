# Security policy

Report issues affecting this fork privately to the maintainer. Use [GitHub private reporting](https://github.com/jaal2001/foxess_modbus/security/advisories/new) when available. If unavailable, open an issue requesting a private contact channel without including technical details. Never post credentials, plant identifiers, device serial numbers or unredacted logs.

Include the integration version, Home Assistant version, inverter model, firmware, adapter type and observed behavior. Use simulated devices to reproduce control problems. Do not exercise writes on a live installation for a report.

Raw register actions are intended for trusted administrators. Home Assistant internal actions without a user context are trusted, so restrict access to scripts and automations that call them. Isolate Modbus adapters from untrusted networks. Only allow access from authorized clients. Verify downloaded release archives with the accompanying SHA-256 file. A checksum detects corruption, but does not authenticate the publisher.
