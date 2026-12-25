"""The files this integration keeps under ``.storage`` for a config entry.

Every one is opened here, so removing the entry can remove all of them.
"""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN

STORE_AUTH = "auth"
STORE_CLOUD_SNAPSHOT = "cloud_snapshot"
STORE_DAILY_ENERGY = "qed"
STORE_LOCAL_DRIVER = "local_driver"

_KINDS = (STORE_AUTH, STORE_CLOUD_SNAPSHOT, STORE_DAILY_ENERGY, STORE_LOCAL_DRIVER)


def entry_store(hass: HomeAssistant, entry_id: str, kind: str) -> Store[Any]:
    """Return one of an entry's stores. The file name must never change."""
    if kind not in _KINDS:
        raise ValueError(f"{kind} is not a store this integration keeps")
    return Store(hass, 1, f"{DOMAIN}_{entry_id}_{kind}")


async def async_remove_entry_stores(hass: HomeAssistant, entry_id: str) -> None:
    """Delete everything stored for an entry, the login token included."""
    for kind in _KINDS:
        await entry_store(hass, entry_id, kind).async_remove()
