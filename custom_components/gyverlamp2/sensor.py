"""Actual active preset reported by GL_ONL (one-based)."""
from homeassistant.components.sensor import SensorEntity, SensorDeviceClass, SensorStateClass
from homeassistant.helpers.entity import EntityCategory
from .const import CONF_MONITOR, MODE_EXTENDED, settings
from .entity import LampEntity, ExtendedEntity


async def async_setup_entry(hass, entry, async_add_entities):
    if settings(entry)[CONF_MONITOR]:
        async_add_entities([PresetSensor(entry, "current_preset")])
    if entry.runtime_data.mode == MODE_EXTENDED:
        async_add_entities([DiagnosticSensor(entry, key) for key in ("version", "rssi", "uptime")])


class PresetSensor(LampEntity, SensorEntity):
    _attr_translation_key = "current_preset"
    _attr_icon = "mdi:animation-play-outline"

    @property
    def native_value(self):
        return self.client.preset


class DiagnosticSensor(ExtendedEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, entry, key):
        super().__init__(entry, f"diag_{key}")
        self.key = key
        self._attr_translation_key = f"diag_{key}"
        if key == "rssi":
            self._attr_device_class = SensorDeviceClass.SIGNAL_STRENGTH
            self._attr_native_unit_of_measurement = "dBm"
            self._attr_state_class = SensorStateClass.MEASUREMENT
        elif key == "uptime":
            self._attr_device_class = SensorDeviceClass.DURATION
            self._attr_native_unit_of_measurement = "s"
        else:
            self._attr_icon = "mdi:chip"

    @property
    def available(self):
        return super().available and self.client.diagnostic is not None

    @property
    def native_value(self):
        return getattr(self.client.diagnostic, self.key) if self.client.diagnostic else None
