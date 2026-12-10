"""Configure by IPv4 address and UDP port; verify via passive heartbeat."""
import asyncio
from ipaddress import IPv4Address
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PORT
from .client import LampClient
from .alerts import AlertProfile, PROFILE_KEYS, EFFECTS, get_profile
from .const import preset_options
from .const import DOMAIN, DEFAULT_NAME, DEFAULT_PORT, CONF_MONITOR, CONF_PRESET_COUNT, MAX_PRESETS, CONF_PRESET_NAMES, CONF_MODE, MODE_STOCK, MODE_SLAVE, MODE_EXTENDED, settings


class GyverLamp2ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    @staticmethod
    def async_get_options_flow(config_entry):
        return LampOptionsFlow()

    async def async_step_user(self, user_input=None):
        errors = {}
        values = user_input or {}
        if user_input is not None:
            try:
                ip = IPv4Address(user_input[CONF_HOST].strip())
                if ip.is_unspecified or ip.is_multicast or ip.is_loopback or str(ip) == "255.255.255.255":
                    raise ValueError("Expected unicast LAN IPv4")
                user_input[CONF_HOST] = str(ip)
            except ValueError:
                errors[CONF_HOST] = "invalid_host"
            if not errors:
                await self.async_set_unique_id(f"{user_input[CONF_HOST]}:{user_input[CONF_PORT]}")
                self._abort_if_unique_id_configured()
                if user_input[CONF_MONITOR]:
                    client = LampClient(user_input[CONF_HOST], user_input[CONF_PORT])
                    try:
                        await client.start()
                        await asyncio.wait_for(client.online.wait(), timeout=6)
                    except (OSError, TimeoutError):
                        errors["base"] = "cannot_connect"
                    finally:
                        client.close()
                if not errors:
                    return self.async_create_entry(title=user_input[CONF_NAME], data=user_input)
        schema = vol.Schema({
            vol.Required(CONF_NAME, default=values.get(CONF_NAME, DEFAULT_NAME)): str,
            vol.Required(CONF_HOST, default=values.get(CONF_HOST, "")): str,
            vol.Required(CONF_PORT, default=values.get(CONF_PORT, DEFAULT_PORT)): vol.All(vol.Coerce(int), vol.Range(min=1, max=65535)),
            vol.Required(CONF_MONITOR, default=values.get(CONF_MONITOR, True)): bool,
            vol.Required(CONF_PRESET_COUNT, default=values.get(CONF_PRESET_COUNT, 0)): vol.All(vol.Coerce(int), vol.Range(min=0, max=MAX_PRESETS)),
        })
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)


class LampOptionsFlow(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        if settings(self.config_entry).get(CONF_MODE, MODE_STOCK) != MODE_EXTENDED:
            return await self.async_step_general(user_input)
        return self.async_show_menu(step_id="init", menu_options=["general", *[f"alert_{k}" for k in PROFILE_KEYS]])

    async def async_step_general(self, user_input=None):
        from homeassistant.helpers import selector
        errors = {}
        values = settings(self.config_entry)
        if user_input is not None:
            values = {**values, **user_input}
            if values[CONF_MODE] == MODE_EXTENDED and not values[CONF_MONITOR]:
                errors[CONF_MONITOR] = "monitor_required"
            elif len(values.get(CONF_PRESET_NAMES, "").splitlines()) > MAX_PRESETS:
                errors[CONF_PRESET_NAMES] = "too_many_names"
            else:
                return self.async_create_entry(title="", data={**self.config_entry.options, **user_input})
        return self.async_show_form(step_id="general", errors=errors, data_schema=vol.Schema({
            vol.Required(CONF_MONITOR, default=values[CONF_MONITOR]): bool,
            vol.Required(CONF_PRESET_COUNT, default=values[CONF_PRESET_COUNT]): vol.All(vol.Coerce(int), vol.Range(min=0, max=MAX_PRESETS)),
            vol.Optional(CONF_PRESET_NAMES, default=values.get(CONF_PRESET_NAMES, "")): selector.TextSelector(selector.TextSelectorConfig(multiline=True)),
            vol.Required(CONF_MODE, default=values.get(CONF_MODE, MODE_STOCK)): selector.SelectSelector(selector.SelectSelectorConfig(options=[MODE_STOCK, MODE_SLAVE, MODE_EXTENDED], translation_key="control_mode")),
        }))


    async def _alert_form(self, profile, user_input=None):
        from homeassistant.helpers import selector
        errors = {}
        values = settings(self.config_entry)
        current = get_profile(self.config_entry.options, profile)
        client = getattr(self.config_entry, "runtime_data", None)
        count = client.extended.count if client and client.extended else values.get(CONF_PRESET_COUNT, 0)
        # Keep a stored but no longer present preset visible; it cannot be activated.
        count = max(1, count, current.preset)
        presets = [{"value": str(i), "label": label}
                   for i, label in enumerate(preset_options(self.config_entry, count), 1)]
        rgb = [(current.rgb >> 16) & 255, (current.rgb >> 8) & 255, current.rgb & 255]
        defaults = dict(alert_effect=EFFECTS[current.effect], alert_rgb=rgb,
                        alert_brightness=current.brightness, alert_rate=current.rate / 10,
                        alert_duration=current.duration, alert_preset=str(current.preset))
        if user_input is not None:
            defaults.update(user_input)
            try:
                r, g, b = map(int, user_input["alert_rgb"])
                if not all(0 <= v <= 255 for v in (r, g, b)):
                    raise ValueError("RGB out of range")
                new = AlertProfile(EFFECTS.index(user_input["alert_effect"]), (r << 16) | (g << 8) | b,
                                   round(user_input["alert_brightness"]), round(user_input["alert_rate"] * 10),
                                   round(user_input["alert_duration"]), int(user_input["alert_preset"]))
            except (ValueError, KeyError, TypeError):
                errors["base"] = "invalid_alert"
            else:
                if new.effect == 4 and client and client.extended and new.preset > client.extended.count:
                    errors["alert_preset"] = "invalid_alert_preset"
                else:
                    options = dict(self.config_entry.options)
                    profiles = dict(options.get("alert_profiles", {}))
                    profiles[PROFILE_KEYS[profile - 1]] = new.as_dict()
                    options["alert_profiles"] = profiles
                    return self.async_create_entry(title="", data=options)
        def slider(low, high, step, unit):
            return selector.NumberSelector(selector.NumberSelectorConfig(
                min=low, max=high, step=step, unit_of_measurement=unit, mode=selector.NumberSelectorMode.SLIDER))
        return self.async_show_form(step_id=f"alert_{PROFILE_KEYS[profile - 1]}", errors=errors, data_schema=vol.Schema({
            vol.Required("alert_effect", default=defaults["alert_effect"]): selector.SelectSelector(selector.SelectSelectorConfig(options=list(EFFECTS), translation_key="alert_effect")),
            vol.Required("alert_rgb", default=defaults["alert_rgb"]): selector.ColorRGBSelector(),
            vol.Required("alert_brightness", default=defaults["alert_brightness"]): slider(1, 100, 1, "%"),
            vol.Required("alert_rate", default=defaults["alert_rate"]): slider(0.2, 2, 0.1, "Hz"),
            vol.Required("alert_duration", default=defaults["alert_duration"]): slider(0, 600, 1, "s"),
            vol.Required("alert_preset", default=defaults["alert_preset"]): selector.SelectSelector(selector.SelectSelectorConfig(options=presets)),
        }))

    async def async_step_alert_critical(self, user_input=None):
        return await self._alert_form(1, user_input)

    async def async_step_alert_warning(self, user_input=None):
        return await self._alert_form(2, user_input)

    async def async_step_alert_info(self, user_input=None):
        return await self._alert_form(3, user_input)

    async def async_step_alert_success(self, user_input=None):
        return await self._alert_form(4, user_input)

    async def async_step_alert_custom(self, user_input=None):
        return await self._alert_form(5, user_input)
