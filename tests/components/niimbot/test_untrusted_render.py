"""Errors of the sandboxed renderer reach the agent as Home Assistant errors."""

from unittest.mock import patch

import pytest
from homeassistant.exceptions import HomeAssistantError
from imagespec import RenderError

from custom_components.niimbot import untrusted_render

from .conftest import setup_entry

TEXT = [{"type": "text", "value": "Hi", "x": 0, "y": 0, "size": 10}]


async def test_a_refused_payload_starts_no_process(hass, enable_bluetooth):
    await setup_entry(hass)
    with (
        patch.object(untrusted_render, "get_sandbox") as sandbox,
        pytest.raises(HomeAssistantError, match="The payload was refused"),
    ):
        await untrusted_render.render_untrusted(hass, [{"type": "plot"}], 100, 50)
    sandbox.assert_not_called()


async def test_a_failed_render(hass, enable_bluetooth):
    await setup_entry(hass)
    with (
        patch.object(
            untrusted_render.Sandbox, "render", side_effect=RenderError("too slow")
        ),
        pytest.raises(HomeAssistantError, match="The payload was refused: too slow"),
    ):
        await untrusted_render.render_untrusted(hass, TEXT, 100, 50)
