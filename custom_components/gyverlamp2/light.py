"""Stock optimistic power; opt-in slave brightness or extension telemetry."""
from homeassistant.components.light import ATTR_BRIGHTNESS, ATTR_HS_COLOR, ColorMode, LightEntity
from homeassistant.exceptions import HomeAssistantError
from .entity import LampEntity, ExtendedEntity
from .const import MODE_STOCK, MODE_EXTENDED


async def async_setup_entry(hass, entry, async_add_entities):
    entities = [GyverLampLight(entry, "light")]
    if entry.runtime_data.mode == MODE_EXTENDED:
        entities.append(EffectColor(entry))
    async_add_entities(entities)


class GyverLampLight(LampEntity, LightEntity):
    _attr_name = None
    _attr_icon = "mdi:lava-lamp"

    def __init__(self, entry, suffix):
        super().__init__(entry, suffix)
        mode = ColorMode.ONOFF if self.client.mode == MODE_STOCK else ColorMode.BRIGHTNESS
        self._attr_supported_color_modes = {mode}
        self._attr_color_mode = mode
        self._attr_assumed_state = self.client.mode != MODE_EXTENDED

    @property
    def available(self):
        return super().available and (self.client.mode != MODE_EXTENDED or self.client.extended is not None)

    @property
    def is_on(self):
        return self.client.power

    @property
    def brightness(self):
        return self.client.brightness

    async def async_turn_on(self, **kwargs):
        brightness = kwargs.get(ATTR_BRIGHTNESS)
        try:
            if brightness is not None and self.client.mode != MODE_STOCK:
                self.client.queue_parameter("brightness", max(1, brightness))
            if self.client.mode == MODE_EXTENDED:
                if self.client.power is not True:
                    await self.async_extended("power", 1)
            else:
                await self.async_send(1)
        except (OSError, ValueError) as err:
            raise HomeAssistantError(str(err)) from err

    async def async_turn_off(self, **kwargs):
        if self.client.mode == MODE_EXTENDED:
            await self.async_extended("power", 0)
        else:
            await self.async_send(0)


class EffectColor(ExtendedEntity, LightEntity):
    _attr_translation_key = "effect_color"
    _attr_icon = "mdi:palette"
    _attr_supported_color_modes = {ColorMode.HS}
    _attr_color_mode = ColorMode.HS

    def __init__(self, entry):
        super().__init__(entry, "effect_color")

    @property
    def available(self):
        d, s = self.client.diagnostic, self.client.extended
        return super().available and d is not None and s is not None and d.effect == 2 and d.preset == s.preset

    @property
    def is_on(self):
        return self.client.power

    @property
    def brightness(self):
        return self.client.brightness

    @property
    def hs_color(self):
        s = self.client.extended
        return (s.hue * 360 / 256, s.scale * 100 / 255) if s else None

    async def async_turn_on(self, **kwargs):
        if not self.available:
            raise HomeAssistantError("Select a preset using the Color effect")
        try:
            if ATTR_HS_COLOR in kwargs:
                hue, sat = kwargs[ATTR_HS_COLOR]
                packed = ((round(hue * 256 / 360) % 256) << 8) | max(0, min(255, round(sat * 255 / 100)))
                self.client.queue_parameter("color", packed)
            if ATTR_BRIGHTNESS in kwargs:
                self.client.queue_parameter("brightness", max(1, kwargs[ATTR_BRIGHTNESS]))
            if not self.client.power:
                await self.async_extended("power", 1)
        except (OSError, ValueError) as err:
            raise HomeAssistantError(str(err)) from err

    async def async_turn_off(self, **kwargs):
        if not self.available:
            raise HomeAssistantError("Select a preset using the Color effect")
        await self.async_extended("power", 0)
