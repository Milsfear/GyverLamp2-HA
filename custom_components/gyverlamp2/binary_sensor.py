"""Heartbeat connectivity (not power state)."""
from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from .const import CONF_MONITOR, settings
from .entity import LampEntity


async def async_setup_entry(hass, entry, async_add_entities):
    if settings(entry)[CONF_MONITOR]:
        async_add_entities([LampOnline(entry, "online")])


class LampOnline(LampEntity, BinarySensorEntity):
    _attr_translation_key = "online"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def available(self):
        return self.client.transport is not None

    @property
    def is_on(self):
        return self.client.online.is_set()
