"""Soptík Voice integration; no Home Assistant control tools are exposed."""
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from .bridge_client import BridgeClient, BridgeClientError, make_ssl_context
from .const import CONF_CERTIFICATE


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    context = await hass.async_add_executor_job(make_ssl_context, entry.data[CONF_CERTIFICATE])
    client = BridgeClient(async_get_clientsession(hass), entry.data["url"], entry.data["token"], context)
    try:
        await client.health()
    except BridgeClientError as error:
        if error.code == "unauthorized":
            raise ConfigEntryAuthFailed("Bridge authentication failed") from None
        raise ConfigEntryNotReady("Voice bridge is unavailable") from None
    entry.runtime_data = client
    await hass.config_entries.async_forward_entry_setups(entry, [Platform.CONVERSATION])
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, [Platform.CONVERSATION])
