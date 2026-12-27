"""Actions for automations and scripts."""

from typing import Any

import probatio

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_CONFIG_ENTRY_ID
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv

from .api import OffTheShelfError
from .const import DOMAIN
from .coordinator import OffTheShelfCoordinator

PICK = probatio.Schema(
    {
        probatio.Required(ATTR_CONFIG_ENTRY_ID): cv.string,
        probatio.Optional("person"): cv.string,
        probatio.Optional("together", default=False): cv.boolean,
        probatio.Optional("genre"): cv.string,
        probatio.Optional("length"): cv.positive_int,
        probatio.Optional("decade"): cv.positive_int,
        probatio.Optional("language"): cv.matches_regex(r"^[a-z]{2}$"),
        probatio.Optional("unwatched", default=False): cv.boolean,
    }
)


CLEAR = probatio.Schema({probatio.Required(ATTR_CONFIG_ENTRY_ID): cv.string})


def _coordinator(hass: HomeAssistant, entry_id: str) -> OffTheShelfCoordinator:
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None or entry.domain != DOMAIN or entry.state is not ConfigEntryState.LOADED:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="not_connected")
    return entry.runtime_data


def _person_id(coordinator: OffTheShelfCoordinator, name: str | None) -> str | None:
    """Who to pick for, by the name they have in Off the Shelf. Only a key for everyone can choose."""
    if name is None:
        return None
    status = coordinator.data.status
    people = status["people"] if status.get("household") else [status["me"]]
    for person in people:
        if person["name"].casefold() == name.strip().casefold():
            return person["id"]
    raise ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key="no_such_person",
        translation_placeholders={"name": name, "people": ", ".join(person["name"] for person in people)},
    )


def _shown(movie: dict[str, Any]) -> dict[str, Any]:
    """The useful parts. Library pictures need the key, so only streaming ones can be passed on."""
    kept = ("id", "title", "year", "minutes", "rating", "overview", "watched", "services", "link")
    poster = movie.get("poster") or ""
    return {key: movie.get(key) for key in kept} | {"poster": poster if poster.startswith("https://") else None}


async def _pick(call: ServiceCall) -> ServiceResponse:
    coordinator = _coordinator(call.hass, call.data[ATTR_CONFIG_ENTRY_ID])
    filters = {
        key: call.data[key] for key in ("genre", "length", "decade", "language", "unwatched") if key in call.data
    }
    as_id = _person_id(coordinator, call.data.get("person"))
    try:
        answer = await coordinator.api.pick(filters, together=call.data["together"], as_id=as_id)
    except OffTheShelfError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="cannot_pick", translation_placeholders={"reason": str(err)}
        ) from err
    movie = answer.get("movie")
    problem = answer.get("problem") or answer.get("trouble")
    return {"movie": _shown(movie) if movie else None, "problem": problem or None}


async def _clear(call: ServiceCall) -> None:
    """Clears tonight's movie, if there is one. Both people are told, as when someone clears it in the app."""
    coordinator = _coordinator(call.hass, call.data[ATTR_CONFIG_ENTRY_ID])
    await coordinator.async_refresh()
    if (tonight := coordinator.data.tonight) is None:
        return
    try:
        await coordinator.api.end(tonight.id)
    except OffTheShelfError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="cannot_clear", translation_placeholders={"reason": str(err)}
        ) from err
    await coordinator.async_request_refresh()


@callback
def add_actions(hass: HomeAssistant) -> None:
    """Add the actions to Home Assistant."""
    hass.services.async_register(DOMAIN, "pick", _pick, schema=PICK, supports_response=SupportsResponse.ONLY)
    hass.services.async_register(DOMAIN, "clear", _clear, schema=CLEAR)
