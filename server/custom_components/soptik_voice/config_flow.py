"""Configure the scoped bridge credential and its pinned certificate."""
import ssl
import probatio as p
from homeassistant import config_entries
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from .bridge_client import BridgeClient, BridgeClientError, make_ssl_context
from .const import CONF_CERTIFICATE, DOMAIN


class ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_reconfigure(self, user_input=None):
        """Update bridge connection without removing the entity or its pipeline."""
        entry = self._get_reconfigure_entry()
        errors = {}
        if user_input is not None:
            data = dict(entry.data)
            data.update(user_input)
            if not data.get("token"):
                data["token"] = entry.data["token"]
            try:
                context = await self.hass.async_add_executor_job(make_ssl_context, data[CONF_CERTIFICATE])
                client = BridgeClient(async_get_clientsession(self.hass), data["url"], data["token"], context)
                await client.health()
            except (ValueError, ssl.SSLError):
                errors["base"] = "invalid_certificate"
            except BridgeClientError as error:
                errors["base"] = "invalid_auth" if error.code == "unauthorized" else "cannot_connect"
            else:
                unique_id = data["url"].rstrip("/")
                if any(other.entry_id != entry.entry_id and other.unique_id == unique_id
                       for other in self.hass.config_entries.async_entries(DOMAIN)):
                    errors["base"] = "already_configured"
                else:
                    self.hass.config_entries.async_update_entry(entry, data=data, unique_id=unique_id)
                    await self.hass.config_entries.async_reload(entry.entry_id)
                    return self.async_abort(reason="reconfigure_successful")
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=p.Schema({
                p.Required("url", default=entry.data["url"]): str,
                p.Optional("token", default=""): selector.TextSelector({"type": "password"}),
                p.Required(CONF_CERTIFICATE, default=entry.data[CONF_CERTIFICATE]): selector.TextSelector({"multiline": True}),
            }), errors=errors,
        )

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                context = await self.hass.async_add_executor_job(make_ssl_context, user_input[CONF_CERTIFICATE])
                client = BridgeClient(async_get_clientsession(self.hass), user_input["url"], user_input["token"], context)
                await client.health()
            except (ValueError, ssl.SSLError):
                errors["base"] = "invalid_certificate"
            except BridgeClientError as error:
                errors["base"] = "invalid_auth" if error.code == "unauthorized" else "cannot_connect"
            else:
                await self.async_set_unique_id(user_input["url"].rstrip("/"))
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title="Soptík – hlas", data=user_input)
        return self.async_show_form(
            step_id="user",
            data_schema=p.Schema({
                p.Required("url", default="https://192.168.0.245:18790"): str,
                p.Required("token"): selector.TextSelector({"type": "password"}),
                p.Required(CONF_CERTIFICATE): selector.TextSelector({"multiline": True}),
            }), errors=errors,
        )
