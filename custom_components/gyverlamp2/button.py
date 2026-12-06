"""Preset navigation buttons."""
from homeassistant.components.button import ButtonEntity
from .entity import LampEntity
from .const import MODE_EXTENDED
from homeassistant.exceptions import HomeAssistantError


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([LampButton(entry, "next", 5, "mdi:skip-next"), LampButton(entry, "previous", 4, "mdi:skip-previous")])


class LampButton(LampEntity, ButtonEntity):
    def __init__(self, entry, key, command, icon):
        super().__init__(entry, key)
        self._attr_translation_key = key
        self._attr_icon = icon
        self.command = command

    async def async_press(self):
        if self.client.mode == MODE_EXTENDED:
            state = self.client.extended
            if state is None:
                raise HomeAssistantError("No extended firmware state received")
            target = (state.preset - 1 + (1 if self.command == 5 else -1)) % state.count + 1
            await self.async_extended("preset", target)
        else:
            await self.async_send(self.command)
