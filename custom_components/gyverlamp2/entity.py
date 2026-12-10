"""Shared device identity and push updates."""
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
from .const import DOMAIN


class LampEntity(Entity):
    _attr_should_poll = False
    _attr_has_entity_name = True

    def __init__(self, entry, suffix):
        self.client = entry.runtime_data
        self._attr_unique_id = f"{entry.entry_id}_{suffix}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=entry.title,
            manufacturer="AlexGyver (DIY)",
            model="GyverLamp2",
            configuration_url=f"http://{self.client.host}/update" if self.client.mode == "extended" else None,
        )

    @property
    def available(self):
        return self.client.available

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.async_on_remove(self.client.subscribe(self.async_write_ha_state))

    async def async_send(self, command):
        try:
            await self.client.send(command, dt_util.now)
        except OSError as err:
            raise HomeAssistantError(f"GyverLamp2 UDP send failed: {err}") from err


    async def async_extended(self, command, value):
        try:
            await self.client.send_extended(command, value)
        except (OSError, ValueError) as err:
            raise HomeAssistantError(str(err)) from err


class ExtendedEntity(LampEntity):
    @property
    def available(self):
        return super().available and self.client.extended is not None
