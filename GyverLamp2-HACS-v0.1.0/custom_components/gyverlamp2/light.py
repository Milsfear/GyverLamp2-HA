"""Optimistic power controls; original firmware does not report power."""
from homeassistant.components.light import ColorMode, LightEntity
from .entity import LampEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([GyverLampLight(entry, "light")])


class GyverLampLight(LampEntity, LightEntity):
    _attr_name = None
    _attr_icon = "mdi:lava-lamp"
    _attr_supported_color_modes = {ColorMode.ONOFF}
    _attr_color_mode = ColorMode.ONOFF
    _attr_assumed_state = True

    @property
    def is_on(self):
        return self.client.power

    async def async_turn_on(self, **kwargs):
        await self.async_send(1)

    async def async_turn_off(self, **kwargs):
        await self.async_send(0)
