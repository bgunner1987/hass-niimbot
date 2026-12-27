"""Render the payload of the print action to an image."""

from collections.abc import Iterable
from datetime import datetime
from pathlib import Path
from typing import Any

from imagespec import RenderContext, RenderError, render
from PIL import Image

from homeassistant.components.recorder.history import get_significant_states
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError

from .const import DOMAIN

DEFAULT_RENDER_WIDTH = 400


def _make_context(
    hass: HomeAssistant, *, default_font: str, palette: list[str]
) -> RenderContext:
    def font_resolver(name: str) -> str | None:
        """Find a font by file name: the integration's, then /config/www/fonts."""
        base_name = Path(name).name
        for directory in (
            Path(__file__).with_name("fonts"),
            Path(hass.config.path("www/fonts")),
        ):
            if (path := directory / base_name).exists():
                return str(path)
        return None

    def history_provider(
        entity_ids: Iterable[str], start: datetime, end: datetime | None
    ) -> Any:
        return get_significant_states(
            hass,
            start_time=start,
            entity_ids=list(entity_ids),
            significant_changes_only=False,
            minimal_response=True,
            no_attributes=False,
        )

    return RenderContext(
        font_resolver=font_resolver,
        history_provider=history_provider,
        default_font=default_font,
        palette=palette,
    )


def render_image(
    entity_id: str,
    service: ServiceCall,
    hass: HomeAssistant,
    defaults: dict[str, int] | None = None,
) -> Image.Image:
    """Render a label image from the print service payload.

    ``defaults`` supplies width/height/rotate when the service call omits them
    (typically from a successful cloud label lookup).
    """
    options = {
        "width": DEFAULT_RENDER_WIDTH,
        "height": 240,
        "rotate": 0,
        **(defaults or {}),
    }
    options.update({key: service.data[key] for key in options if key in service.data})
    try:
        return render(
            payload=service.data.get("payload", ""),
            width=options["width"],
            height=options["height"],
            rotate=options["rotate"],
            rotate_mode="image",  # label printer: variable size, drawing rotates
            background=service.data.get("background", "white"),
            dither=False,
            context=_make_context(
                hass, default_font="ppb.ttf", palette=["black", "white"]
            ),
        )
    except RenderError as err:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="render_failed",
            translation_placeholders={"error": str(err)},
        ) from err
