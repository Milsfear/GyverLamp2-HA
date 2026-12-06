"""Preset selector, preserving entity IDs and supporting custom aliases."""
from homeassistant.components.select import SelectEntity
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
from .const import CONF_MONITOR, CONF_PRESET_COUNT, CONF_MODE, MODE_EXTENDED, preset_options, settings
from .entity import LampEntity


async def async_setup_entry(hass, entry, async_add_entities):
    cfg = settings(entry)
    if cfg[CONF_MONITOR] and (cfg[CONF_PRESET_COUNT] or cfg.get(CONF_MODE) == MODE_EXTENDED):
        async_add_entities([PresetSelect(entry)])


class PresetSelect(LampEntity, SelectEntity):
    _attr_translation_key = "preset"
    _attr_icon = "mdi:format-list-numbered"

    def __init__(self, entry):
        super().__init__(entry, "preset")
        self.entry = entry

    @property
    def options(self):
        state = self.client.extended
        return preset_options(self.entry, state.count if state else settings(self.entry)[CONF_PRESET_COUNT])

    @property
    def current_option(self):
        n = self.client.preset
        return self.options[n - 1] if n and n <= len(self.options) else None

    @property
    def available(self):
        return super().available and (self.client.mode != MODE_EXTENDED or self.client.extended is not None)

    async def async_select_option(self, option):
        target = self.options.index(option) + 1
        if self.client.mode == MODE_EXTENDED:
            await self.async_extended("preset", target)
            return
        try:
            await self.client.select_preset(target, len(self.options), dt_util.now)
        except OSError as err:
            raise HomeAssistantError(str(err)) from err
