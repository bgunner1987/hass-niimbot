"""Image platform for Niimbot.

Support for viewing last label printed or previewed.
"""

import logging
from typing import override

from homeassistant.components.image import ImageEntity, ImageEntityDescription
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .coordinator import NiimbotImageCoordinator
from .entity import device_info
from .types import NiimbotConfigEntry

_LOGGER = logging.getLogger(__name__)

# The image is pushed by the print action; nothing is fetched here.
PARALLEL_UPDATES = 0

LAST_LABEL_DESCRIPTION = ImageEntityDescription(
    key="last_label_made",
    translation_key="last_label_made",
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: NiimbotConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up image platform for Niimbot."""
    data = entry.runtime_data
    async_add_entities(
        [
            NiimbotImageEntity(
                hass, data.image_coordinator, LAST_LABEL_DESCRIPTION, data.address
            )
        ]
    )


class NiimbotImageEntity(CoordinatorEntity[NiimbotImageCoordinator], ImageEntity):
    """The last label printed or previewed."""

    _attr_content_type = "image/png"
    _attr_has_entity_name = True

    def __init__(
        self,
        hass: HomeAssistant,
        coordinator: NiimbotImageCoordinator,
        entity_description: ImageEntityDescription,
        unique_id: str,
    ) -> None:
        """Initialize Image entity."""
        CoordinatorEntity.__init__(self, coordinator)
        ImageEntity.__init__(self, hass)
        self.entity_description = entity_description
        self._attr_unique_id = f"{unique_id}_{entity_description.key}"
        # What the base class serves instead of calling `image`.
        self._cached_image, ble_data = coordinator.data
        self._attr_device_info = device_info(ble_data)

    @callback
    @override
    def _handle_coordinator_update(self) -> None:
        """Handle updated data from the coordinator."""
        _LOGGER.debug("Updated image data")
        self._cached_image = self.coordinator.data[0]
        self._attr_image_last_updated = dt_util.now()
        super()._handle_coordinator_update()
