"""Something just happened with a vote, for automations to follow."""

from typing import Any

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import OffTheShelfCoordinator, OffTheShelfEntry, Vote
from .sensor import device_for

PARALLEL_UPDATES = 0

# turn: someone has a movie, or a few, to answer. agreed: both said yes. cleared: tonight's movie was cleared.
# no_match: nothing was left that both wanted.
EVENT_TYPES = ["turn", "agreed", "cleared", "no_match"]


async def async_setup_entry(
    hass: HomeAssistant, entry: OffTheShelfEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the events."""
    async_add_entities([VoteEvents(entry.runtime_data)])


def _about(vote: Vote) -> dict[str, Any]:
    return {
        "people": vote.people,
        "movie": vote.movie.get("title"),
        "year": vote.movie.get("year"),
        "options": vote.options,
    }


def _turn(vote: Vote) -> tuple[Any, ...] | None:
    """What someone is being asked. A change means it's a new question."""
    if vote.state not in ("your_turn", "waiting") or not vote.waiting_for:
        return None
    return (vote.waiting_for, vote.movie.get("id"), tuple(vote.options))


class VoteEvents(CoordinatorEntity[OffTheShelfCoordinator], EventEntity):
    """Fires when a vote moves on. Off the Shelf is asked every 30 seconds, and straight after a card is used."""

    _attr_has_entity_name = True
    _attr_translation_key = "votes"
    _attr_event_types = EVENT_TYPES

    def __init__(self, coordinator: OffTheShelfCoordinator) -> None:
        """Start from how things are now, so nothing fires for what already happened."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.config_entry.unique_id}_votes"
        self._attr_device_info = device_for(coordinator)
        self._before = {vote.id: vote for vote in coordinator.data.votes}
        self._polls_before = {poll["id"]: poll for poll in coordinator.data.polls}

    def _fire(self, event_type: str, about: dict[str, Any]) -> None:
        self._trigger_event(event_type, about)
        self.async_write_ha_state()  # each one, so automations see them all

    @callback
    def _handle_coordinator_update(self) -> None:
        now = {vote.id: vote for vote in self.coordinator.data.votes}
        before, self._before = self._before, now
        fired = False
        for vote_id, vote in now.items():
            was = before.get(vote_id)
            if vote.state == "agreed" and (was is None or was.state != "agreed"):
                self._fire("agreed", _about(vote))
            elif vote.state == "no_match" and (was is None or was.state != "no_match"):
                self._fire("no_match", _about(vote))
            elif (turn := _turn(vote)) and (was is None or _turn(was) != turn):
                self._fire("turn", _about(vote) | {"person": vote.waiting_for})
            else:
                continue
            fired = True
        for vote_id, was in before.items():
            if vote_id not in now and was.state == "agreed":
                self._fire("cleared", _about(was))
                fired = True
        fired = self._polls() or fired
        if not fired:
            super()._handle_coordinator_update()

    def _polls(self) -> bool:
        """The same events for group polls. turn is whoever picks next after a tie."""
        now = {poll["id"]: poll for poll in self.coordinator.data.polls}
        before, self._polls_before = self._polls_before, now
        fired = False
        for poll_id, poll in now.items():
            was = before.get(poll_id) or {}
            about = _about_poll(poll)
            if poll["state"] == "agreed" and was.get("state") != "agreed":
                self._fire("agreed", about)
            elif poll.get("chooser") and (poll.get("chooser") or {}).get("id") != (was.get("chooser") or {}).get("id"):
                self._fire("turn", about | {"person": poll["chooser"]["name"]})
            else:
                continue
            fired = True
        for poll_id, was in before.items():
            if poll_id not in now and was["state"] == "agreed":
                self._fire("cleared", _about_poll(was))
                fired = True
        return fired


def _about_poll(poll: dict[str, Any]) -> dict[str, Any]:
    movie = poll.get("movie") or {}
    options = poll.get("options") or []
    return {
        "people": [person["name"] for person in poll["people"] if person.get("answer") != "out"],
        "movie": movie.get("title"),
        "year": movie.get("year"),
        "options": [option["title"] for option in options] if len(options) > 1 else [],
    }
