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
        probatio.Optional("together", default=False): cv.boolean,
        probatio.Optional("genre"): cv.string,
        probatio.Optional("length"): cv.positive_int,
        probatio.Optional("decade"): cv.positive_int,
        probatio.Optional("unwatched", default=False): cv.boolean,
    }
)


def _coordinator(hass: HomeAssistant, entry_id: str) -> OffTheShelfCoordinator:
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None or entry.domain != DOMAIN or entry.state is not ConfigEntryState.LOADED:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="not_connected")
    return entry.runtime_data


def _shown(movie: dict[str, Any]) -> dict[str, Any]:
    """The useful parts. Library pictures need the key, so only streaming ones can be passed on."""
    kept = ("id", "title", "year", "minutes", "rating", "overview", "watched", "services", "link")
    poster = movie.get("poster") or ""
    return {key: movie.get(key) for key in kept} | {"poster": poster if poster.startswith("https://") else None}


async def _pick(call: ServiceCall) -> ServiceResponse:
    coordinator = _coordinator(call.hass, call.data[ATTR_CONFIG_ENTRY_ID])
    filters = {key: call.data[key] for key in ("genre", "length", "decade", "unwatched") if key in call.data}
    try:
        answer = await coordinator.api.pick("together" if call.data["together"] else None, filters)
    except OffTheShelfError as err:
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="cannot_pick", translation_placeholders={"reason": str(err)}
        ) from err
    movie = answer.get("movie")
    problem = answer.get("problem") or answer.get("trouble")
    return {"movie": _shown(movie) if movie else None, "problem": problem or None}


@callback
def add_actions(hass: HomeAssistant) -> None:
    """Add the actions to Home Assistant."""
    hass.services.async_register(DOMAIN, "pick", _pick, schema=PICK, supports_response=SupportsResponse.ONLY)
