# Changelog

## Unreleased

- Look up the printer's device per config entry (`async_get_device_by_connection`) when syncing model, firmware and serial into the device registry. Home Assistant 2026.10+ logs a deprecation warning for the old `async_get_device` lookup and removes it in 2027.8; older releases keep using the old call (same fix as eigger/hass-niimbot#194).

## 5.0.1

- Sync with eigger/hass-niimbot 5.0.1, the original repository's current stable release.
  Its reworked Bluetooth session handling replaces this fork's own recovery fixes from 3.1.x.
- Keep this fork's `hacs.json`: the original's ZIP release download needs release assets that this fork does not publish.
- Leave out the original's dependency auto-merge, release and shared-standards update workflows; keep its read-only test and validation workflows.

## 3.1.3

- Log expected missing-BLE recovery activity at debug level instead of warning.
- Keep printer timeouts and unexpected communication errors visible as warnings.
- Preserve the bounded stale-connection cleanup and automatic reconnect behavior.
