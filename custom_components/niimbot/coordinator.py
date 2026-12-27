"""Coordinators of the Niimbot integration: printer status and the last label image."""

import asyncio
from datetime import timedelta
import logging
from typing import TYPE_CHECKING, Any, override

from bleak.exc import BleakError
from blesession import SessionTrace, fallback_report

from homeassistant.components import bluetooth
from homeassistant.components.image import Image
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
    UpdateFailedUnreachable,
)
from homeassistant.util import dt as dt_util

from .cloud import LabelCloudLookup
from .const import DOMAIN, EMPTY_PNG, ImageAndBLEData
from .niimprint import BLEData, NiimbotDevice, PrinterError, PrinterTimeout
from .session_report import build_session_report

if TYPE_CHECKING:
    from .types import NiimbotConfigEntry

_LOGGER = logging.getLogger(__name__)


class NiimbotCoordinator(DataUpdateCoordinator[BLEData]):
    """Poll the printer over Bluetooth and look up the loaded label when allowed."""

    config_entry: NiimbotConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: NiimbotConfigEntry,
        device: NiimbotDevice,
        cloud_lookup: LabelCloudLookup | None,
        scan_interval: float,
    ) -> None:
        """Start from the device's empty data, so entities can load without a printer."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=scan_interval),
        )
        self.device = device
        self.cloud_lookup = cloud_lookup
        self.cloud_tasks: set[asyncio.Task[None]] = set()
        self.data = device.ble_data
        self._closed = False
        device.callback_session = self._publish_session_report

    @override
    async def _async_update_data(self) -> BLEData:
        """Get data from the printer."""
        ble_device = bluetooth.async_ble_device_from_address(
            self.hass, self.device.address
        )
        if ble_device is None:
            raise UpdateFailedUnreachable(
                translation_domain=DOMAIN, translation_key="update_not_visible"
            )

        try:
            data = await self.device.update_device(ble_device)
        except PrinterError as err:
            # The printer answered, with an error (a ConnectionError by its base).
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_printer_error",
                translation_placeholders={"error": err.code.name},
            ) from err
        except (BleakError, OSError, PrinterTimeout) as err:
            raise UpdateFailedUnreachable(
                translation_domain=DOMAIN,
                translation_key="update_unreachable",
                translation_placeholders={"error": type(err).__name__},
            ) from err
        except Exception as err:
            # A malformed reply can fail anywhere in the protocol code.
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
                translation_placeholders={"error": type(err).__name__},
            ) from err
        finally:
            # Fire roll-change events even when the rest of the poll failed
            # after RFID data was already applied.
            for event in self.device.pending_events:
                self.hass.bus.async_fire(event["event_type"], event["data"])
            self.device.pending_events.clear()

        self._start_label_lookup(data)
        return data

    @override
    async def async_shutdown(self) -> None:
        """Stop polling and label lookups, then release the Bluetooth connection."""
        if self._closed:
            return
        self._closed = True
        tasks = tuple(self.cloud_tasks)
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        await super().async_shutdown()
        await self.device.disconnect()

    @callback
    def _publish_session_report(
        self, operation: str, trace: SessionTrace, outcome: BaseException | None
    ) -> None:
        """Freeze this session's report once, then refresh the sensors.

        ``radio_facts`` reads RSSI and path count live, so rebuilding an older
        trace on a later poll would replace that session's radio with whatever
        the adapter sees now. Only the trace that just finished is rendered.
        Diagnostics must not mask the session's own outcome: a report that
        cannot be built is replaced by ``fallback_report`` so the session is
        still counted.
        """
        try:
            report = build_session_report(
                self.hass,
                self.device.address,
                operation=operation,
                trace=trace,
                exc=outcome,
            )
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug(
                "Building the session report failed (%s); using fallback",
                type(err).__name__,
            )
            report = fallback_report(operation, trace=trace, exc=outcome)
        else:
            _LOGGER.debug(
                "Session completed: operation=%s success=%s failed_stage=%s",
                operation,
                report.get("success"),
                report.get("failed_stage"),
            )
        # Before ``record``: it notifies the sensors, and Last Error's
        # attributes must already be this session's by then.
        if self.device.last_error_trace is trace:
            self.device.last_error_report = report
        self.device.reports.record(report)

    @callback
    def _start_label_lookup(self, data: BLEData) -> None:
        """Look the loaded label up in the background, once per barcode.

        Runs on the roll-change poll and on the first poll after startup, and is
        a no-op on every later poll for the same barcode.
        """
        if self.cloud_lookup is None:
            return
        barcode = data.sensors.get("label_sku")
        if (
            not isinstance(barcode, str)
            or not barcode
            or barcode == self.device.cloud_lookup_barcode
        ):
            return
        task = self.config_entry.async_create_background_task(
            self.hass,
            self._async_look_up_label(self.cloud_lookup, barcode),
            "Niimbot label lookup",
        )
        self.cloud_tasks.add(task)
        task.add_done_callback(self.cloud_tasks.discard)

    async def _async_look_up_label(
        self, cloud_lookup: LabelCloudLookup, barcode: str
    ) -> None:
        """Resolve a label barcode via the cloud catalogue and push the result.

        Runs as a background task so a slow or failed lookup never delays or
        fails the coordinator poll. Transient failures (timeout / non-200) leave
        the dedup marker clear so the next poll can retry; definitive misses and
        matches suppress further lookups for that barcode.
        """
        device = self.device
        request = {"barcode": barcode, "requested_at": dt_util.utcnow().isoformat()}
        # Claim the barcode while the request is in flight to avoid parallel
        # duplicate fetches from overlapping coordinator polls.
        device.cloud_lookup_barcode = barcode
        device.cloud_lookup_state = {"status": "pending", **request}
        self.async_update_listeners()

        state: dict[str, Any]
        try:
            info = await cloud_lookup.get(barcode)
        except Exception as err:  # noqa: BLE001 - never leave the sensor on pending
            _LOGGER.warning(
                "Cloud label lookup failed (%s); check network access and retry",
                type(err).__name__,
            )
            state = {"status": "error", **request, "error": type(err).__name__}
            self._finish_label_lookup(barcode, state)
            return

        if not cloud_lookup.last_result_definitive:
            state = {"status": "error", **request, "source": cloud_lookup.last_source}
            if cloud_lookup.last_error:
                state["error"] = cloud_lookup.last_error
        elif info:
            state = {
                "status": "found",
                **request,
                "source": cloud_lookup.last_source,
                **info,
            }
            device.cloud_label_attrs = {"barcode": barcode, **info}
        else:
            state = {
                "status": "not_found",
                **request,
                "source": cloud_lookup.last_source,
            }
            device.cloud_label_attrs = {}
        self._finish_label_lookup(barcode, state)

    @callback
    def _finish_label_lookup(self, barcode: str, state: dict[str, Any]) -> None:
        """Publish the lookup's outcome; the next poll retries a failed one."""
        device = self.device
        if state["status"] == "error" and device.cloud_lookup_barcode == barcode:
            device.cloud_lookup_barcode = None
        device.cloud_lookup_state = state
        self.async_update_listeners()


class NiimbotImageCoordinator(DataUpdateCoordinator[ImageAndBLEData]):
    """Hold the last label made; the print and preview actions push it."""

    config_entry: NiimbotConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: NiimbotConfigEntry, ble_data: BLEData
    ) -> None:
        """Start with an empty label."""
        super().__init__(hass, _LOGGER, config_entry=entry, name=f"{DOMAIN} image")
        self.data = (Image(content_type="image/png", content=EMPTY_PNG), ble_data)
