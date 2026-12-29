"""Talks to an Off the Shelf container, with a key made in its settings."""

from typing import Any

from aiohttp import ClientError, ClientSession, ClientTimeout
from yarl import URL


class OffTheShelfError(Exception):
    """Off the Shelf answered, but couldn't do what was asked. The text is its own explanation."""


class CannotConnect(OffTheShelfError):
    """Nothing answered, or something that isn't Off the Shelf did."""


class KeyRefused(OffTheShelfError):
    """The key was cancelled, or its owner has to sign in to Off the Shelf again."""


class NeedsHttps(OffTheShelfError):
    """Keys are only accepted over https from outside the home network."""


class Redirected(OffTheShelfError):
    """The address sends visitors somewhere else. The key isn't sent along, so that address has to be used."""


class TooOld(OffTheShelfError):
    """This version of Off the Shelf doesn't have keys yet."""


def clean_url(typed: str) -> str:
    """Tidy up an address the way people type it. Raises ValueError if it can't be one."""
    typed = typed.strip()
    url = URL(typed if "://" in typed else f"http://{typed}")
    if url.scheme not in ("http", "https") or not url.host:
        raise ValueError("not a web address")
    return str(url.origin())


def which(movies: list[str]) -> dict[str, Any]:
    """One movie, or a few to choose from, as the app expects them."""
    return {"movies": movies} if len(movies) > 1 else {"movie": movies[0]}


class OffTheShelf:
    """One container, as seen with one key: its owner's, or one for everyone who picks together."""

    def __init__(self, session: ClientSession, url: str, key: str) -> None:
        """Remember where it is and how to get in."""
        self._session = session
        self._url = url
        self._key = key

    async def _ask(
        self, path: str, body: dict[str, Any] | None = None, as_id: str | None = None, **query: str
    ) -> dict[str, Any]:
        try:
            async with self._session.request(
                "GET" if body is None else "POST",
                f"{self._url}/api/{path}",
                params=query | ({"as": as_id} if as_id else {}),
                json=body,
                headers={"Authorization": f"Bearer {self._key}"},
                allow_redirects=False,
                # Looking through several streaming services can take a while
                timeout=ClientTimeout(total=60 if path == "pick" else 15),
            ) as response:
                if 300 <= response.status < 400:
                    raise Redirected(response.headers.get("Location", ""))
                data = await response.json()
        except (ClientError, TimeoutError, ValueError) as err:
            raise CannotConnect(str(err) or type(err).__name__) from err
        if not isinstance(data, dict):
            raise CannotConnect("unexpected answer")
        if response.status == 401:
            raise KeyRefused(data.get("error", ""))
        if response.status == 403 and path == "status":
            raise NeedsHttps(data.get("error", ""))
        if response.status >= 400:
            raise OffTheShelfError(data.get("error") or f"error {response.status}")
        return data

    async def status(self) -> dict[str, Any]:
        """Who the key belongs to, who they share with, and their streaming services."""
        data = await self._ask("status")
        if "me" not in data:
            # Before 0.3.0, keys were ignored, so the answer is the one for someone who isn't signed in
            raise TooOld if "signedIn" in data else CannotConnect("not Off the Shelf")
        return data

    async def votes(self, *, as_id: str | None = None) -> list[dict[str, Any]]:
        """Votes in progress: everyone's with a key for everyone, unless as_id says whose."""
        return (await self._ask("votes", None, as_id))["votes"]

    async def votes_and_polls(self, *, as_id: str | None = None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Votes and group polls. Polls need Off the Shelf 0.6.0-beta.1 or newer; older ones have none."""
        found = await self._ask("votes", None, as_id, polls="1")
        return found["votes"], found.get("polls") or []

    async def poll(self, action: str, body: dict[str, Any], *, as_id: str | None = None) -> list[dict[str, Any]]:
        """Do something with a group poll: start, answer, next, surprise, decide, now, cancel or end."""
        return (await self._ask(f"polls/{action}", body, as_id)).get("polls") or []

    async def answer(self, vote: str, movie: str | None, *, yes: bool, as_id: str | None = None) -> None:
        """Say yes or no. With options, yes needs the one chosen."""
        await self._ask("votes/answer", {"id": vote, "movie": movie, "yes": yes}, as_id)

    async def end(self, vote: str, *, as_id: str | None = None) -> None:
        """End a vote, or clear tonight's movie. A key for everyone without as_id does it for both people."""
        await self._ask("votes/end", {"id": vote}, as_id)

    async def trailer(self, ids: list[str], tmdb: str | None, *, as_id: str | None = None) -> str | None:
        """A YouTube video that plays, if there is one."""
        query = {"ids": ",".join(ids)} | ({"tmdb": tmdb} if tmdb else {})
        return (await self._ask("trailer", None, as_id, **query)).get("id")

    async def pick(
        self,
        filters: dict[str, Any],
        *,
        together: bool,
        count: int = 1,
        leave_out: list[dict[str, str]] | None = None,
        as_id: str | None = None,
    ) -> dict[str, Any]:
        """Pick a movie, or a few. as_id is who for, with a key for everyone. Otherwise it's for the key's owner."""
        body = {"filters": filters} | ({"who": "together"} if together else {})
        body |= ({"count": count} if count > 1 else {}) | ({"not": leave_out} if leave_out else {})
        return await self._ask("pick", body, as_id)

    async def credits(self, movie: str, *, as_id: str | None = None) -> dict[str, Any]:
        """Who directed a movie, and who's in it."""
        return await self._ask("credits", None, as_id, movie=movie)

    async def options(self, *, together: bool, as_id: str | None = None) -> dict[str, Any]:
        """The genres, decades and languages to choose from."""
        return await self._ask("options", None, as_id, **({"who": "together"} if together else {}))

    async def send(
        self,
        to: str,
        movies: list[str],
        filters: dict[str, Any],
        *,
        specific: bool = False,
        as_id: str | None = None,
    ) -> None:
        """Send someone a movie to vote on, or a few to choose from.

        specific: it was searched for, so a no doesn't bring up another.
        """
        body = {"to": to, "filters": filters} | which(movies) | ({"specific": True} if specific else {})
        await self._ask("votes/send", body, as_id)

    async def search(self, query: str, *, as_id: str | None = None) -> dict[str, Any]:
        """Movies by name, in the library and elsewhere."""
        return await self._ask("search", None, as_id, q=query)

    async def seerr(self, tmdb: str, *, as_id: str | None = None) -> dict[str, Any]:
        """Whether Seerr has a movie. state is None when Seerr isn't connected."""
        return await self._ask("seerr", None, as_id, tmdb=tmdb)

    async def ratings(self, tmdb: str, *, as_id: str | None = None) -> dict[str, Any]:
        """A movie's IMDb and Rotten Tomatoes ratings. None for one that isn't known."""
        return await self._ask("ratings", None, as_id, tmdb=tmdb)

    async def request(self, tmdb: str, *, as_id: str | None = None) -> dict[str, Any]:
        """Request a movie in Seerr, as the person."""
        return await self._ask("seerr/request", {"tmdb": int(tmdb)}, as_id)

    async def picture(self, kind: str, owner: str, movie: str) -> tuple[str, bytes]:
        """A poster or backdrop from the library: what kind of file it is, and the file."""
        try:
            async with self._session.get(
                f"{self._url}/api/{kind}/{owner}/{movie}",
                headers={"Authorization": f"Bearer {self._key}"},
                allow_redirects=False,
                timeout=ClientTimeout(total=30),
            ) as response:
                if response.status != 200:
                    raise OffTheShelfError(f"error {response.status}")
                return response.content_type, await response.read()
        except (ClientError, TimeoutError) as err:
            raise CannotConnect(str(err) or type(err).__name__) from err
