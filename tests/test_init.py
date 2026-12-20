"""The sensors, the action, and keeping up to date."""

from aiohttp import ClientConnectionError
import pytest
from pytest_homeassistant.common import async_fire_time_changed

from custom_components.off_the_shelf.const import DOMAIN, UPDATE_EVERY
from custom_components.off_the_shelf.diagnostics import async_get_config_entry_diagnostics
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.util import dt as dt_util

from .conftest import HOUSEHOLD, KEY, MOVIE, URL, a_shared_vote, a_vote

VOTE = "sensor.off_the_shelf_sam_vote"
TONIGHT = "sensor.off_the_shelf_sam_tonight_s_movie"


async def start(hass, entry):
    """Set it up."""
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def wait(hass):
    """Until the next look."""
    async_fire_time_changed(hass, dt_util.utcnow() + UPDATE_EVERY * 2)
    await hass.async_block_till_done(wait_background_tasks=True)


async def test_sensors_follow_a_vote(hass, entry, answers):
    """From nothing, through a vote, to tonight's movie."""
    answers()
    await start(hass, entry)
    assert entry.state is ConfigEntryState.LOADED
    assert hass.states.get(VOTE).state == "idle"
    assert hass.states.get(TONIGHT).state == "unknown"

    for state, shown, turn in (("yours", "your_turn", "Sam"), ("theirs", "waiting", "Alex"), ("agreed", "agreed", None)):
        answers([a_vote(state)])
        await wait(hass)
        vote = hass.states.get(VOTE)
        assert vote.state == shown
        assert (vote.attributes["people"], vote.attributes["movie"]) == (["Sam", "Alex"], "The Paper Jury")
        assert vote.attributes["waiting_for"] == turn
    assert hass.states.get(TONIGHT).state == "The Paper Jury"
    assert hass.states.get(TONIGHT).attributes["year"] == 1994

    answers([a_vote("theirs", movie=None)])
    await wait(hass)
    assert hass.states.get(VOTE).attributes["movie"] is None, "they're still choosing"
    answers([a_vote("none", movie=None)])
    await wait(hass)
    assert hass.states.get(VOTE).state == "no_match"
    answers([a_vote("something new")])
    await wait(hass)
    assert hass.states.get(VOTE).state == "unknown", "a newer Off the Shelf doesn't break it"


async def test_the_most_urgent_vote_is_shown(hass, entry, answers):
    """With several people to vote with."""
    answers([a_vote("theirs", name="Kim"), a_vote("agreed", name="Jo"), a_vote("yours")])
    await start(hass, entry)
    assert hass.states.get(VOTE).attributes["people"] == ["Sam", "Alex"]
    assert hass.states.get(TONIGHT).attributes["people"] == ["Sam", "Jo"]


async def test_a_key_for_everyone(hass, entry, answers):
    """Doesn't take sides, and clears when either person does."""
    hass.config_entries.async_update_entry(entry, title="Everyone", unique_id="h" * 32)
    vote, tonight = "sensor.off_the_shelf_vote", "sensor.off_the_shelf_tonight_s_movie"
    answers([a_shared_vote("open", "id-alex")], HOUSEHOLD)
    await start(hass, entry)
    assert hass.states.get(vote).state == "waiting"
    assert hass.states.get(vote).attributes["waiting_for"] == "Alex"
    answers([a_shared_vote("open", "id-sam", movie=None)], HOUSEHOLD)
    await wait(hass)
    assert (hass.states.get(vote).attributes["waiting_for"], hass.states.get(vote).attributes["movie"]) == ("Sam", None)
    answers([a_shared_vote("agreed")], HOUSEHOLD)
    await wait(hass)
    assert (hass.states.get(vote).state, hass.states.get(tonight).state) == ("agreed", "The Paper Jury")
    answers([], HOUSEHOLD)
    await wait(hass)
    assert (hass.states.get(vote).state, hass.states.get(tonight).state) == ("idle", "unknown")


async def test_pick_for_someone(hass, entry, answers):
    """By name, with a key for everyone."""
    mock = answers(status=HOUSEHOLD)
    await start(hass, entry)
    mock.post(f"{URL}/api/pick?as=id-alex", json={"movie": MOVIE, "problem": "", "trouble": ""})
    assert (await pick(hass, entry, person=" alex "))["movie"]["title"] == "The Paper Jury"
    with pytest.raises(ServiceValidationError) as problem:
        await pick(hass, entry, person="Kim")
    assert problem.value.translation_placeholders == {"name": "Kim", "people": "Sam, Alex"}


async def test_a_personal_key_only_picks_for_its_owner(hass, entry, answers):
    """And says so before asking."""
    answers()
    await start(hass, entry)
    with pytest.raises(ServiceValidationError):
        await pick(hass, entry, person="Alex")


async def test_it_comes_back_by_itself(hass, entry, answers, aioclient_mock):
    """After the container was down."""
    answers()
    await start(hass, entry)
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{URL}/api/status", exc=ClientConnectionError())
    await wait(hass)
    assert hass.states.get(VOTE).state == "unavailable"
    answers()
    await wait(hass)
    assert hass.states.get(VOTE).state == "idle"


async def test_down_at_the_start(hass, entry, aioclient_mock):
    """Home Assistant tries again later."""
    aioclient_mock.get(f"{URL}/api/status", exc=ClientConnectionError())
    await start(hass, entry)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_a_cancelled_key_asks_for_a_new_one(hass, entry, answers, aioclient_mock):
    """Rather than failing quietly."""
    answers()
    await start(hass, entry)
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{URL}/api/status", json={"error": "That key doesn’t work."}, status=401)
    await wait(hass)
    assert [flow["context"]["source"] for flow in hass.config_entries.flow.async_progress()] == [SOURCE_REAUTH]


async def test_unload(hass, entry, answers):
    """Disconnecting leaves nothing running."""
    answers()
    await start(hass, entry)
    await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


async def pick(hass, entry, **given):
    """Use the action the way a script does."""
    data = {"config_entry_id": entry.entry_id, **given}
    return await hass.services.async_call(DOMAIN, "pick", data, blocking=True, return_response=True)


async def test_pick(hass, entry, answers):
    """Passes the filters on and gives the movie back."""
    mock = answers()
    await start(hass, entry)
    mock.post(f"{URL}/api/pick", json={"library": 5, "streaming": None, "movie": MOVIE, "problem": "", "trouble": ""})
    response = await pick(hass, entry, together=True, genre="Comedy", length=120.0, unwatched=True)
    assert mock.mock_calls[-1][2] == {"who": "together", "filters": {"genre": "Comedy", "length": 120, "unwatched": True}}
    assert (response["movie"]["title"], response["movie"]["poster"], response["problem"]) == ("The Paper Jury", None, None)

    mock.clear_requests()
    streamed = MOVIE | {"services": ["Netflix"], "poster": "https://image.tmdb.org/x.jpg"}
    mock.post(f"{URL}/api/pick", json={"movie": streamed, "problem": "", "trouble": ""})
    assert (await pick(hass, entry))["movie"]["poster"] == "https://image.tmdb.org/x.jpg"
    assert mock.mock_calls[-1][2] == {"filters": {"unwatched": False}}

    mock.clear_requests()
    mock.post(f"{URL}/api/pick", json={"movie": None, "problem": "Nothing matches.", "trouble": ""})
    assert await pick(hass, entry) == {"movie": None, "problem": "Nothing matches."}


async def test_pick_problems(hass, entry, answers):
    """Off the Shelf's own explanation is passed on."""
    mock = answers()
    await start(hass, entry)
    mock.post(f"{URL}/api/pick", json={"error": "That person isn’t here any more."}, status=404)
    with pytest.raises(HomeAssistantError) as problem:
        await pick(hass, entry, together=True)
    assert problem.value.translation_placeholders == {"reason": "That person isn’t here any more."}
    await hass.config_entries.async_unload(entry.entry_id)
    with pytest.raises(ServiceValidationError):
        await pick(hass, entry)


async def test_diagnostics_give_nothing_away(hass, entry, answers):
    """They get attached to public issues."""
    answers([a_vote("yours")])
    await start(hass, entry)
    report = str(await async_get_config_entry_diagnostics(hass, entry))
    assert "0.3.0" in report
    for private in (KEY, "shelf.local", "Sam", "Alex", "Paper Jury"):
        assert private not in report
