"""A report to attach to an issue, without the key or anyone's names, movies or addresses."""

from typing import Any

from homeassistant.core import HomeAssistant

from .coordinator import OffTheShelfEntry


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: OffTheShelfEntry) -> dict[str, Any]:
    """Only what helps to find a problem."""
    coordinator = entry.runtime_data
    status = coordinator.data.status
    return {
        "version": status.get("version"),
        "household": bool(status.get("household")),
        "https": entry.data["url"].startswith("https"),
        "last_update_success": coordinator.last_update_success,
        "people": len(status.get("people", [])),
        "together": status.get("together"),
        "streaming_services": len(status.get("streaming", [])),
        "votes": [vote.state for vote in coordinator.data.votes],
    }
