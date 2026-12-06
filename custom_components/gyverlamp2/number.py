"""Optional firmware parameter controls with reported values."""
from homeassistant.components.number import NumberEntity, NumberMode
from .const import MODE_EXTENDED
from .entity import ExtendedEntity


async def async_setup_entry(hass, entry, async_add_entities):
    if entry.runtime_data.mode == MODE_EXTENDED:
        async_add_entities([Parameter(entry, key, low, high, icon) for key, low, high, icon in (
            ("speed", 0, 255, "mdi:speedometer"), ("scale", 0, 255, "mdi:resize"),
            ("hue", 0, 255, "mdi:palette"), ("temperature", -80, 80, "mdi:thermometer"))])


class Parameter(ExtendedEntity, NumberEntity):
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX

    def __init__(self, entry, key, low, high, icon):
        super().__init__(entry, key)
        self.key = key
        self._attr_translation_key = key
        self._attr_native_min_value = low
        self._attr_native_max_value = high
        self._attr_icon = icon
        if key == "temperature":
            self._attr_native_unit_of_measurement = "°C"

    @property
    def native_value(self):
        state = self.client.extended
        return getattr(state, self.key) if state else None

    async def async_set_native_value(self, value):
        await self.async_extended(self.key, round(value))
