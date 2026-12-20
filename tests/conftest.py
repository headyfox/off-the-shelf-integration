"""Answers like the ones Off the Shelf gives."""

from typing import Any

import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.off_the_shelf.const import DOMAIN
from homeassistant.const import CONF_API_KEY, CONF_URL

URL = "http://shelf.local:8095"
KEY = "ots_" + "a" * 43
STATUS: dict[str, Any] = {
    "me": {"id": "id-sam", "name": "Sam"},
    "version": "0.3.0",
    "people": [{"id": "id-sam", "name": "Sam"}, {"id": "id-alex", "name": "Alex"}],
    "together": True,
    "streaming": [{"id": 8, "name": "Netflix"}],
}
MOVIE: dict[str, Any] = {
    "id": "m1", "tmdb": "1", "title": "The Paper Jury", "year": 1994, "minutes": 112, "rating": "PG", "overview": "Plot.",
    "watched": False, "services": None, "link": "http://jellyfin/m1", "poster": "api/poster/id-sam/m1?tag=x", "trailers": [],
}


def a_vote(state: str, movie: dict[str, Any] | None = MOVIE, name: str = "Alex") -> dict[str, Any]:
    """One vote, as the key's owner sees it."""
    return {"id": f"v-{state}", "with": {"id": f"id-{name}", "name": name}, "state": state, "wanted": state == "yours", "movie": movie}


HOUSEHOLD: dict[str, Any] = STATUS | {"household": "h" * 32}


def a_shared_vote(state: str, turn: str | None = None, movie: dict[str, Any] | None = MOVIE) -> dict[str, Any]:
    """One vote, as a key for everyone sees it."""
    people = [{"id": "id-sam", "name": "Sam", "yes": True}, {"id": "id-alex", "name": "Alex", "yes": state == "agreed"}]
    return {"id": f"v-{state}", "people": people, "state": state, "turn": turn, "movie": movie}


@pytest.fixture
def entry(hass) -> MockConfigEntry:
    """A connection that's already set up."""
    entry = MockConfigEntry(domain=DOMAIN, title="Sam", unique_id="id-sam", data={CONF_URL: URL, CONF_API_KEY: KEY})
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
def answers(aioclient_mock):
    """Set what Off the Shelf says. Call it again to change that."""

    def answer(votes=(), status=None, code=200):
        aioclient_mock.clear_requests()
        aioclient_mock.get(f"{URL}/api/status", json=status or STATUS, status=code)
        aioclient_mock.get(f"{URL}/api/votes", json={"votes": list(votes)}, status=code)
        return aioclient_mock

    return answer


@pytest.fixture(autouse=True)
def config_folder(hass, tmp_path):
    """A folder of its own for each test, for the blueprints to go in."""
    hass.config.config_dir = str(tmp_path)
    return tmp_path
