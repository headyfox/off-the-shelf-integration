"""Keeps Home Assistant up to date with Off the Shelf."""

from dataclasses import dataclass
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import KeyRefused, OffTheShelf, OffTheShelfError
from .const import DOMAIN, LOGGER, UPDATE_EVERY

type OffTheShelfEntry = ConfigEntry[OffTheShelfCoordinator]

# When there's more than one vote, the one that needs attention most comes first
URGENCY = ("yours", "agreed", "theirs", "none")


@dataclass
class OffTheShelfData:
    """What Off the Shelf last said."""

    status: dict[str, Any]
    votes: list[dict[str, Any]]

    @property
    def vote(self) -> dict[str, Any] | None:
        """The vote that matters most right now."""
        return self.votes[0] if self.votes else None


class OffTheShelfCoordinator(DataUpdateCoordinator[OffTheShelfData]):
    """Asks for the latest every so often."""

    config_entry: OffTheShelfEntry

    def __init__(self, hass: HomeAssistant, entry: OffTheShelfEntry, api: OffTheShelf) -> None:
        """Set up the schedule."""
        super().__init__(hass, LOGGER, config_entry=entry, name=DOMAIN, update_interval=UPDATE_EVERY)
        self.api = api

    async def _async_update_data(self) -> OffTheShelfData:
        try:
            status = await self.api.status()
            votes = await self.api.votes()
        except KeyRefused as err:
            raise ConfigEntryAuthFailed(translation_domain=DOMAIN, translation_key="key_refused") from err
        except OffTheShelfError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="cannot_update",
                translation_placeholders={"reason": str(err)},
            ) from err
        votes.sort(key=lambda vote: URGENCY.index(vote["state"]) if vote["state"] in URGENCY else len(URGENCY))
        return OffTheShelfData(status, votes)
