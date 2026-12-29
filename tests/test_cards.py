"""What the dashboard cards rely on."""

import pytest
from pytest_homeassistant.common import MockConfigEntry, MockUser

from custom_components.off_the_shelf.const import CONF_ACCOUNTS, DOMAIN
from custom_components.off_the_shelf.frontend import CARDS_URL
from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.const import CONF_API_KEY, CONF_URL
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.setup import async_setup_component

from .conftest import HOUSEHOLD, KEY, MOVIE, STATUS, URL

SAM, ALEX = "5a0c8f7e-0000-4000-8000-000000000001", "5a0c8f7e-0000-4000-8000-000000000002"
PEOPLE = [{"id": SAM, "name": "Sam"}, {"id": ALEX, "name": "Alex"}]
EVERYONE = HOUSEHOLD | {"me": PEOPLE[0], "people": PEOPLE}
PICTURE = f"{URL}/api/backdrop/{SAM}/m1"


@pytest.fixture
async def ask(hass, entry, answers, hass_ws_client):
    """Ask as the signed-in account, which is a shared one until it's given a person's name."""
    answers(status=EVERYONE)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)

    async def ask(command, **more):
        await client.send_json_auto_id({"type": f"{DOMAIN}/{command}", **more})
        answer = await client.receive_json()
        return answer["result"] if answer["success"] else answer["error"]

    return ask


async def test_who_is_looking(hass, entry, ask, hass_admin_user):
    """By name, unless it was chosen in the options."""
    hass_admin_user.name = "Tablet"
    answer = await ask("people")
    assert answer["me"] is None
    assert [(person["name"], [other["name"] for other in person["others"]]) for person in answer["people"]] == [("Sam", ["Alex"]), ("Alex", ["Sam"])]
    assert answer["people"][0]["services"] == [{"id": "8", "name": "Netflix"}]

    hass_admin_user.name = "alex "
    assert (await ask("people"))["me"] == ALEX
    hass.config_entries.async_update_entry(entry, options={CONF_ACCOUNTS: {SAM: hass_admin_user.id, ALEX: ""}})
    assert (await ask("people"))["me"] == SAM


async def test_picking_and_sending(hass, ask, answers, hass_admin_user, aioclient_mock, hass_client_no_auth):
    """As whoever was chosen, with pictures that work without the key."""
    hass_admin_user.name = "Tablet"
    movie = MOVIE | {"backdrop": f"api/backdrop/{SAM}/m1?tag=x", "poster": "https://image.tmdb.org/t/p/w780/a.jpg"}
    aioclient_mock.post(f"{URL}/api/pick", json={"movie": movie, "problem": "", "trouble": ""})
    answer = await ask("pick", person=ALEX, together=True, filters={"genre": "Comedy", "where": ["library"]})
    _, url, body, _ = aioclient_mock.mock_calls[-1]
    assert url.query == {"as": ALEX}
    assert body == {"who": "together", "filters": {"genre": "Comedy", "where": ["library"]}}
    shown = answer["movie"]
    assert (shown["title"], shown["poster"]) == ("The Paper Jury", "https://image.tmdb.org/t/p/w780/a.jpg")
    assert KEY not in str(answer)

    aioclient_mock.get(PICTURE, content=b"a picture", headers={"Content-Type": "image/jpeg"})
    client = await hass_client_no_auth()
    picture = await client.get(shown["backdrop"])
    assert (picture.status, picture.content_type, await picture.read()) == (200, "image/jpeg", b"a picture")
    assert "sandbox" in picture.headers["Content-Security-Policy"]
    assert (await client.get(shown["backdrop"].partition("?")[0])).status == 401, "only with the signed address"

    aioclient_mock.get(f"{URL}/api/options", json={"genres": ["Comedy"], "decades": [1990]})
    assert await ask("options", person=SAM) == {"genres": ["Comedy"], "decades": [1990], "languages": []}
    aioclient_mock.post(f"{URL}/api/votes/send", json={"votes": []})
    assert await ask("send", person=SAM, to=ALEX, movie="m1") == {}
    sent = next(call for call in aioclient_mock.mock_calls if call[1].path == "/api/votes/send")
    assert (sent[1].query, sent[2]) == ({"as": SAM}, {"to": ALEX, "movie": "m1", "filters": {}})


async def test_three_at_a_time(hass, ask, hass_admin_user, aioclient_mock):
    """Pick three in a language, swap one, look closer, and send them all."""
    hass_admin_user.name = "Sam"
    three = [MOVIE | {"id": f"m{n}", "poster": f"api/poster/{SAM}/m{n}?tag=x"} for n in (1, 2, 3)]
    aioclient_mock.post(f"{URL}/api/pick", json={"movie": three[0], "movies": three, "problem": "", "trouble": ""})
    answer = await ask("pick", person=SAM, count=3, filters={"language": "en"})
    assert aioclient_mock.mock_calls[-1][2] == {"filters": {"language": "en"}, "count": 3}
    assert [movie["id"] for movie in answer["movies"]] == ["m1", "m2", "m3"]
    assert all(movie["poster"].startswith(f"/api/{DOMAIN}/picture/") for movie in answer["movies"])

    shown = [{"id": "m1", "tmdb": "5"}, {"id": "m2", "tmdb": None}]
    await ask("pick", person=SAM, **{"not": shown})
    assert aioclient_mock.mock_calls[-1][2] == {"filters": {}, "not": shown}
    assert (await ask("pick", person=SAM, count=50))["code"] == "invalid_format"

    cast = [{"name": "Priya Anand", "role": "Nora"}]
    aioclient_mock.get(f"{URL}/api/credits", json={"directors": ["June Castellan"], "cast": cast})
    assert await ask("credits", person=SAM, movie="m1") == {"directors": ["June Castellan"], "cast": ["Priya Anand"]}
    assert calls_now(aioclient_mock, "/api/credits").query == {"as": SAM, "movie": "m1"}

    aioclient_mock.post(f"{URL}/api/votes/send", json={"votes": []})
    aioclient_mock.post(f"{URL}/api/polls/start", json={"polls": []})
    assert await ask("send", person=SAM, to=ALEX, movies=["m1", "m2", "m3"], specific=True) == {}
    assert await ask("start_poll", person=SAM, to=[ALEX], movies=["m1", "m2", "m3"], specific=True) == {}
    sent = {call[1].path: call[2] for call in aioclient_mock.mock_calls}
    assert sent["/api/votes/send"] == {"to": ALEX, "movies": ["m1", "m2", "m3"], "filters": {}, "specific": True}
    assert (sent["/api/polls/start"]["movies"], "movie" in sent["/api/polls/start"]) == (["m1", "m2", "m3"], False)
    assert (await ask("send", person=SAM, to=ALEX))["message"] == "Choose a movie to send."
    assert (await ask("send", person=SAM, to=ALEX, movies=["1", "2", "3", "4"]))["code"] == "invalid_format"


async def test_languages_and_older_apps(hass, ask, hass_admin_user, aioclient_mock):
    """Newer apps have languages to choose from. Older ones only pick one movie, and don't know who's in it."""
    hass_admin_user.name = "Sam"
    languages = [{"code": "en", "name": "English"}]
    aioclient_mock.get(f"{URL}/api/options", json={"genres": [], "decades": [], "languages": languages})
    assert (await ask("options", person=SAM))["languages"] == languages
    aioclient_mock.post(f"{URL}/api/pick", json={"movie": MOVIE})
    answer = await ask("pick", person=SAM, count=3)
    assert (answer["movie"]["id"], answer["movies"]) == (MOVIE["id"], None)
    aioclient_mock.get(f"{URL}/api/credits", json={"error": "Not found"}, status=404)
    assert await ask("credits", person=SAM, movie="m1") == {"directors": [], "cast": []}


async def test_only_pictures_are_passed_on(hass, ask, hass_admin_user, aioclient_mock, hass_client_no_auth):
    """Not a page that could run in Home Assistant."""
    hass_admin_user.name = "Tablet"
    movie = MOVIE | {"backdrop": f"api/backdrop/{SAM}/m1?tag=x", "poster": "api/../settings"}
    aioclient_mock.post(f"{URL}/api/pick", json={"movie": movie})
    shown = (await ask("pick", person=SAM))["movie"]
    assert shown["poster"] is None
    aioclient_mock.get(PICTURE, content=b"<script>", headers={"Content-Type": "text/html"})
    assert (await (await hass_client_no_auth()).get(shown["backdrop"])).status == 404


async def test_nobody_acts_for_someone_else(hass, ask, hass_admin_user, aioclient_mock):
    """Unless the account is shared."""
    hass_admin_user.name = "Sam"
    for command, more in (("pick", {}), ("options", {}), ("send", {"to": SAM, "movie": "m1"})):
        before = len(aioclient_mock.mock_calls)
        assert (await ask(command, person=ALEX, **more))["code"] == "unauthorized"
        assert len(aioclient_mock.mock_calls) == before
    assert (await ask("pick", person="nobody"))["code"] == "not_found"
    aioclient_mock.post(f"{URL}/api/pick", json={"error": "No movies yet."}, status=400)
    assert (await ask("pick", person=SAM))["message"] == "No movies yet."


async def test_keys_of_their_own(hass, entry, answers, hass_ws_client, hass_admin_user):
    """Each connection is one person, and there's no need to say who."""
    hass_admin_user.name = "Sam"
    mock = answers(status=STATUS)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": f"{DOMAIN}/people"})
    answer = (await client.receive_json())["result"]
    assert (answer["me"], [person["name"] for person in answer["people"]]) == ("id-sam", ["Sam"])
    assert answer["people"][0]["others"] == [{"id": "id-alex", "name": "Alex"}]
    mock.post(f"{URL}/api/pick", json={"movie": None, "problem": "Nothing matches."})
    await client.send_json_auto_id({"type": f"{DOMAIN}/pick", "person": "id-sam"})
    assert (await client.receive_json())["result"]["problem"] == "Nothing matches."
    assert mock.mock_calls[-1][1].query == {}


async def test_choosing_accounts(hass, entry, ask, hass_admin_user):
    """Starts with the names that match, and won't give one account to two people."""
    hass_admin_user.name = "Sam"
    other = MockUser(name="Wall tablet").add_to_hass(hass)
    form = await hass.config_entries.options.async_init(entry.entry_id)
    suggested = {str(key): (key.description or {}).get("suggested_value") for key in form["data_schema"].schema}
    assert suggested == {"Sam": hass_admin_user.id, "Alex": None}
    both = {"Sam": other.id, "Alex": other.id}
    form = await hass.config_entries.options.async_configure(form["flow_id"], both)
    assert form["errors"] == {"base": "same_account"}
    done = await hass.config_entries.options.async_configure(form["flow_id"], {"Alex": hass_admin_user.id})
    assert done["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {CONF_ACCOUNTS: {SAM: "", ALEX: hass_admin_user.id}}
    assert (await ask("people"))["me"] == ALEX


async def test_the_cards_are_added_once(hass, entry, answers, hass_client_no_auth):
    """To the dashboards' resources, and taken out with the last connection."""
    assert await async_setup_component(hass, "lovelace", {})
    resources = hass.data[LOVELACE_DATA].resources
    await resources.async_get_info()
    await resources.async_create_item({"res_type": "module", "url": f"{CARDS_URL}?v=old"})
    await resources.async_create_item({"res_type": "module", "url": "/local/other.js"})

    def ours():
        return [item["url"] for item in resources.async_items() if item["url"].startswith(CARDS_URL)]

    answers()
    second = MockConfigEntry(domain=DOMAIN, title="Alex", unique_id="id-alex", data={CONF_URL: URL, CONF_API_KEY: KEY})
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    second.add_to_hass(hass)
    await hass.config_entries.async_setup(second.entry_id)
    await hass.async_block_till_done()
    assert len(ours()) == 1
    assert not ours()[0].endswith("=old")
    file = await (await hass_client_no_auth()).get(ours()[0])
    assert file.status == 200
    assert "off-the-shelf-picker" in await file.text()

    await hass.config_entries.async_remove(entry.entry_id)
    assert len(ours()) == 1, "still used by the other connection"
    await hass.config_entries.async_remove(second.entry_id)
    assert ours() == []
    assert [item["url"] for item in resources.async_items()] == ["/local/other.js"]


def _view(state, *, movie=MOVIE, options=None, other="Sam"):
    return {"id": "v1", "with": {"id": "x", "name": other}, "state": state, "wanted": state == "yours", "movie": movie, "options": options}


async def test_votes_on_a_shared_account(hass, ask, hass_admin_user, aioclient_mock):
    """Each vote once, as seen by whoever has to answer it."""
    hass_admin_user.name = "Tablet"
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{URL}/api/votes?as={SAM}", json={"votes": [_view("theirs", movie=None, other="Alex")]})
    poster = MOVIE | {"poster": f"api/poster/{SAM}/m1?tag=x"}
    aioclient_mock.get(f"{URL}/api/votes?as={ALEX}", json={"votes": [_view("yours", movie=poster)]})
    answer = await ask("votes")
    assert answer["shared"] is True
    [vote] = answer["votes"]
    assert (vote["person"], vote["name"], vote["state"], vote["with"], vote["wanted"]) == (ALEX, "Alex", "yours", "Sam", True)
    assert vote["movie"]["backdrop"] is None
    assert vote["movie"]["poster"].startswith(f"/api/{DOMAIN}/picture/")


async def test_votes_on_your_own_account(hass, ask, hass_admin_user, aioclient_mock):
    """Only yours, with the options when there's a choice."""
    hass_admin_user.name = "Sam"
    two = [MOVIE, MOVIE | {"id": "m2", "title": "Second"}]
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{URL}/api/votes?as={SAM}", json={"votes": [_view("yours", movie=None, options=two, other="Alex")]})
    answer = await ask("votes")
    [vote] = answer["votes"]
    assert (answer["shared"], vote["person"], [m["title"] for m in vote["options"]], vote["titles"]) == (False, SAM, ["The Paper Jury", "Second"], ["The Paper Jury", "Second"])
    assert len(aioclient_mock.mock_calls) == 1, "nobody else's"


async def test_answering_clearing_and_trailers(hass, ask, hass_admin_user, aioclient_mock):
    """Passed on to Off the Shelf as the person."""
    hass_admin_user.name = "Alex"
    for path in ("votes/answer", "votes/end"):
        aioclient_mock.post(f"{URL}/api/{path}", json={"votes": []})
    aioclient_mock.get(f"{URL}/api/trailer", json={"id": "dQw4w9WgXcQ"})
    assert await ask("answer", person=ALEX, vote="v1", movie="m2", yes=True) == {}
    assert await ask("end", person=ALEX, vote="v1") == {}
    calls = {call[1].path: call for call in aioclient_mock.mock_calls}
    assert (calls["/api/votes/answer"][1].query, calls["/api/votes/answer"][2]) == ({"as": ALEX}, {"id": "v1", "movie": "m2", "yes": True})
    assert calls["/api/votes/end"][2] == {"id": "v1"}
    found = await ask("trailer", person=ALEX, trailers=["abc", "dQw4w9WgXcQ"], tmdb=603)
    assert found == {"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"}
    assert calls_now(aioclient_mock, "/api/trailer").query == {"as": ALEX, "ids": "dQw4w9WgXcQ", "tmdb": "603"}
    assert (await ask("end", person=SAM, vote="v1"))["code"] == "unauthorized"


def calls_now(mock, path):
    """The last request to a path."""
    return next(call[1] for call in reversed(mock.mock_calls) if call[1].path == path)


async def test_clearing_from_an_automation(hass, entry, answers):
    """Clears tonight's movie for both, and does nothing when there isn't one."""
    mock = answers(status=HOUSEHOLD)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await hass.services.async_call(DOMAIN, "clear", {"config_entry_id": entry.entry_id}, blocking=True)
    assert not [call for call in mock.mock_calls if call[1].path == "/api/votes/end"]

    tonight = {"id": "v9", "people": [{"id": SAM, "name": "Sam", "yes": True}], "state": "agreed", "turn": None, "movie": MOVIE}
    mock = answers(votes=[tonight], status=HOUSEHOLD)
    mock.post(f"{URL}/api/votes/end", json={"votes": []})
    await hass.services.async_call(DOMAIN, "clear", {"config_entry_id": entry.entry_id}, blocking=True)
    ended = calls_now(mock, "/api/votes/end")
    assert ended.query == {}, "for everyone, not as one person"
    assert next(call[2] for call in mock.mock_calls if call[1].path == "/api/votes/end") == {"id": "v9"}


async def test_searching_and_requesting(hass, ask, hass_admin_user, aioclient_mock):
    """As the person, with library pictures passed through Home Assistant."""
    hass_admin_user.name = "Sam"
    found = [MOVIE | {"poster": f"api/poster/{SAM}/m1?tag=x", "also": ["Netflix"]}, MOVIE | {"id": "tmdb-5", "services": [], "tmdb": "5"}]
    aioclient_mock.get(f"{URL}/api/search", json={"movies": found, "trouble": ""})
    answer = await ask("search", person=SAM, query="paper jury")
    assert [m["id"] for m in answer["movies"]] == ["m1", "tmdb-5"]
    assert answer["movies"][0]["poster"].startswith(f"/api/{DOMAIN}/picture/")
    assert answer["movies"][0]["also"] == ["Netflix"]
    assert calls_now(aioclient_mock, "/api/search").query == {"as": SAM, "q": "paper jury"}

    aioclient_mock.get(f"{URL}/api/seerr", json={"state": "requested", "waiting": True})
    assert await ask("seerr", person=SAM, tmdb="5") == {"state": "requested", "waiting": True}
    aioclient_mock.post(f"{URL}/api/seerr/request", json={"state": "requested", "waiting": False})
    assert await ask("request", person=SAM, tmdb="5") == {"state": "requested", "waiting": False}
    sent = next(call for call in aioclient_mock.mock_calls if call[1].path == "/api/seerr/request")
    assert (sent[1].query, sent[2]) == ({"as": SAM}, {"tmdb": 5})
    assert (await ask("request", person=ALEX, tmdb="5"))["code"] == "unauthorized"
    assert (await ask("seerr", person=SAM, tmdb="5; drop"))["code"] == "invalid_format"


async def test_ratings(hass, ask, hass_admin_user, aioclient_mock):
    """Passed on, and left out with an older app."""
    hass_admin_user.name = "Sam"
    aioclient_mock.get(f"{URL}/api/ratings", json={"imdb": 7.8, "rt": None})
    assert await ask("ratings", person=SAM, tmdb="603") == {"imdb": 7.8, "rt": None}
    assert calls_now(aioclient_mock, "/api/ratings").query == {"as": SAM, "tmdb": "603"}
    assert (await ask("ratings", person=SAM, tmdb="x"))["code"] == "invalid_format"
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{URL}/api/ratings", json={"error": "Not found"}, status=404)
    assert await ask("ratings", person=SAM, tmdb="603") == {"imdb": None, "rt": None}


async def test_older_apps_and_no_seerr(hass, ask, hass_admin_user, aioclient_mock):
    """No Request button, rather than an error."""
    hass_admin_user.name = "Sam"
    aioclient_mock.get(f"{URL}/api/seerr", json={"error": "Not found"}, status=404)
    assert await ask("seerr", person=SAM, tmdb="5") == {"state": None}


async def test_sending_what_was_searched_for(hass, ask, hass_admin_user, aioclient_mock):
    """A no to it ends the vote, as in the app."""
    hass_admin_user.name = "Sam"
    aioclient_mock.post(f"{URL}/api/votes/send", json={"votes": []})
    await ask("send", person=SAM, to=ALEX, movie="tmdb-5", specific=True)
    sent = next(call[2] for call in aioclient_mock.mock_calls if call[1].path == "/api/votes/send")
    assert sent == {"to": ALEX, "movie": "tmdb-5", "filters": {}, "specific": True}


def _poll(state="open", phase="voting", answer="waiting", chooser=None, mine=False):
    return {
        "id": "p1", "kind": "poll", "state": state, "phase": phase, "reason": None, "by": {"id": SAM, "name": "Sam"}, "mine": mine,
        "people": [{"id": SAM, "name": "Sam", "answer": "in"}, {"id": ALEX, "name": "Alex", "answer": answer}],
        "movie": MOVIE | {"poster": f"api/poster/{SAM}/m1?tag=x"}, "options": None, "sentBy": {"id": SAM, "name": "Sam"},
        "answer": answer, "picks": [], "need": 2, "ins": 1, "chooser": chooser, "next": None, "deadline": 1,
    }


async def test_polls_on_a_shared_account(hass, ask, hass_admin_user, aioclient_mock):
    """Each poll once, as seen by whoever has to answer it."""
    hass_admin_user.name = "Tablet"
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{URL}/api/votes?as={SAM}", json={"votes": [], "polls": [_poll(answer="in", mine=True) | {"answer": "in"}]})
    aioclient_mock.get(f"{URL}/api/votes?as={ALEX}", json={"votes": [], "polls": [_poll()]})
    answer = await ask("votes")
    [poll] = answer["polls"]
    assert (poll["person"], poll["name"], poll["answer"], poll["by"], poll["mine"]) == (ALEX, "Alex", "waiting", "Sam", False)
    assert poll["movie"]["poster"].startswith(f"/api/{DOMAIN}/picture/")
    assert [p["name"] for p in poll["people"]] == ["Sam", "Alex"]
    assert all(call[1].query.get("polls") == "1" for call in aioclient_mock.mock_calls)


async def test_my_turn_after_a_tie(hass, ask, hass_admin_user, aioclient_mock):
    """Whoever picks next sees it as their turn."""
    hass_admin_user.name = "Alex"
    aioclient_mock.clear_requests()
    tie = _poll(phase="choosing", answer="no", chooser={"id": ALEX, "name": "Alex"}) | {"next": {"id": SAM, "name": "Sam"}}
    aioclient_mock.get(f"{URL}/api/votes?as={ALEX}", json={"votes": [], "polls": [tie]})
    [poll] = (await ask("votes"))["polls"]
    assert (poll["my_turn"], poll["chooser"], poll["next"]) == (True, "Alex", "Sam")


async def test_older_apps_have_no_polls(hass, ask, hass_admin_user, aioclient_mock):
    """Without the beta, there are none, and nothing goes wrong."""
    hass_admin_user.name = "Alex"
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{URL}/api/votes?as={ALEX}", json={"votes": []})
    assert (await ask("votes"))["polls"] == []


async def test_poll_actions(hass, ask, hass_admin_user, aioclient_mock):
    """Each is passed on as the person."""
    hass_admin_user.name = "Alex"
    for path in ("answer", "decide", "surprise", "now", "cancel", "end", "start"):
        aioclient_mock.post(f"{URL}/api/polls/{path}", json={"polls": []})
    await ask("poll", person=ALEX, poll="p1", action="answer", answer="out")
    await ask("poll", person=ALEX, poll="p1", action="answer", picks=["m1"])
    await ask("poll", person=ALEX, poll="p1", action="pass")
    await ask("poll", person=ALEX, poll="p1", action="stop")
    await ask("poll", person=ALEX, poll="p1", action="surprise")
    await ask("start_poll", person=ALEX, to=[SAM, "kim"], movie="m1", minutes=15)
    sent = [(call[1].path, call[1].query, call[2]) for call in aioclient_mock.mock_calls if call[1].path.startswith("/api/polls/")]
    assert sent == [
        ("/api/polls/answer", {"as": ALEX}, {"id": "p1", "answer": "out", "picks": None}),
        ("/api/polls/answer", {"as": ALEX}, {"id": "p1", "answer": None, "picks": ["m1"]}),
        ("/api/polls/decide", {"as": ALEX}, {"id": "p1", "choice": "pass"}),
        ("/api/polls/decide", {"as": ALEX}, {"id": "p1", "choice": "end"}),
        ("/api/polls/surprise", {"as": ALEX}, {"id": "p1"}),
        ("/api/polls/start", {"as": ALEX}, {"to": [SAM, "kim"], "movie": "m1", "minutes": 15, "specific": False, "filters": {}}),
    ]
    assert (await ask("poll", person=ALEX, poll="p1", action="delete"))["code"] == "invalid_format"
    assert (await ask("start_poll", person=ALEX, to=[SAM], movie="m1", minutes=20))["code"] == "invalid_format"
