"""Diagnostics of a printer, safe to attach to a public issue."""

from typing import Any

from homeassistant.components.diagnostics import REDACTED, async_redact_data
from homeassistant.core import HomeAssistant

from .types import NiimbotConfigEntry

# What identifies the printer, its rolls or the radios of this home, and raw
# error texts, which can hold addresses.
TO_REDACT = {
    "address",
    "advertised_via",
    "disconnect_error",
    "error",
    "identifier",
    "label_sku",
    "name",
    "refresh_error",
    "ribbon_sku",
    "ribbon_tag_uuid",
    "serial_number",
    "tag_uuid",
    "via",
}


def _session(report: dict[str, Any] | None) -> dict[str, Any] | None:
    """Return a session report without the names of this home's radios."""
    if report is None:
        return None
    redacted: dict[str, Any] = async_redact_data(report, TO_REDACT)
    # The advice for a weak signal names the radio.
    if (cause := redacted.get("likely_cause")) and (via := report.get("via")):
        redacted["likely_cause"] = str(cause).replace(str(via), REDACTED)
    return redacted


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: NiimbotConfigEntry
) -> dict[str, Any]:
    """Return what the integration knows, without contacting the printer."""
    data = entry.runtime_data
    device = data.device
    coordinator = data.coordinator
    ble_data = coordinator.data
    interval = coordinator.update_interval
    return {
        "entry": {
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": async_redact_data(dict(entry.options), TO_REDACT),
        },
        "poll": {
            "last_update_success": coordinator.last_update_success,
            "interval_s": interval.total_seconds() if interval else None,
        },
        "printer": {
            "model": ble_data.model,
            "device_type": ble_data.devicetype,
            "hw_version": ble_data.hw_version,
            "sw_version": ble_data.sw_version,
            "heartbeat_variant": device.heartbeat_variant,
            "is_connected": device.is_connected,
            "is_printing": device.is_printing,
            "sensors": async_redact_data(ble_data.sensors, TO_REDACT),
        },
        "sessions": {
            "failures": device.reports.failures,
            "last": _session(device.reports.last),
            "last_print": _session(device.reports.of("print")),
            "last_failure": _session(device.reports.last_failure),
        },
        "cloud_lookup": {
            "enabled": data.cloud_lookup is not None,
            "status": device.cloud_lookup_state.get("status"),
        },
    }
