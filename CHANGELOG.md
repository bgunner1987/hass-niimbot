# Changelog

## 5.1.0

Requires Home Assistant 2026.12.0 or later. Existing printers, entities, options and automations keep working.

### Fixed

- One damaged Bluetooth packet no longer blocks a kept connection until the next reconnect; the damaged bytes are skipped.
- A serial number or version the printer did not report is left empty instead of being shown as "None" on the device page. An existing "None" is replaced once the printer answers.
- Test page and calibration buttons appear as soon as the printer has been reached, not only after a reload, when it was off while Home Assistant started.
- A Bluetooth error on one printer no longer stops a print action for the remaining printers.
- A printer whose discovery was ignored can be added by hand again.
- A printer that is asleep is logged once at info level instead of as a warning on every start.
- The preview image is delivered as PNG, which it is.

### Changed

- Adding a printer connects to it once and shows an error in the form when that fails.
- The scan interval is no longer in the forms, as Home Assistant asks. A saved interval stays in use; new printers are polled every 10 minutes.
- Errors of the actions and controls are translated (English and Korean).
- Look up the printer's device per config entry (`async_get_device_by_connection`), as Home Assistant 2026.10 and later ask.

### Added

- Download diagnostics, without addresses, names, serial numbers and tag IDs.
- `quality_scale.yaml`, and tests that run the protocol code against a simulated printer.

## 5.0.1

- Sync with eigger/hass-niimbot 5.0.1, the original repository's current stable release.
  Its reworked Bluetooth session handling replaces this fork's own recovery fixes from 3.1.x.
- Keep this fork's `hacs.json`: the original's ZIP release download needs release assets that this fork does not publish.
- Leave out the original's dependency auto-merge, release and shared-standards update workflows; keep its read-only test and validation workflows.

## 3.1.3

- Log expected missing-BLE recovery activity at debug level instead of warning.
- Keep printer timeouts and unexpected communication errors visible as warnings.
- Preserve the bounded stale-connection cleanup and automatic reconnect behavior.
