"""Off the Shelf: pick a movie, and vote on it together."""

from homeassistant.const import CONF_API_KEY, CONF_URL, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import OffTheShelf
from .blueprints import add_blueprints
from .const import DOMAIN
from .coordinator import OffTheShelfCoordinator, OffTheShelfEntry
from .frontend import add_cards, remove_cards, serve_cards
from .services import add_actions
from .websocket import add_commands

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.EVENT, Platform.SENSOR]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Add the actions and cards, which are there whether or not a container is connected."""
    add_actions(hass)
    add_commands(hass)
    await add_blueprints(hass)
    await serve_cards(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: OffTheShelfEntry) -> None:
    """Connect to one container."""
    api = OffTheShelf(async_get_clientsession(hass), entry.data[CONF_URL], entry.data[CONF_API_KEY])
    coordinator = OffTheShelfCoordinator(hass, entry, api)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await add_cards(hass)


async def async_unload_entry(hass: HomeAssistant, entry: OffTheShelfEntry) -> None:
    """Disconnect."""
    await hass.config_entries.async_unload_platforms_or_raise(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: OffTheShelfEntry) -> None:
    """Tidy up after the last connection."""
    if not [other for other in hass.config_entries.async_entries(DOMAIN) if other.entry_id != entry.entry_id]:
        await remove_cards(hass)
