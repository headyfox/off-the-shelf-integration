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
    assert await ask("options", person=SAM) == {"genres": ["Comedy"], "decades": [1990]}
    aioclient_mock.post(f"{URL}/api/votes/send", json={"votes": []})
    assert await ask("send", person=SAM, to=ALEX, movie="m1") == {}
    sent = next(call for call in aioclient_mock.mock_calls if call[1].path == "/api/votes/send")
    assert (sent[1].query, sent[2]) == ({"as": SAM}, {"to": ALEX, "movie": "m1", "filters": {}})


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
