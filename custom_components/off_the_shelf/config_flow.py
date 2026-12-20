"""The steps for connecting to Off the Shelf."""

from collections.abc import Mapping
from typing import Any

import probatio

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_API_KEY, CONF_URL
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType

from .api import CannotConnect, KeyRefused, NeedsHttps, OffTheShelf, OffTheShelfError, Redirected, TooOld, clean_url
from .const import DOMAIN

KEY_FIELD = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
ERRORS: dict[type[OffTheShelfError], str] = {
    CannotConnect: "cannot_connect",
    KeyRefused: "invalid_auth",
    NeedsHttps: "needs_https",
    Redirected: "redirected",
    TooOld: "too_old",
}


class OffTheShelfConfigFlow(ConfigFlow, domain=DOMAIN):
    """Asks for the address and a key, and tries them."""

    async def _try(self, url: str, key: str) -> tuple[dict[str, Any], dict[str, str]]:
        """What Off the Shelf says about the key, or what to show as the problem."""
        try:
            address = clean_url(url)
        except ValueError:
            return {}, {CONF_URL: "invalid_url"}
        try:
            status = await OffTheShelf(async_get_clientsession(self.hass), address, key.strip()).status()
        except OffTheShelfError as err:
            return {}, {"base": ERRORS.get(type(err), "unknown")}
        # A key for everyone belongs to the household, not to whoever made it
        household = status.get("household")
        owner = {"id": household, "name": "Everyone"} if household else status["me"]
        return {"owner": owner, "data": {CONF_URL: address, CONF_API_KEY: key.strip()}}, {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Connect for the first time."""
        errors: dict[str, str] = {}
        if user_input is not None:
            found, errors = await self._try(user_input[CONF_URL], user_input[CONF_API_KEY])
            if not errors:
                await self.async_set_unique_id(found["owner"]["id"])
                self._abort_if_unique_id_configured(updates=found["data"])
                return self.async_create_entry(title=found["owner"]["name"], data=found["data"])
        return self._form("user", user_input or {}, errors)

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Change the address or the key."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            found, errors = await self._try(user_input[CONF_URL], user_input[CONF_API_KEY])
            if not errors:
                await self.async_set_unique_id(found["owner"]["id"])
                self._abort_if_unique_id_mismatch(reason="someone_else")
                return self.async_update_reload_and_abort(entry, data=found["data"])
        return self._form("reconfigure", user_input or {CONF_URL: entry.data[CONF_URL]}, errors)

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """The key stopped working."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for a new key."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            found, errors = await self._try(entry.data[CONF_URL], user_input[CONF_API_KEY])
            if not errors:
                await self.async_set_unique_id(found["owner"]["id"])
                self._abort_if_unique_id_mismatch(reason="someone_else")
                return self.async_update_reload_and_abort(entry, data=found["data"])
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=probatio.Schema({probatio.Required(CONF_API_KEY): KEY_FIELD}),
            description_placeholders={"name": entry.title, "url": entry.data[CONF_URL]},
            errors=errors,
        )

    def _form(self, step: str, shown: dict[str, Any], errors: dict[str, str]) -> ConfigFlowResult:
        schema = probatio.Schema({probatio.Required(CONF_URL): str, probatio.Required(CONF_API_KEY): KEY_FIELD})
        return self.async_show_form(
            step_id=step, data_schema=self.add_suggested_values_to_schema(schema, shown), errors=errors
        )
