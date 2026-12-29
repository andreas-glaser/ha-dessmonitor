"""Keep a reading's history when a new devcode profile re-keys it.

An account whose devcode has no profile still publishes the plant summary's
own figures - ``energyToday``, ``energyTotal`` and ``outpower`` - as sensors
of their own, correctly named and on the energy dashboard. The moment that
devcode gains a profile, those titles are mapped onto the canonical readings:
``energyTotal`` becomes ``Energy Total``, and the collector's own counter may
supply it instead, in which case the summary point is dropped from the merge
altogether, because two entities with one display name is the duplicate
``sensor_display_name`` exists to prevent (#58).

The reading survives that handover and the entity does not. A sensor's unique
id is built from its key, so ``energyTotal`` is ``<serial>_energytotal`` where
``Energy Total`` is ``<serial>_energy_total``: Home Assistant sees a unique id
it has no record of, registers a second entity, and leaves the first behind as
an orphan holding every statistic recorded against it. On an energy dashboard
that reads as a lifetime counter starting again from zero.

So each new devcode has quietly cost its own owners the history of the few
readings they already had. It is invisible to ``tools/entity_inventory.py``
unless both sides are built from one evidence set, which is what its
``--evidence`` option is for.

Renaming the registry's unique id before the platform is set up hands the
existing record to the new entity, which keeps its entity id, its settings and
its recorded history.

**The handover is refused unless nothing the owner can see changes.** Name,
unit, device class and state class must match on both keys. Devcode 752 is
why: its profile maps ``outpower`` to ``Output Active Power``, which is a
different name ("Output Power" against "Inverter Output Power") in watts
rather than kilowatts. Carrying a record across that would leave a thousandth
of each recorded figure in the statistics and call it the same sensor. That
one is a genuine entity move and is declared as such in the changelog.
"""

from __future__ import annotations

import logging
from typing import Any, cast

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN, SENSOR_TYPES
from .device_support.device_registry import map_sensor_title
from .sensor_titles import sensor_display_name
from .support_report import log_unique_id

_LOGGER = logging.getLogger(__name__)

# What the owner sees. Two keys that agree on all of it publish the same
# entity under two names for the registry's purposes, and only then may one
# record stand in for the other.
_PRESENTATION = ("name", "unit", "device_class", "state_class", "entity_category")


def unique_suffix(sensor_type: str) -> str:
    """Return the unique-id suffix a sensor key produces.

    Mirrors ``DessMonitorSensor._build_unique_suffix``; the two are asserted
    against each other in ``tests/test_summary_history.py``, so a change to
    either cannot silently stop this from finding the records it renames.
    """
    return sensor_type.lower().replace(" ", "_").replace("-", "_")


def migrate_replaced_summary_sensors(
    hass: HomeAssistant,
    entry: ConfigEntry,
    coordinator: Any,
) -> None:
    """Hand each re-keyed reading's registry record to the key replacing it."""
    data = getattr(coordinator, "data", None) or {}
    if not data:
        return
    dropped_by_device = getattr(coordinator, "summary_points_not_merged", None) or {}
    registry = er.async_get(hass)

    for serial, device_info in data.items():
        devcode = (device_info.get("device") or {}).get("devcode")
        if devcode is None:
            continue
        titles = [
            str(point["title"])
            for point in device_info.get("data") or []
            if point.get("title")
        ]
        # A dropped summary point is re-keyed just as a kept one is; the
        # difference is only that the collector's own reading supplies the
        # canonical key, so the point itself never reaches the payload.
        titles.extend(
            str(point["title"])
            for point in dropped_by_device.get(serial) or []
            if point.get("title")
        )
        for title in titles:
            replacement = _replacement_key(devcode, title)
            if replacement is None:
                continue
            _carry_history(registry, entry, serial, title, replacement)


def _replacement_key(devcode: Any, title: str) -> str | None:
    """Return the key now publishing ``title``, where the handover is safe.

    Both sides must be declared readings. A raw vendor title is not one, and
    an installation running without a profile published it with whatever unit
    the payload carried, so there is nothing here to compare and nothing this
    may assume.
    """
    key = map_sensor_title(devcode, title)
    if key == title or title not in SENSOR_TYPES or key not in SENSOR_TYPES:
        return None
    old = cast(dict[str, Any], SENSOR_TYPES[title])
    new = cast(dict[str, Any], SENSOR_TYPES[key])
    if any(old.get(field) != new.get(field) for field in _PRESENTATION):
        return None
    if sensor_display_name(title, devcode) != sensor_display_name(key, devcode):
        return None
    return key


def _carry_history(
    registry: er.EntityRegistry,
    entry: ConfigEntry,
    serial: str,
    title: str,
    replacement_key: str,
) -> None:
    """Rename one registry record, and only one that is this entry's own."""
    old_unique_id = f"{serial}_{unique_suffix(title)}"
    new_unique_id = f"{serial}_{unique_suffix(replacement_key)}"
    if old_unique_id == new_unique_id:
        return

    old_entity_id = registry.async_get_entity_id("sensor", DOMAIN, old_unique_id)
    if old_entity_id is None:
        return
    record = registry.async_get(old_entity_id)
    if record is None or record.config_entry_id != entry.entry_id:
        return
    # A device that reported both readings has both entities, and the one
    # holding the history is already the one the platform publishes. Merging
    # them is not this function's decision to make.
    if registry.async_get_entity_id("sensor", DOMAIN, new_unique_id) is not None:
        return

    registry.async_update_entity(old_entity_id, new_unique_id=new_unique_id)
    _LOGGER.info(
        "%s keeps its history on the reading the devcode profile now publishes "
        "(unique id %s is now %s)",
        old_entity_id,
        log_unique_id(old_unique_id, serial),
        log_unique_id(new_unique_id, serial),
    )
