"""Configure by IPv4 address and UDP port; verify via passive heartbeat."""
import asyncio
from ipaddress import IPv4Address
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PORT
from .client import LampClient
from .const import DOMAIN, DEFAULT_NAME, DEFAULT_PORT, CONF_MONITOR, CONF_PRESET_COUNT, MAX_PRESETS


class GyverLamp2ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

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
