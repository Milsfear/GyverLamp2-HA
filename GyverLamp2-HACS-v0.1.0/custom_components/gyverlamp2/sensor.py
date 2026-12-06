"""Actual active preset reported by GL_ONL (one-based)."""
from homeassistant.components.sensor import SensorEntity
from .const import CONF_MONITOR
from .entity import LampEntity


async def async_setup_entry(hass, entry, async_add_entities):
    if entry.data[CONF_MONITOR]:
        async_add_entities([PresetSensor(entry, "current_preset")])


class PresetSensor(LampEntity, SensorEntity):
    _attr_translation_key = "current_preset"
    _attr_icon = "mdi:animation-play-outline"

    @property
    def native_value(self):
        return self.client.preset
