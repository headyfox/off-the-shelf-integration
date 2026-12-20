"""Brings the dashboard cards along, so there's nothing to add by hand."""

import asyncio
import hashlib
from http import HTTPStatus
from pathlib import Path

from aiohttp import web

from homeassistant.components.http import HomeAssistantView, StaticPathConfig
from homeassistant.components.lovelace.const import LOVELACE_DATA
from homeassistant.components.lovelace.resources import ResourceStorageCollection
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.util.hass_dict import HassKey

from .api import OffTheShelfError
from .const import DOMAIN, LOGGER

CARDS_URL = f"/{DOMAIN}/cards.js"
CARDS_FILE = Path(__file__).parent / "www" / "cards.js"
PICTURES = ("image/jpeg", "image/png", "image/webp", "image/gif", "image/avif", "image/svg+xml")
PICTURE_HEADERS = {
    "Cache-Control": "private, max-age=86400",
    "X-Content-Type-Options": "nosniff",
    # An svg can hold a script. This stops it from running if someone opens the picture by itself
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox",
}
ADDRESS: HassKey[str] = HassKey(f"{DOMAIN}_cards")
LOCK: HassKey[asyncio.Lock] = HassKey(f"{DOMAIN}_cards_lock")


class PictureView(HomeAssistantView):
    """Posters from the library. They need the key, which stays in Home Assistant."""

    url = (
        f"/api/{DOMAIN}/picture/{{entry_id}}/{{kind:poster|backdrop}}"
        "/{owner:[0-9a-fA-F-]{36}}/{movie:[0-9a-zA-Z-]+}"
    )
    name = f"api:{DOMAIN}:picture"

    def __init__(self, hass: HomeAssistant) -> None:
        """Remember where the connections are."""
        self.hass = hass

    async def get(self, request: web.Request, entry_id: str, kind: str, owner: str, movie: str) -> web.Response:
        """One picture."""
        entry = self.hass.config_entries.async_get_entry(entry_id)
        if entry is None or entry.domain != DOMAIN or entry.state is not ConfigEntryState.LOADED:
            return web.Response(status=HTTPStatus.NOT_FOUND)
        try:
            content_type, body = await entry.runtime_data.api.picture(kind, owner, movie)
        except OffTheShelfError:
            return web.Response(status=HTTPStatus.NOT_FOUND)
        if content_type not in PICTURES:
            return web.Response(status=HTTPStatus.NOT_FOUND)
        return web.Response(body=body, content_type=content_type, headers=PICTURE_HEADERS)


async def serve_cards(hass: HomeAssistant) -> None:
    """Make the cards' file available. Its address changes when the file does, so browsers don't keep an old one."""
    content = await hass.async_add_executor_job(CARDS_FILE.read_bytes)
    hass.data[ADDRESS] = f"{CARDS_URL}?v={hashlib.sha256(content).hexdigest()[:10]}"
    hass.data[LOCK] = asyncio.Lock()
    await hass.http.async_register_static_paths([StaticPathConfig(CARDS_URL, str(CARDS_FILE), True)])
    hass.http.register_view(PictureView(hass))


def _is_ours(url: str) -> bool:
    return url.partition("?")[0] == CARDS_URL


async def add_cards(hass: HomeAssistant) -> None:
    """Add the file to the dashboards' resources, or correct the address that's there."""
    # Loading it as an extra module would be simpler, but since 2026.9 that can run too early for cards to be found
    if (lovelace := hass.data.get(LOVELACE_DATA)) is None:
        return
    resources, address = lovelace.resources, hass.data[ADDRESS]
    async with hass.data[LOCK]:
        if not isinstance(resources, ResourceStorageCollection):
            if not any(_is_ours(item["url"]) for item in resources.async_items()):
                LOGGER.warning("To use the cards, add %s to the resources in your YAML, as a module", CARDS_URL)
            return
        await resources.async_get_info()  # loads them, if nothing has yet
        ours = [item for item in resources.async_items() if _is_ours(item["url"])]
        if not ours:
            await resources.async_create_item({"res_type": "module", "url": address})
        elif ours[0]["url"] != address:
            await resources.async_update_item(ours[0]["id"], {"url": address})
        for extra in ours[1:]:
            await resources.async_delete_item(extra["id"])


async def remove_cards(hass: HomeAssistant) -> None:
    """Take it out again, once the last connection is removed."""
    if (lovelace := hass.data.get(LOVELACE_DATA)) is None:
        return
    resources = lovelace.resources
    if not isinstance(resources, ResourceStorageCollection):
        return
    await resources.async_get_info()
    for item in [item for item in resources.async_items() if _is_ours(item["url"])]:
        await resources.async_delete_item(item["id"])
