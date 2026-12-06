"""Preset navigation buttons."""
from homeassistant.components.button import ButtonEntity
from .entity import LampEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([LampButton(entry, "next", 5, "mdi:skip-next"), LampButton(entry, "previous", 4, "mdi:skip-previous")])


class LampButton(LampEntity, ButtonEntity):
    def __init__(self, entry, key, command, icon):
        super().__init__(entry, key)
        self._attr_translation_key = key
        self._attr_icon = icon
        self.command = command

    async def async_press(self):
        await self.async_send(self.command)
