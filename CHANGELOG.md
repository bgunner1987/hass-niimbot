# Changelog

## 5.0.1

- Sync with eigger/hass-niimbot 5.0.1, the original repository's current stable release.
  Its reworked Bluetooth session handling replaces this fork's own recovery fixes from 3.1.x.
- Keep this fork's `hacs.json`: the original's ZIP release download needs release assets that this fork does not publish.
- Leave out the original's dependency auto-merge, release and shared-standards update workflows; keep its read-only test and validation workflows.

## 3.1.3

- Log expected missing-BLE recovery activity at debug level instead of warning.
- Keep printer timeouts and unexpected communication errors visible as warnings.
- Preserve the bounded stale-connection cleanup and automatic reconnect behavior.
