"""The local protocol that last worked for each collector, across restarts.

Discovery tries the protocols one after another, and one that gets no answer
can take two minutes to give up. That was paid after every restart (#125).
"""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.core import HomeAssistant

from ..storage import STORE_LOCAL_DRIVER, entry_store

_LOGGER = logging.getLogger(__name__)


class DriverMemory:
    """Remember a driver key per collector address for one config entry."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        """Bind the entry's store without reading it."""
        self._store = entry_store(hass, entry_id, STORE_LOCAL_DRIVER)
        self._drivers: dict[str, str] = {}

    async def async_load(self) -> None:
        """Read what is stored. Without it, discovery is only slower."""
        try:
            stored: Any = await self._store.async_load()
        except Exception as err:  # pylint: disable=broad-except
            _LOGGER.warning("Unable to load the remembered local protocol: %s", err)
            return
        if isinstance(stored, dict):
            self._drivers = {
                address: key
                for address, key in stored.items()
                if isinstance(address, str) and isinstance(key, str)
            }

    def recall(self, collector_ip: str) -> str | None:
        """Return the driver that last worked for this collector."""
        return self._drivers.get(collector_ip)

    async def async_remember(self, collector_ip: str, driver_key: str) -> None:
        """Store a driver that has just returned a reading, if it is new."""
        if self._drivers.get(collector_ip) == driver_key:
            return
        self._drivers[collector_ip] = driver_key
        try:
            await self._store.async_save(dict(self._drivers))
        except Exception as err:  # pylint: disable=broad-except
            _LOGGER.warning("Unable to store the local protocol: %s", err)
