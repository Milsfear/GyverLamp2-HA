"""Send a temporary ASCII message; value is the last request, not telemetry."""
from homeassistant.components.text import TextEntity
from .const import MODE_EXTENDED
from .entity import ExtendedEntity


async def async_setup_entry(hass, entry, async_add_entities):
    if entry.runtime_data.mode == MODE_EXTENDED:
        async_add_entities([Message(entry, "message")])


class Message(ExtendedEntity, TextEntity):
    _attr_translation_key = "message"
    _attr_icon = "mdi:message-text-outline"
    _attr_native_min = 1
    _attr_native_max = 48
    _attr_native_pattern = r"[A-Za-z0-9 .:+!?/_-]+"
    _attr_assumed_state = True

    @property
    def native_value(self):
        return self.client.last_text

    async def async_set_value(self, value):
        await self.async_extended("text", value)
