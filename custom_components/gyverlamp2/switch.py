"""Optional auto-rotation control."""
from homeassistant.components.switch import SwitchEntity
from .const import MODE_EXTENDED, preset_options
from .entity import ExtendedEntity
from .alerts import PROFILE_KEYS, EFFECTS, get_profile
from homeassistant.exceptions import HomeAssistantError


async def async_setup_entry(hass, entry, async_add_entities):
    if entry.runtime_data.mode == MODE_EXTENDED:
        async_add_entities([Rotation(entry, "rotation")] + [AlertSwitch(entry, i) for i in range(1, 6)])


class Rotation(ExtendedEntity, SwitchEntity):
    _attr_translation_key = "rotation"
    _attr_icon = "mdi:repeat"

    @property
    def is_on(self):
        state = self.client.extended
        return state.rotation if state else None

    async def async_turn_on(self, **kwargs):
        await self.async_extended("rotation", 1)

    async def async_turn_off(self, **kwargs):
        await self.async_extended("rotation", 0)


class AlertSwitch(ExtendedEntity, SwitchEntity):
    _attr_icon = "mdi:alarm-light-outline"

    def __init__(self, entry, profile):
        super().__init__(entry, f"alert_{PROFILE_KEYS[profile - 1]}")
        self.entry = entry
        self.profile = profile
        self._attr_translation_key = f"alert_{PROFILE_KEYS[profile - 1]}"

    @property
    def available(self):
        return super().available and self.client.alert is not None

    @property
    def is_on(self):
        return self.client.alert.profile == self.profile if self.client.alert else None

    @property
    def extra_state_attributes(self):
        # These are saved settings for the next start, not a claim about a
        # running alert (a test or a previous configuration can still be active).
        config = get_profile(self.entry.options, self.profile)
        attrs = {
            "configured_effect": EFFECTS[config.effect],
            "configured_color": f"#{config.rgb:06X}",
            "configured_brightness_pct": config.brightness,
            "configured_frequency_hz": config.rate / 10,
            "configured_duration_seconds": config.duration,
            "configured_preset": config.preset,
        }
        count = self.client.extended.count if self.client.extended else 0
        if config.preset <= count:
            attrs["configured_preset_name"] = preset_options(self.entry, count)[config.preset - 1]
        return attrs

    async def async_turn_on(self, **kwargs):
        try:
            await self.client.send_alert(self.profile, get_profile(self.entry.options, self.profile))
        except (OSError, ValueError) as err:
            raise HomeAssistantError(str(err)) from err

    async def async_turn_off(self, **kwargs):
        try:
            await self.client.send_alert(self.profile)
        except (OSError, ValueError) as err:
            raise HomeAssistantError(str(err)) from err
