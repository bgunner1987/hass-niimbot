"""The Niimbot BLE integration."""

import importlib
import logging
from typing import Any

from bleak_retry_connector import close_stale_connections_by_address

from homeassistant.const import CONF_SCAN_INTERVAL, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .cloud import LabelCloudLookup
from .const import (
    CONF_KEEP_CONNECTION,
    CONF_USE_CLOUD_LABEL_INFO,
    CONF_USE_SOUND,
    DEFAULT_KEEP_CONNECTION,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_USE_CLOUD_LABEL_INFO,
    DOMAIN,
)
from .coordinator import NiimbotCoordinator, NiimbotImageCoordinator
from .data import NiimbotRuntimeData
from .entity import async_sync_device_registry
from .niimprint import NiimbotDevice
from .services import async_setup_services
from .types import NiimbotConfigEntry

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.IMAGE,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]

_LOGGER = logging.getLogger(__name__)

# Config-entry only: a `niimbot:` YAML section is rejected at startup.
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up domain services once for this Home Assistant instance."""
    async_setup_services(hass)
    await _async_setup_llm_api(hass)
    return True


async def _async_setup_llm_api(hass: HomeAssistant) -> None:
    """Offer the AI agent tools when this Home Assistant can.

    `homeassistant.helpers.llm` imports the conversation integration, whose
    requirements (hassil) are not installed everywhere. Printing must not depend
    on that, so the import is attempted here and skipped on failure.
    """
    try:
        llm_api = await hass.async_add_import_executor_job(
            importlib.import_module, f"{__name__}.llm_api"
        )
    except ImportError as err:
        _LOGGER.info("AI agent tools are unavailable on this Home Assistant: %s", err)
        return
    llm_api.async_setup_llm_api(hass)


def _setting(entry: NiimbotConfigEntry, key: str, default: Any) -> Any:
    """Return a setting: the options win over what the setup form stored."""
    return entry.options.get(key, entry.data.get(key, default))


async def async_setup_entry(hass: HomeAssistant, entry: NiimbotConfigEntry) -> None:
    """Set up Niimbot BLE device from a config entry."""
    if (address := entry.unique_id) is None:
        raise ConfigEntryError(
            translation_domain=DOMAIN, translation_key="missing_address"
        )
    # None when the option is off, so no cloud-related object exists at all and
    # nothing can reach the network.
    cloud_lookup = (
        LabelCloudLookup(hass)
        if _setting(entry, CONF_USE_CLOUD_LABEL_INFO, DEFAULT_USE_CLOUD_LABEL_INFO)
        else None
    )
    await close_stale_connections_by_address(address)

    device = NiimbotDevice(
        address,
        keep_connection=bool(
            _setting(entry, CONF_KEEP_CONNECTION, DEFAULT_KEEP_CONNECTION)
        ),
        # Legacy option: only seeds the Connection Sound switch until get_sound works.
        connection_sound_seed=_setting(entry, CONF_USE_SOUND, True),
    )
    coordinator = NiimbotCoordinator(
        hass,
        entry,
        device,
        cloud_lookup,
        # No longer offered in the UI; an interval stored by an older version counts.
        scan_interval=float(_setting(entry, CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)),
    )

    try:
        # A battery printer is asleep most of the day: a failed first poll must not
        # block the setup, the entities show their last known values until it wakes.
        await coordinator.async_refresh()

        @callback
        def _sync_device_registry() -> None:
            """Update the device once the model, firmware and serial are known.

            That can be later than entity (device) creation, and through any path
            that updates coordinator data (poll, print, refresh, settings).
            """
            async_sync_device_registry(hass, coordinator.data, entry.entry_id)

        entry.async_on_unload(coordinator.async_add_listener(_sync_device_registry))
        entry.runtime_data = NiimbotRuntimeData(
            address=address,
            device=device,
            coordinator=coordinator,
            image_coordinator=NiimbotImageCoordinator(hass, entry, coordinator.data),
            cloud_lookup=cloud_lookup,
            cloud_tasks=coordinator.cloud_tasks,
        )
        await _async_setup_platforms(hass, entry)
    except BaseException:
        await coordinator.async_shutdown()
        raise


async def _async_setup_platforms(
    hass: HomeAssistant, entry: NiimbotConfigEntry
) -> None:
    """Set up the platforms; when that fails, remove those that did load."""
    try:
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except BaseException:
        await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
        raise


async def async_unload_entry(hass: HomeAssistant, entry: NiimbotConfigEntry) -> None:
    """Unload a config entry."""
    await hass.config_entries.async_unload_platforms_or_raise(entry, PLATFORMS)
    await entry.runtime_data.coordinator.async_shutdown()
