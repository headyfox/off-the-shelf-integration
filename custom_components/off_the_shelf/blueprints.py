"""Puts the blueprints where Home Assistant finds them, so there's nothing to import."""

from pathlib import Path
import shutil

from homeassistant.core import HomeAssistant

from .const import DOMAIN, LOGGER

OURS = Path(__file__).parent / "blueprints"


def _copy(target: Path) -> list[str]:
    """Only ones that aren't there yet, so changes made to them are kept."""
    target.mkdir(parents=True, exist_ok=True)
    added = []
    for blueprint in sorted(OURS.glob("*.yaml")):
        if not (target / blueprint.name).exists():
            shutil.copyfile(blueprint, target / blueprint.name)
            added.append(blueprint.name)
    return added


async def add_blueprints(hass: HomeAssistant) -> None:
    """Copy them into blueprints/automation/off_the_shelf."""
    target = Path(hass.config.path("blueprints", "automation", DOMAIN))
    try:
        added = await hass.async_add_executor_job(_copy, target)
    except OSError as err:
        LOGGER.warning("Couldn't add the Off the Shelf blueprints to %s: %s", target, err)
        return
    if added:
        LOGGER.info("Added the Off the Shelf blueprints: %s", ", ".join(added))
