"""Optional auto-rotation control."""
from homeassistant.components.switch import SwitchEntity
from .const import MODE_EXTENDED
from .entity import ExtendedEntity


async def async_setup_entry(hass, entry, async_add_entities):
    if entry.runtime_data.mode == MODE_EXTENDED:
        async_add_entities([Rotation(entry, "rotation")])


class Rotation(ExtendedEntity, SwitchEntity):
    _attr_translation_key = "rotation"
    _attr_icon = "mdi:repeat"

    @property
    def is_on(self):
        state = self.client.extended
        return state.rotation if state else None

    async def async_turn_on(self, **kwargs):
        await self.async_extended("rotation", 1)

    async def async_turn_off(self, **kwargs):
        await self.async_extended("rotation", 0)
