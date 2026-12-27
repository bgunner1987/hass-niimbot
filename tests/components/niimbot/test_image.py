"""Load the image platform through the actual Home Assistant entry."""

from homeassistant.helpers import entity_registry as er

from .conftest import setup_entry, state_of


async def test_image_platform_loads_and_unloads(hass, enable_bluetooth):
    entry = await setup_entry(hass)
    registry = er.async_get(hass)
    entities = [
        entity
        for entity in er.async_entries_for_config_entry(registry, entry.entry_id)
        if entity.domain == "image" and entity.disabled_by is None
    ]
    assert entities
    assert all(hass.states.get(entity.entity_id) is not None for entity in entities)
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert all(
        hass.states.get(entity.entity_id).state == "unavailable" for entity in entities
    )


async def test_a_preview_becomes_the_image(hass, enable_bluetooth, hass_client):
    """The preview is served by the image entity and moves its timestamp."""
    import base64

    entry = await setup_entry(hass)
    before = state_of(hass, entry, "image", "last_label_made")
    response = await hass.services.async_call(
        "niimbot",
        "print",
        {"payload": [], "width": 64, "height": 16, "preview": True},
        blocking=True,
        return_response=True,
    )
    await hass.async_block_till_done()
    after = state_of(hass, entry, "image", "last_label_made")
    assert after.state != before.state

    client = await hass_client()
    served = await client.get(f"/api/image_proxy/{after.entity_id}")
    assert served.status == 200
    assert served.content_type == "image/png"
    encoded = response["image"].removeprefix("data:image/png;base64,")
    assert await served.read() == base64.b64decode(encoded)
