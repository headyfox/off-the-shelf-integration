"""Connecting, and what people are told when it doesn't work."""

from aiohttp import ClientConnectionError
import pytest

from custom_components.off_the_shelf.api import clean_url
from custom_components.off_the_shelf.const import DOMAIN
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_API_KEY, CONF_URL
from homeassistant.data_entry_flow import FlowResultType

from .conftest import HOUSEHOLD, KEY, STATUS, URL


async def fill_in(hass, url="shelf.local:8095", key=KEY):
    """Open the form and send it."""
    form = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert form["type"] is FlowResultType.FORM
    return await hass.config_entries.flow.async_configure(form["flow_id"], {CONF_URL: url, CONF_API_KEY: key})


def test_addresses():
    """The ways people type them."""
    for typed in ("192.168.1.20:8095", " http://192.168.1.20:8095/ ", "http://192.168.1.20:8095/settings#device"):
        assert clean_url(typed) == "http://192.168.1.20:8095"
    assert clean_url("https://movies.example.com/") == "https://movies.example.com"
    for wrong in ("", "ftp://x", "http://"):
        with pytest.raises(ValueError):
            clean_url(wrong)


async def test_connects(hass, answers):
    """The address is tidied up, and the entry is named after the key's owner."""
    mock = answers()
    result = await fill_in(hass, key=f" {KEY} ")
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Sam"
    assert result["data"] == {CONF_URL: URL, CONF_API_KEY: KEY}
    assert result["result"].unique_id == "id-sam"
    assert mock.mock_calls[0][3]["Authorization"] == f"Bearer {KEY}"


@pytest.mark.parametrize(
    ("answer", "error"),
    [
        ({"exc": ClientConnectionError()}, "cannot_connect"),
        ({"exc": TimeoutError()}, "cannot_connect"),
        ({"text": "<html>a router</html>"}, "cannot_connect"),
        ({"json": {"hello": "there"}}, "cannot_connect"),
        ({"json": {"error": "That key doesn’t work."}, "status": 401}, "invalid_auth"),
        ({"json": {"error": "Keys need https"}, "status": 403}, "needs_https"),
        ({"status": 301, "headers": {"Location": "https://shelf.local/"}}, "redirected"),
        ({"json": {"ready": True, "signedIn": False}}, "too_old"),
        ({"json": {"error": "Something went wrong."}, "status": 500}, "unknown"),
    ],
)
async def test_problems_are_explained_and_can_be_fixed(hass, aioclient_mock, answers, answer, error):
    """Each problem has its own message, and the form stays open."""
    aioclient_mock.get(f"{URL}/api/status", **answer)
    result = await fill_in(hass)
    assert result["errors"] == {"base": error}
    answers()
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_URL: URL, CONF_API_KEY: KEY})
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_not_an_address(hass):
    """Nothing is asked of something that can't be an address."""
    assert (await fill_in(hass, url="ftp://x"))["errors"] == {CONF_URL: "invalid_url"}


async def test_the_same_person_twice(hass, entry, answers):
    """Updates the one that's there."""
    answers()
    result = await fill_in(hass, key=KEY + "new")
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "already_configured")
    assert entry.data[CONF_API_KEY] == KEY + "new"


async def test_two_people(hass, entry, answers):
    """Each person has their own."""
    answers(status=STATUS | {"me": {"id": "id-alex", "name": "Alex"}})
    assert (await fill_in(hass))["type"] is FlowResultType.CREATE_ENTRY
    assert {e.title for e in hass.config_entries.async_entries(DOMAIN)} == {"Sam", "Alex"}


@pytest.mark.parametrize("how", ["start_reauth_flow", "start_reconfigure_flow"])
async def test_a_new_key(hass, entry, answers, how):
    """A new key is taken, unless it's someone else's."""
    answers(status=STATUS | {"me": {"id": "id-alex", "name": "Alex"}})
    given = {CONF_API_KEY: KEY + "new"} | ({CONF_URL: URL} if "reconfigure" in how else {})
    form = await getattr(entry, how)(hass)
    result = await hass.config_entries.flow.async_configure(form["flow_id"], given)
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "someone_else")
    assert entry.data[CONF_API_KEY] == KEY

    answers()
    form = await getattr(entry, how)(hass)
    result = await hass.config_entries.flow.async_configure(form["flow_id"], given)
    assert result["reason"] == ("reauth_successful" if "reauth" in how else "reconfigure_successful")
    assert entry.data == {CONF_URL: URL, CONF_API_KEY: KEY + "new"}
    await hass.async_block_till_done()


async def test_a_key_for_everyone(hass, entry, answers):
    """Belongs to the household, whoever made it, and can sit next to a personal one."""
    answers(status=HOUSEHOLD)
    result = await fill_in(hass)
    assert (result["title"], result["result"].unique_id) == ("Everyone", "h" * 32)
    answers(status=HOUSEHOLD | {"me": {"id": "id-alex", "name": "Alex"}})
    assert (await fill_in(hass, key=KEY + "new"))["reason"] == "already_configured", "made by another administrator"
    form = await entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(form["flow_id"], {CONF_API_KEY: KEY})
    assert result["reason"] == "someone_else"
    await hass.async_block_till_done()
