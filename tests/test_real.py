"""With a real Off the Shelf, running its demo. OTS_URL says where. Skipped without it."""

import os

import aiohttp
import pytest

from custom_components.off_the_shelf.api import KeyRefused, OffTheShelf
from custom_components.off_the_shelf.const import DOMAIN
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.const import CONF_API_KEY, CONF_URL
from homeassistant.data_entry_flow import FlowResultType

URL = os.environ.get("OTS_URL", "")
pytestmark = [pytest.mark.skipif(not URL, reason="OTS_URL isn't set"), pytest.mark.usefixtures("socket_enabled")]


class Browser:
    """Someone signed in to Off the Shelf."""

    def __init__(self, session, name):
        """Not signed in yet."""
        self.session, self.name, self.headers = session, name, {}

    async def ask(self, path, body=None):
        """Like the page does."""
        method = "GET" if body is None else "POST"
        async with self.session.request(method, f"{URL}/api/{path}", json=body, headers=self.headers) as response:
            data = await response.json()
            assert response.status == 200, data
            return data

    async def sign_in(self):
        """And agree to share."""
        self.headers = {"X-Session": (await self.ask("login", {"user": self.name, "password": "correct"}))["session"]}
        await self.ask("me", {"share": True})
        self.id = (await self.ask("status"))["me"]["id"]
        return self


async def test_all_of_it(hass):
    """Connect with a key, pick, and follow a vote to the end."""
    async with aiohttp.ClientSession() as session:
        sam, alex = await Browser(session, "sam").sign_in(), await Browser(session, "alex").sign_in()
        made = await sam.ask("keys/new", {"name": "Home Assistant"})

        form = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
        wrong = await hass.config_entries.flow.async_configure(form["flow_id"], {CONF_URL: URL, CONF_API_KEY: "ots_wrong"})
        assert wrong["errors"] == {"base": "invalid_auth"}
        done = await hass.config_entries.flow.async_configure(form["flow_id"], {CONF_URL: URL, CONF_API_KEY: made["key"]})
        assert done["type"] is FlowResultType.CREATE_ENTRY
        await hass.async_block_till_done()
        entry = done["result"]
        assert entry.state is ConfigEntryState.LOADED
        assert hass.states.get("sensor.off_the_shelf_sam_vote").state == "idle"

        data = {"config_entry_id": entry.entry_id, "together": True, "genre": "Comedy", "unwatched": True}
        answer = await hass.services.async_call(DOMAIN, "pick", data, blocking=True, return_response=True)
        assert answer["problem"] is None
        assert answer["movie"]["title"]

        async def look():
            await entry.runtime_data.async_refresh()
            await hass.async_block_till_done()
            return hass.states.get("sensor.off_the_shelf_sam_vote").state

        mine = (await sam.ask("pick", {"who": sam.id}))["movie"]
        await sam.ask("votes/send", {"to": alex.id, "movie": mine["id"], "filters": {}})
        assert await look() == "waiting"
        vote = (await alex.ask("votes"))["votes"][0]
        vote = (await alex.ask("votes/answer", {"id": vote["id"], "movie": mine["id"], "yes": False}))["votes"][0]
        assert await look() == "waiting"
        await alex.ask("votes/answer", {"id": vote["id"], "movie": vote["movie"]["id"], "yes": True})
        assert await look() == "your_turn"
        await sam.ask("votes/answer", {"id": vote["id"], "movie": vote["movie"]["id"], "yes": True})
        assert await look() == "agreed"
        assert hass.states.get("sensor.off_the_shelf_sam_tonight_s_movie").state == vote["movie"]["title"]

        await sam.ask("keys/cancel", {"id": made["keys"][0]["id"]})
        with pytest.raises(KeyRefused):
            await OffTheShelf(session, URL, made["key"]).status()


async def test_a_key_for_everyone(hass):
    """One connection for both people, which clears when either of them does."""
    async with aiohttp.ClientSession() as session:
        sam, alex = await Browser(session, "sam").sign_in(), await Browser(session, "alex").sign_in()
        made = await sam.ask("keys/new", {"name": "Home Assistant", "household": True})
        if not made["keys"][-1].get("household"):
            pytest.skip("this version of Off the Shelf doesn't have keys for everyone")
        form = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
        given = {CONF_URL: URL, CONF_API_KEY: made["key"]}
        entry = (await hass.config_entries.flow.async_configure(form["flow_id"], given))["result"]
        await hass.async_block_till_done()

        async def look():
            await entry.runtime_data.async_refresh()
            await hass.async_block_till_done()
            state = hass.states.get("sensor.off_the_shelf_vote")
            return state.state, state.attributes["waiting_for"]

        data = {"config_entry_id": entry.entry_id, "person": "alex"}
        answer = await hass.services.async_call(DOMAIN, "pick", data, blocking=True, return_response=True)
        movie = answer["movie"]["id"]
        await alex.ask("votes/send", {"to": sam.id, "movie": movie, "filters": {}})
        assert await look() == ("waiting", "sam")
        vote = (await sam.ask("votes"))["votes"][0]
        await sam.ask("votes/answer", {"id": vote["id"], "movie": movie, "yes": True})
        assert await look() == ("agreed", None)
        assert hass.states.get("sensor.off_the_shelf_tonight_s_movie").state == answer["movie"]["title"]
        await alex.ask("votes/end", {"id": vote["id"]})
        assert await look() == ("idle", None)
        await sam.ask("votes/end", {"id": vote["id"]})
        await sam.ask("keys/cancel", {"id": made["keys"][-1]["id"]})
