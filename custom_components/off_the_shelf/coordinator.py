"""Keeps Home Assistant up to date with Off the Shelf."""

from dataclasses import dataclass, field
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import KeyRefused, OffTheShelf, OffTheShelfError
from .const import DOMAIN, LOGGER, UPDATE_EVERY

type OffTheShelfEntry = ConfigEntry[OffTheShelfCoordinator]

# What the vote sensor can show. With more than one vote, the one that needs attention most comes first
VOTE_STATES = ("your_turn", "agreed", "waiting", "no_match")


@dataclass
class Vote:
    """A vote between two people, the same for both kinds of key."""

    id: str
    state: str | None
    people: list[str]
    waiting_for: str | None
    movie: dict[str, Any]
    options: list[str]


def _titles(vote: dict[str, Any]) -> list[str]:
    """The options to choose from, when there's more than one."""
    options = vote.get("options") or []
    return [movie["title"] for movie in options] if len(options) > 1 else []


def _seen_by_one(vote: dict[str, Any], me: str) -> Vote:
    """From a key that belongs to one person."""
    them = vote["with"]["name"]
    state = {"yours": "your_turn", "theirs": "waiting", "agreed": "agreed", "none": "no_match"}.get(vote["state"])
    waiting_for = {"your_turn": me, "waiting": them}.get(state or "")
    return Vote(vote["id"], state, [me, them], waiting_for, vote.get("movie") or {}, _titles(vote))


def _seen_by_all(vote: dict[str, Any]) -> Vote:
    """From a key for everyone, which doesn't take sides."""
    state = {"open": "waiting", "agreed": "agreed", "none": "no_match"}.get(vote["state"])
    names = {person["id"]: person["name"] for person in vote["people"]}
    movie = vote.get("movie") or {}
    return Vote(vote["id"], state, list(names.values()), names.get(vote["turn"]), movie, _titles(vote))


@dataclass
class OffTheShelfData:
    """What Off the Shelf last said."""

    status: dict[str, Any]
    votes: list[Vote]
    polls: list[dict[str, Any]] = field(default_factory=list)      # group polls, with Off the Shelf's beta

    @property
    def vote(self) -> Vote | None:
        """The vote that matters most right now."""
        return self.votes[0] if self.votes else None

    @property
    def tonight(self) -> Vote | None:
        """The vote that's been settled."""
        return next((vote for vote in self.votes if vote.state == "agreed"), None)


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
            answers, polls = await self.api.votes_and_polls()
        except KeyRefused as err:
            raise ConfigEntryAuthFailed(translation_domain=DOMAIN, translation_key="key_refused") from err
        except OffTheShelfError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="cannot_update",
                translation_placeholders={"reason": str(err)},
            ) from err
        if status.get("household"):
            votes = [_seen_by_all(vote) for vote in answers]
        else:
            votes = [_seen_by_one(vote, status["me"]["name"]) for vote in answers]
        votes.sort(key=lambda vote: VOTE_STATES.index(vote.state) if vote.state else len(VOTE_STATES))
        return OffTheShelfData(status, votes, polls)
