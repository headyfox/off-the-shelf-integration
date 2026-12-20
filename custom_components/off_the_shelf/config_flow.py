"""The steps for connecting to Off the Shelf."""

from collections.abc import Mapping
from typing import Any

import probatio

from homeassistant.config_entries import ConfigEntryState, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_API_KEY, CONF_URL
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import CannotConnect, KeyRefused, NeedsHttps, OffTheShelf, OffTheShelfError, Redirected, TooOld, clean_url
from .const import CONF_ACCOUNTS, DOMAIN
from .coordinator import OffTheShelfEntry
from .people import people_of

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

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: OffTheShelfEntry) -> OffTheShelfOptionsFlow:
        """What can be changed later."""
        return OffTheShelfOptionsFlow()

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


class OffTheShelfOptionsFlow(OptionsFlow):
    """Asks whose Home Assistant account is whose, so the cards know who's looking."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """One question for each person."""
        if self.config_entry.state is not ConfigEntryState.LOADED:
            return self.async_abort(reason="not_connected")
        # Their names are the questions. Names can be the same, so later ones get a number
        people = {}
        for person in people_of(self.config_entry):
            label, number = person.name, 2
            while label in people:
                label, number = f"{person.name} ({number})", number + 1
            people[label] = person
        errors: dict[str, str] = {}
        if user_input is not None:
            accounts = {person.id: user_input.get(label, "") for label, person in people.items()}
            used = [account for account in accounts.values() if account]
            if len(used) == len(set(used)):
                return self.async_create_entry(data={CONF_ACCOUNTS: accounts})
            errors["base"] = "same_account"
        everyone = await self.hass.auth.async_get_users()
        users = [user for user in everyone if user.is_active and not user.system_generated]
        shown = user_input or {
            label: user.id for label, person in people.items() for user in users if person.is_user(user)
        }
        choices = [SelectOptionDict(value=user.id, label=user.name or user.id) for user in users]
        account = SelectSelector(SelectSelectorConfig(options=choices, mode=SelectSelectorMode.DROPDOWN, sort=True))
        schema = probatio.Schema({probatio.Optional(label): account for label in people})
        return self.async_show_form(
            step_id="init", data_schema=self.add_suggested_values_to_schema(schema, shown), errors=errors
        )
