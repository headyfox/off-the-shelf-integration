"""The votes event entity, and the blueprints that use it."""

from pytest_homeassistant.common import async_capture_events

from homeassistant.core import Event
from homeassistant.setup import async_setup_component

from .conftest import HOUSEHOLD, URL, a_shared_vote

ENTITY = "event.off_the_shelf_votes"


async def _now(hass, entry, answers, votes):
    """Off the Shelf says something new, and Home Assistant asks."""
    answers(votes=votes, status=HOUSEHOLD)
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()


async def test_what_fires(hass, entry, answers):
    """Each change once, and nothing for what was already going on."""
    answers(votes=[a_shared_vote("open", "id-sam")], status=HOUSEHOLD)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY).state == "unknown"

    seen = []
    hass.bus.async_listen("state_changed", lambda e: e.data["entity_id"] == ENTITY and seen.append(e.data["new_state"].attributes))

    await _now(hass, entry, answers, [a_shared_vote("open", "id-alex")])
    await _now(hass, entry, answers, [a_shared_vote("open", "id-alex")])
    await _now(hass, entry, answers, [a_shared_vote("agreed")])
    await _now(hass, entry, answers, [])
    await _now(hass, entry, answers, [a_shared_vote("none", movie=None) | {"id": "v-2"}])
    assert [(a["event_type"], a.get("person"), a["movie"]) for a in seen] == [
        ("turn", "Alex", "The Paper Jury"),
        ("agreed", None, "The Paper Jury"),
        ("cleared", None, "The Paper Jury"),
        ("no_match", None, None),
    ]
    assert seen[0]["people"] == ["Sam", "Alex"]


async def test_options(hass, entry, answers):
    """The titles to choose from."""
    answers(status=HOUSEHOLD)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    two = [{"id": "a", "title": "One"}, {"id": "b", "title": "Two"}]
    await _now(hass, entry, answers, [a_shared_vote("open", "id-alex", movie=None) | {"options": two}])
    state = hass.states.get(ENTITY)
    assert (state.attributes["event_type"], state.attributes["options"]) == ("turn", ["One", "Two"])


async def test_blueprints(hass, entry, answers, config_folder):
    """Copied in once, without replacing changes, and they work."""
    folder = config_folder / "blueprints" / "automation" / "off_the_shelf"
    folder.mkdir(parents=True)
    (folder / "clear.yaml").write_text("# changed\n")
    answers(status=HOUSEHOLD)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert sorted(path.name for path in folder.iterdir()) == ["agreed.yaml", "announce.yaml", "clear.yaml", "turn.yaml"]
    assert (folder / "clear.yaml").read_text() == "# changed\n"

    def use(path, **more):
        return {"use_blueprint": {"path": f"off_the_shelf/{path}", "input": {"votes": ENTITY, **more}}}

    def tell(name):
        return {"actions": [{"event": name, "event_data": {"person": "{{ person | default('') }}", "movie": "{{ movie }}"}}]}

    assert await async_setup_component(
        hass,
        "automation",
        {"automation": [use("turn.yaml", person=" alex ", **tell("alex_turn")), use("turn.yaml", person="Sam", **tell("sam_turn")), use("agreed.yaml", **tell("agreed"))]},
    )
    alex: list[Event] = async_capture_events(hass, "alex_turn")
    sam = async_capture_events(hass, "sam_turn")
    agreed = async_capture_events(hass, "agreed")
    await _now(hass, entry, answers, [a_shared_vote("open", "id-alex")])
    await _now(hass, entry, answers, [a_shared_vote("agreed")])
    assert [(e.data["person"], e.data["movie"]) for e in alex] == [("Alex", "The Paper Jury")]
    assert sam == []
    assert [e.data["movie"] for e in agreed] == ["The Paper Jury"]

    # after a restart, the entity coming back isn't news
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert len(agreed) == 1


async def test_polls(hass, entry, answers):
    """Agreed, cleared, and whose turn it is to pick after a tie."""
    answers(status=HOUSEHOLD)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    seen = []
    hass.bus.async_listen("state_changed", lambda e: e.data["entity_id"] == ENTITY and seen.append(e.data["new_state"].attributes))
    people = [{"id": "a", "name": "Sam", "answer": "in"}, {"id": "b", "name": "Alex", "answer": "no"}, {"id": "c", "name": "Kim", "answer": "out"}]
    movie = {"id": "m1", "title": "The Paper Jury", "year": 1994}

    async def now(polls):
        mock = answers(status=HOUSEHOLD)
        mock.clear_requests()
        mock.get(f"{URL}/api/status", json=HOUSEHOLD)
        mock.get(f"{URL}/api/votes", json={"votes": [], "polls": polls})
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()

    tie = {"id": "p1", "state": "open", "phase": "choosing", "people": people, "movie": movie, "chooser": {"id": "b", "name": "Alex"}}
    await now([tie])
    await now([tie])
    await now([tie | {"chooser": {"id": "a", "name": "Sam"}}])
    await now([tie | {"state": "agreed", "phase": None, "chooser": None}])
    await now([])
    assert [(a["event_type"], a.get("person"), a["people"]) for a in seen] == [
        ("turn", "Alex", ["Sam", "Alex"]),
        ("turn", "Sam", ["Sam", "Alex"]),
        ("agreed", None, ["Sam", "Alex"]),
        ("cleared", None, ["Sam", "Alex"]),
    ]
