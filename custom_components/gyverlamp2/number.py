"""Optional firmware parameter controls with reported values."""
from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.exceptions import HomeAssistantError
from .const import MODE_EXTENDED
from .entity import ExtendedEntity


async def async_setup_entry(hass, entry, async_add_entities):
    if entry.runtime_data.mode == MODE_EXTENDED:
        async_add_entities([Parameter(entry, key, low, high, icon) for key, low, high, icon in (
            ("speed", 0, 255, "mdi:speedometer"), ("scale", 0, 255, "mdi:resize"),
            ("hue", 0, 255, "mdi:palette"), ("brightness", 1, 100, "mdi:brightness-6"))] + [OffTimer(entry)])


class Parameter(ExtendedEntity, NumberEntity):
    _attr_native_step = 1
    _attr_mode = NumberMode.SLIDER

    def __init__(self, entry, key, low, high, icon):
        super().__init__(entry, key)
        self.key = key
        self._attr_translation_key = key
        self._attr_native_min_value = low
        self._attr_native_max_value = high
        self._attr_icon = icon
        if key == "brightness":
            self._attr_native_unit_of_measurement = "%"

    @property
    def native_value(self):
        state = self.client.extended
        if state is None:
            return None
        value = getattr(state, self.key)
        return max(1, round(value * 100 / 255)) if self.key == "brightness" else value

    async def async_set_native_value(self, value):
        try:
            self.client.queue_parameter(self.key, round(value * 255 / 100) if self.key == "brightness" else round(value))
        except (OSError, ValueError) as err:
            raise HomeAssistantError(str(err)) from err


class OffTimer(ExtendedEntity, NumberEntity):
    _attr_translation_key = "off_timer"
    _attr_icon = "mdi:timer-outline"
    _attr_native_min_value = 0
    _attr_native_max_value = 1440
    _attr_native_step = 1
    _attr_native_unit_of_measurement = "min"
    _attr_mode = NumberMode.BOX

    def __init__(self, entry):
        super().__init__(entry, "off_timer")

    @property
    def available(self):
        return super().available and self.client.diagnostic is not None

    @property
    def native_value(self):
        return self.client.diagnostic.timer if self.client.diagnostic else None

    async def async_set_native_value(self, value):
        if not self.available:
            raise HomeAssistantError("Requires firmware 0.2.3")
        if value and not self.client.power:
            raise HomeAssistantError("Turn the lamp on before setting the timer")
        await self.async_extended("timer", round(value))
