"""Names and numbers used in more than one place."""

from datetime import timedelta
import logging

DOMAIN = "off_the_shelf"
LOGGER = logging.getLogger(__package__)
UPDATE_EVERY = timedelta(seconds=30)
