"""GyverLamp2 integration."""
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady

from .client import LampClient
from .const import CONF_MONITOR, CONF_PRESET_COUNT

PLATFORMS = [Platform.LIGHT, Platform.BUTTON, Platform.SENSOR, Platform.BINARY_SENSOR, Platform.SELECT]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    client = LampClient(entry.data[CONF_HOST], entry.data[CONF_PORT], entry.data[CONF_MONITOR])
    try:
        await client.start()
    except OSError as err:
        raise ConfigEntryNotReady(f"Cannot open GyverLamp2 UDP socket: {err}") from err
    entry.runtime_data = client
    try:
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except BaseException:
        client.close()
        raise
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    entry.runtime_data.close()
    return True
