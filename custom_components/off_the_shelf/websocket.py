"""What the dashboard cards ask for."""

from collections.abc import Awaitable, Callable
from datetime import timedelta
from functools import wraps
import re
from typing import Any

import probatio

from homeassistant.components import websocket_api
from homeassistant.components.http.auth import async_sign_path
from homeassistant.core import HomeAssistant, callback

from .api import OffTheShelfError
from .const import DOMAIN
from .people import Person, all_people

PICTURE = re.compile(r"^api/(poster|backdrop)/([0-9a-fA-F-]{36})/([0-9a-zA-Z-]{1,36})(\?|$)")
KEPT = (
    *("id", "title", "year", "minutes", "rating", "overview", "watched", "seenBy", "from"),
    *("services", "link", "tmdb", "trailers", "also"),
)
YOUTUBE = re.compile(r"^[\w-]{11}$")
# Which vote to show first: one waiting for an answer, then tonight's movie
FIRST = ("yours", "agreed", "none", "theirs")
FILTERS = probatio.Schema(
    {
        probatio.Optional("genre"): str,
        probatio.Optional("length"): int,
        probatio.Optional("decade"): int,
        probatio.Optional("unwatched"): bool,
        probatio.Optional("where"): [str],
    }
)

type Answer = Callable[[HomeAssistant, Person, dict[str, Any]], Awaitable[dict[str, Any]]]


def _as_person(answer: Answer) -> websocket_api.const.AsyncWebSocketCommandHandler:
    """Find who it's for, and pass on what Off the Shelf says if something goes wrong.

    Someone whose account is linked can only act as themselves. A shared account, such as a tablet's, can be anyone.
    """

    @wraps(answer)
    async def handle(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
        people = all_people(hass)
        person = next((p for p in people if p.id == msg["person"]), None)
        me = next((p for p in people if p.is_user(connection.user)), None)
        if person is None:
            connection.send_error(msg["id"], websocket_api.ERR_NOT_FOUND, "Off the Shelf isn’t connected right now.")
        elif me is not None and me.id != person.id:
            connection.send_error(msg["id"], websocket_api.ERR_UNAUTHORIZED, f"You’re signed in as {me.name}.")
        else:
            try:
                connection.send_result(msg["id"], await answer(hass, person, msg))
            except OffTheShelfError as err:
                connection.send_error(msg["id"], "off_the_shelf", str(err) or "Off the Shelf had a problem.")

    return handle


def _picture(hass: HomeAssistant, person: Person, address: str | None) -> str | None:
    """Where a browser can load a picture. Ones from the library need the key, so they come through Home Assistant."""
    if not address or address.startswith("https://"):
        return address or None
    if not (found := PICTURE.match(address)):
        return None
    kind, owner, movie = found.groups()[:3]
    path = f"/api/{DOMAIN}/picture/{person.coordinator.config_entry.entry_id}/{kind}/{owner}/{movie}"
    return async_sign_path(hass, path, timedelta(days=1))


def _shown(hass: HomeAssistant, person: Person, movie: dict[str, Any]) -> dict[str, Any]:
    return {key: movie.get(key) for key in KEPT} | {
        kind: _picture(hass, person, movie.get(kind)) for kind in ("poster", "backdrop")
    }


@callback
@websocket_api.websocket_command({probatio.Required("type"): f"{DOMAIN}/people"})
def _people(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Who there is, and which of them is looking."""
    people = all_people(hass)
    me = next((person.id for person in people if person.is_user(connection.user)), None)
    answer = []
    for person in people:
        status = person.coordinator.data.status
        # With a key of their own, someone can also send to people who haven't connected here
        others = [other for other in status["people"] if other["id"] != person.id] if status.get("together") else []
        services = [{"id": str(service["id"]), "name": service["name"]} for service in status.get("streaming", [])]
        answer.append({"id": person.id, "name": person.name, "others": others, "services": services})
    connection.send_result(msg["id"], {"people": answer, "me": me})


@websocket_api.websocket_command(
    {
        probatio.Required("type"): f"{DOMAIN}/options",
        probatio.Required("person"): str,
        probatio.Optional("together", default=False): bool,
    }
)
@websocket_api.async_response
@_as_person
async def _options(hass: HomeAssistant, person: Person, msg: dict[str, Any]) -> dict[str, Any]:
    """The genres and decades to choose from."""
    found = await person.coordinator.api.options(together=msg["together"], as_id=person.as_id)
    return {"genres": found["genres"], "decades": found["decades"]}


@websocket_api.websocket_command(
    {
        probatio.Required("type"): f"{DOMAIN}/pick",
        probatio.Required("person"): str,
        probatio.Optional("together", default=False): bool,
        probatio.Optional("filters", default=dict): FILTERS,
    }
)
@websocket_api.async_response
@_as_person
async def _pick(hass: HomeAssistant, person: Person, msg: dict[str, Any]) -> dict[str, Any]:
    """A random movie."""
    found = await person.coordinator.api.pick(msg["filters"], together=msg["together"], as_id=person.as_id)
    movie = found.get("movie")
    return {
        "movie": _shown(hass, person, movie) if movie else None,
        "problem": found.get("problem") or "",
        "trouble": found.get("trouble") or "",
    }


@websocket_api.websocket_command(
    {
        probatio.Required("type"): f"{DOMAIN}/send",
        probatio.Required("person"): str,
        probatio.Required("to"): str,
        probatio.Required("movie"): str,
        probatio.Optional("filters", default=dict): FILTERS,
        probatio.Optional("specific", default=False): bool,
    }
)
@websocket_api.async_response
@_as_person
async def _send(hass: HomeAssistant, person: Person, msg: dict[str, Any]) -> dict[str, Any]:
    """Start a vote."""
    api = person.coordinator.api
    await api.send(msg["to"], msg["movie"], msg["filters"], specific=msg["specific"], as_id=person.as_id)
    await person.coordinator.async_request_refresh()
    return {}


def _vote(hass: HomeAssistant, person: Person, vote: dict[str, Any]) -> dict[str, Any]:
    options = vote.get("options") or []
    return {
        "id": vote["id"],
        "state": vote["state"],
        "with": vote["with"]["name"],
        "wanted": bool(vote.get("wanted")),
        "movie": _shown(hass, person, vote["movie"]) if vote.get("movie") else None,
        "options": [_shown(hass, person, movie) for movie in options] if len(options) > 1 else None,
        "titles": [movie["title"] for movie in options],
    }


@websocket_api.websocket_command({probatio.Required("type"): f"{DOMAIN}/votes"})
@websocket_api.async_response
async def _votes(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """The votes for whoever is looking. On a shared account, everyone's, as seen by whoever has to answer."""
    people = all_people(hass)
    me = next((person for person in people if person.is_user(connection.user)), None)
    found: dict[str, tuple[Person, dict[str, Any]]] = {}
    for person in [me] if me else people:
        try:
            votes = await person.coordinator.api.votes(as_id=person.as_id)
        except OffTheShelfError:
            continue
        for vote in votes:
            if vote.get("state") not in FIRST:
                continue
            before = found.get(vote["id"])
            if before is None or FIRST.index(vote["state"]) < FIRST.index(before[1]["state"]):
                found[vote["id"]] = (person, vote)
    shown = sorted(found.values(), key=lambda pair: FIRST.index(pair[1]["state"]))
    connection.send_result(
        msg["id"],
        {
            "votes": [{"person": person.id, "name": person.name} | _vote(hass, person, vote) for person, vote in shown],
            "connected": bool(people),
            "shared": me is None,
        },
    )


@websocket_api.websocket_command(
    {
        probatio.Required("type"): f"{DOMAIN}/answer",
        probatio.Required("person"): str,
        probatio.Required("vote"): str,
        probatio.Optional("movie"): probatio.Any(str, None),
        probatio.Required("yes"): bool,
    }
)
@websocket_api.async_response
@_as_person
async def _answer(hass: HomeAssistant, person: Person, msg: dict[str, Any]) -> dict[str, Any]:
    """Yes, no, or one of the options."""
    await person.coordinator.api.answer(msg["vote"], msg.get("movie"), yes=msg["yes"], as_id=person.as_id)
    await person.coordinator.async_request_refresh()
    return {}


@websocket_api.websocket_command(
    {probatio.Required("type"): f"{DOMAIN}/end", probatio.Required("person"): str, probatio.Required("vote"): str}
)
@websocket_api.async_response
@_as_person
async def _end(hass: HomeAssistant, person: Person, msg: dict[str, Any]) -> dict[str, Any]:
    """Clear tonight's movie, or put away a vote that found nothing."""
    await person.coordinator.api.end(msg["vote"], as_id=person.as_id)
    await person.coordinator.async_request_refresh()
    return {}


@websocket_api.websocket_command(
    {
        probatio.Required("type"): f"{DOMAIN}/trailer",
        probatio.Required("person"): str,
        probatio.Optional("trailers", default=list): [str],
        probatio.Optional("tmdb"): probatio.Any(int, str, None),
    }
)
@websocket_api.async_response
@_as_person
async def _trailer(hass: HomeAssistant, person: Person, msg: dict[str, Any]) -> dict[str, Any]:
    """Where to watch the trailer."""
    ids = [video for video in msg["trailers"] if YOUTUBE.match(video)][:3]
    tmdb = str(msg.get("tmdb") or "")
    found = await person.coordinator.api.trailer(ids, tmdb if tmdb.isdigit() else None, as_id=person.as_id)
    return {"url": f"https://www.youtube.com/watch?v={found}" if found and YOUTUBE.match(found) else None}


@websocket_api.websocket_command(
    {
        probatio.Required("type"): f"{DOMAIN}/search",
        probatio.Required("person"): str,
        probatio.Required("query"): probatio.All(str, probatio.Length(max=100)),
    }
)
@websocket_api.async_response
@_as_person
async def _search(hass: HomeAssistant, person: Person, msg: dict[str, Any]) -> dict[str, Any]:
    """Movies by name."""
    found = await person.coordinator.api.search(msg["query"], as_id=person.as_id)
    return {
        "movies": [_shown(hass, person, movie) for movie in found.get("movies", [])][:24],
        "trouble": found.get("trouble") or "",
    }


TMDB_ID = probatio.All(str, probatio.Match(r"^\d{1,9}$"))


@websocket_api.websocket_command(
    {
        probatio.Required("type"): f"{DOMAIN}/seerr",
        probatio.Required("person"): str,
        probatio.Required("tmdb"): TMDB_ID,
    }
)
@websocket_api.async_response
@_as_person
async def _seerr(hass: HomeAssistant, person: Person, msg: dict[str, Any]) -> dict[str, Any]:
    """Whether Seerr has it, or has been asked for it. Nothing to say if Seerr isn't connected, or the app is older."""
    try:
        found = await person.coordinator.api.seerr(msg["tmdb"], as_id=person.as_id)
    except OffTheShelfError:
        return {"state": None}
    return {"state": found.get("state"), "waiting": bool(found.get("waiting"))}


@websocket_api.websocket_command(
    {
        probatio.Required("type"): f"{DOMAIN}/request",
        probatio.Required("person"): str,
        probatio.Required("tmdb"): TMDB_ID,
    }
)
@websocket_api.async_response
@_as_person
async def _request(hass: HomeAssistant, person: Person, msg: dict[str, Any]) -> dict[str, Any]:
    """Ask Seerr for a movie, under the person's own Seerr account."""
    found = await person.coordinator.api.request(msg["tmdb"], as_id=person.as_id)
    return {"state": found.get("state"), "waiting": bool(found.get("waiting"))}


@callback
def add_commands(hass: HomeAssistant) -> None:
    """Let the cards ask."""
    commands = (_people, _options, _pick, _send, _votes, _answer, _end, _trailer, _search, _seerr, _request)
    for command in commands:
        websocket_api.async_register_command(hass, command)
