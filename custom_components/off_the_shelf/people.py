"""Which Home Assistant account belongs to whom in Off the Shelf."""

from dataclasses import dataclass

from homeassistant.auth.models import User
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback

from .const import CONF_ACCOUNTS, DOMAIN
from .coordinator import OffTheShelfCoordinator, OffTheShelfEntry


@dataclass
class Person:
    """Someone Home Assistant can pick and vote for."""

    id: str
    name: str
    coordinator: OffTheShelfCoordinator

    @property
    def as_id(self) -> str | None:
        """A key for everyone has to say who it's for. A key of their own always means them."""
        return self.id if self.coordinator.data.status.get("household") else None

    def is_user(self, user: User) -> bool:
        """Whether this is their account: as chosen in the options, or else the one with the same name."""
        chosen = self.coordinator.config_entry.options.get(CONF_ACCOUNTS, {})
        if self.id in chosen:
            return chosen[self.id] == user.id
        return (user.name or "").strip().casefold() == self.name.strip().casefold()


@callback
def people_of(entry: OffTheShelfEntry) -> list[Person]:
    """Everyone one connection covers."""
    coordinator = entry.runtime_data
    status = coordinator.data.status
    people = status["people"] if status.get("household") else [status["me"]]
    return [Person(person["id"], person["name"], coordinator) for person in people]


@callback
def all_people(hass: HomeAssistant) -> list[Person]:
    """Everyone the working connections cover, each once. A key for everyone comes before their own."""
    entries = [e for e in hass.config_entries.async_entries(DOMAIN) if e.state is ConfigEntryState.LOADED]
    entries.sort(key=lambda entry: not entry.runtime_data.data.status.get("household"))
    found: dict[str, Person] = {}
    for entry in entries:
        for person in people_of(entry):
            found.setdefault(person.id, person)
    return list(found.values())
