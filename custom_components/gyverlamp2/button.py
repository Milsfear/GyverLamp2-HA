"""Preset navigation buttons."""
from homeassistant.components.button import ButtonEntity
from .entity import LampEntity, ExtendedEntity
from homeassistant.helpers.entity import EntityCategory
from homeassistant.components.button import ButtonDeviceClass
from .const import MODE_EXTENDED
from .alerts import PROFILE_KEYS, get_profile
from homeassistant.exceptions import HomeAssistantError


async def async_setup_entry(hass, entry, async_add_entities):
    entities = [LampButton(entry, "next", 5, "mdi:skip-next"), LampButton(entry, "previous", 4, "mdi:skip-previous")]
    if entry.runtime_data.mode == MODE_EXTENDED:
        entities.append(RestartButton(entry))
        entities.extend(AlertTestButton(entry, i) for i in range(1, 6))
    async_add_entities(entities)


class LampButton(LampEntity, ButtonEntity):
    def __init__(self, entry, key, command, icon):
        super().__init__(entry, key)
        self._attr_translation_key = key
        self._attr_icon = icon
        self.command = command

    async def async_press(self):
        if self.client.mode == MODE_EXTENDED:
            state = self.client.extended
            if state is None:
                raise HomeAssistantError("No extended firmware state received")
            target = (state.preset - 1 + (1 if self.command == 5 else -1)) % state.count + 1
            await self.async_extended("preset", target)
        else:
            await self.async_send(self.command)


class RestartButton(ExtendedEntity, ButtonEntity):
    _attr_translation_key = "restart"
    _attr_device_class = ButtonDeviceClass.RESTART
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, entry):
        super().__init__(entry, "restart")

    @property
    def available(self):
        return super().available and self.client.diagnostic is not None

    async def async_press(self):
        if not self.available:
            raise HomeAssistantError("Requires firmware 0.2.3")
        self.client.cancel_parameters()
        await self.async_extended("restart", 1)


class AlertTestButton(ExtendedEntity, ButtonEntity):
    _attr_icon = "mdi:alarm-light-outline"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, entry, profile):
        key = f"alert_test_{PROFILE_KEYS[profile - 1]}"
        super().__init__(entry, key)
        self.entry = entry
        self.profile = profile
        self._attr_translation_key = key

    @property
    def available(self):
        return super().available and self.client.alert is not None

    async def async_press(self):
        try:
            await self.client.send_alert(self.profile, get_profile(self.entry.options, self.profile), test=True)
        except (OSError, ValueError) as err:
            raise HomeAssistantError(str(err)) from err
