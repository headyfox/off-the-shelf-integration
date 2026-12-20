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
from .coordinator import VOTE_STATES, OffTheShelfCoordinator, OffTheShelfData, OffTheShelfEntry, Vote

PARALLEL_UPDATES = 0


def _about(vote: Vote | None) -> dict[str, Any]:
    movie = vote.movie if vote else {}
    return {
        "people": vote.people if vote else [],
        "movie": movie.get("title"),
        "year": movie.get("year"),
        "minutes": movie.get("minutes"),
    }


@dataclass(frozen=True, kw_only=True)
class OffTheShelfSensorDescription(SensorEntityDescription):
    """A sensor, and how to fill it in."""

    value: Callable[[OffTheShelfData], str | None]
    attributes: Callable[[OffTheShelfData], dict[str, Any]]


def device_for(coordinator: OffTheShelfCoordinator) -> DeviceInfo:
    """One device for each connection: the person whose key it is, or everyone."""
    entry = coordinator.config_entry
    return DeviceInfo(
        identifiers={(DOMAIN, entry.unique_id or entry.entry_id)},
        name="Off the Shelf" if coordinator.data.status.get("household") else f"Off the Shelf {entry.title}",
        manufacturer="Off the Shelf",
        sw_version=coordinator.data.status.get("version"),
        entry_type=DeviceEntryType.SERVICE,
        configuration_url=entry.data[CONF_URL],
    )


SENSORS = (
    OffTheShelfSensorDescription(
        key="vote",
        translation_key="vote",
        device_class=SensorDeviceClass.ENUM,
        options=["idle", *VOTE_STATES],
        value=lambda data: data.vote.state if data.vote else "idle",
        attributes=lambda data: {"waiting_for": data.vote.waiting_for if data.vote else None} | _about(data.vote),
    ),
    OffTheShelfSensorDescription(
        key="tonight",
        translation_key="tonight",
        value=lambda data: data.tonight.movie.get("title") if data.tonight else None,
        attributes=lambda data: {k: v for k, v in _about(data.tonight).items() if k != "movie"},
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
        """Belong to the person whose key it is, or to everyone."""
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self.entity_description = description
        self._attr_unique_id = f"{entry.unique_id}_{description.key}"
        self._attr_device_info = device_for(coordinator)

    @property
    def native_value(self) -> str | None:
        """The state."""
        return self.entity_description.value(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """A little more about the movie."""
        return self.entity_description.attributes(self.coordinator.data)
