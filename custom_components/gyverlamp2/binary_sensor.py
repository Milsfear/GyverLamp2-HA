"""Heartbeat connectivity (not power state)."""
from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.const import EntityCategory
from .const import CONF_MONITOR, MODE_EXTENDED, settings
from .entity import LampEntity, ExtendedEntity


async def async_setup_entry(hass, entry, async_add_entities):
    if settings(entry)[CONF_MONITOR]:
        async_add_entities([LampOnline(entry, "online")])
    if entry.runtime_data.mode == MODE_EXTENDED:
        async_add_entities([AlertActive(entry, "alert_active")])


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


class AlertActive(ExtendedEntity, BinarySensorEntity):
    _attr_translation_key = "alert_active"
    _attr_icon = "mdi:alarm-light"

    @property
    def available(self):
        return super().available and self.client.alert is not None

    @property
    def is_on(self):
        return bool(self.client.alert.profile) if self.client.alert else None
