"""GyverLamp2 integration."""
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import ConfigEntryNotReady, HomeAssistantError
from homeassistant.helpers import entity_registry as er

import voluptuous as vol
import yaml

from .client import LampClient
from .dashboard import build_card
from .const import CONF_MONITOR, CONF_MODE, MODE_STOCK, DOMAIN, settings

PLATFORMS = [Platform.LIGHT, Platform.BUTTON, Platform.SENSOR, Platform.BINARY_SENSOR, Platform.SELECT, Platform.NUMBER, Platform.SWITCH]


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Register a read-only action that produces a pasteable dashboard card."""
    async def dashboard_config(call: ServiceCall):
        entries = hass.config_entries.async_entries(DOMAIN)
        requested = call.data.get("config_entry_id")
        if requested:
            entries = [entry for entry in entries if entry.entry_id == requested]
        if len(entries) != 1:
            raise HomeAssistantError("Select exactly one GyverLamp2 integration entry")
        entry = entries[0]
        registry = er.async_get(hass)
        entities = {}
        prefix = f"{entry.entry_id}_"
        for item in er.async_entries_for_config_entry(registry, entry.entry_id):
            if item.platform != DOMAIN or item.disabled_by is not None or not item.unique_id.startswith(prefix):
                continue
            suffix = item.unique_id[len(prefix):]
            entities[(item.entity_id.split(".", 1)[0], suffix)] = (item.entity_id, item.name)
        language = call.data.get("language", hass.config.language).split("-")[0]
        card = build_card(entities, language)
        if not card["cards"]:
            raise HomeAssistantError("No enabled GyverLamp2 entities found")
        return {"yaml": yaml.safe_dump(card, allow_unicode=True, sort_keys=False), "card": card}

    hass.services.async_register(DOMAIN, "dashboard_config", dashboard_config,
        schema=vol.Schema({vol.Optional("config_entry_id"): str,
                           vol.Optional("language"): vol.In(("ru", "en"))}),
        supports_response=SupportsResponse.ONLY)
    return True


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
