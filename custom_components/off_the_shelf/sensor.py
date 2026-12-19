"""What's happening with the vote, and tonight's movie."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorEntityDescription
from homeassistant.const import CONF_URL
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import OffTheShelfCoordinator, OffTheShelfData, OffTheShelfEntry

PARALLEL_UPDATES = 0
# Off the Shelf's word for it, and ours
VOTE_STATES = {"yours": "your_turn", "theirs": "waiting", "agreed": "agreed", "none": "no_match"}


def _tonight(data: OffTheShelfData) -> dict[str, Any] | None:
    return next((vote for vote in data.votes if vote["state"] == "agreed"), None)


def _about(vote: dict[str, Any] | None) -> dict[str, Any]:
    movie = (vote or {}).get("movie") or {}
    return {
        "person": vote["with"]["name"] if vote else None,
        "movie": movie.get("title"),
        "year": movie.get("year"),
        "minutes": movie.get("minutes"),
    }


@dataclass(frozen=True, kw_only=True)
class OffTheShelfSensorDescription(SensorEntityDescription):
    """A sensor, and how to fill it in."""

    value: Callable[[OffTheShelfData], str | None]
    attributes: Callable[[OffTheShelfData], dict[str, Any]]


SENSORS = (
    OffTheShelfSensorDescription(
        key="vote",
        translation_key="vote",
        device_class=SensorDeviceClass.ENUM,
        options=["idle", *VOTE_STATES.values()],
        value=lambda data: VOTE_STATES.get(data.vote["state"]) if data.vote else "idle",
        attributes=lambda data: _about(data.vote),
    ),
    OffTheShelfSensorDescription(
        key="tonight",
        translation_key="tonight",
        value=lambda data: vote["movie"]["title"] if (vote := _tonight(data)) else None,
        attributes=lambda data: {k: v for k, v in _about(_tonight(data)).items() if k != "movie"},
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry: OffTheShelfEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the sensors."""
    async_add_entities(OffTheShelfSensor(entry.runtime_data, description) for description in SENSORS)


class OffTheShelfSensor(CoordinatorEntity[OffTheShelfCoordinator], SensorEntity):
    """One of the sensors above."""

    _attr_has_entity_name = True
    entity_description: OffTheShelfSensorDescription

    def __init__(self, coordinator: OffTheShelfCoordinator, description: OffTheShelfSensorDescription) -> None:
        """Belong to the person whose key it is."""
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self.entity_description = description
        self._attr_unique_id = f"{entry.unique_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.unique_id or entry.entry_id)},
            name=f"Off the Shelf {entry.title}",
            manufacturer="Off the Shelf",
            sw_version=coordinator.data.status.get("version"),
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=entry.data[CONF_URL],
        )

    @property
    def native_value(self) -> str | None:
        """The state."""
        return self.entity_description.value(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """A little more about the movie."""
        return self.entity_description.attributes(self.coordinator.data)
