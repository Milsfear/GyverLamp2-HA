"""Optional preset selection when the user supplies the actual preset count."""
from homeassistant.components.select import SelectEntity
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
from .const import CONF_MONITOR, CONF_PRESET_COUNT
from .entity import LampEntity


async def async_setup_entry(hass, entry, async_add_entities):
    if entry.data[CONF_MONITOR] and entry.data[CONF_PRESET_COUNT]:
        async_add_entities([PresetSelect(entry)])


class PresetSelect(LampEntity, SelectEntity):
    _attr_translation_key = "preset"
    _attr_icon = "mdi:format-list-numbered"

    def __init__(self, entry):
        super().__init__(entry, "preset")
        self._attr_options = [str(n) for n in range(1, entry.data[CONF_PRESET_COUNT] + 1)]

    @property
    def current_option(self):
        value = str(self.client.preset)
        return value if value in self.options else None

    async def async_select_option(self, option):
        try:
            await self.client.select_preset(int(option), len(self.options), dt_util.now)
        except OSError as err:
            raise HomeAssistantError(str(err)) from err
