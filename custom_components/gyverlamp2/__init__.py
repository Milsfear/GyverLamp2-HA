"""GyverLamp2 integration."""
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import entity_registry as er

from .client import LampClient
from .const import CONF_MONITOR, CONF_MODE, MODE_STOCK, DOMAIN, settings

PLATFORMS = [Platform.LIGHT, Platform.BUTTON, Platform.SENSOR, Platform.BINARY_SENSOR, Platform.SELECT, Platform.NUMBER, Platform.SWITCH]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    cfg = settings(entry)
    client = LampClient(cfg[CONF_HOST], cfg[CONF_PORT], cfg[CONF_MONITOR], cfg.get(CONF_MODE, MODE_STOCK))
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
    # Remove the two retired experimental entities, scoped to this config entry.
    registry = er.async_get(hass)
    for platform, suffix in (("number", "temperature"), ("text", "message")):
        entity_id = registry.async_get_entity_id(platform, DOMAIN, f"{entry.entry_id}_{suffix}")
        if entity_id:
            registry.async_remove(entity_id)
    entry.async_on_unload(entry.add_update_listener(_reload))
    return True


async def _reload(hass, entry):
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    entry.runtime_data.close()
    return True
