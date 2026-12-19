"""Resolution of raw API sensor titles to canonical sensor definitions.

The cloud and local paths both receive vendor titles that only approximate the
keys in ``SENSOR_TYPES``. Keeping one resolver here means a collector whose
titles carry stray whitespace or a different letter case is understood the same
way wherever its readings arrive from. This module stays free of Home Assistant
imports so maintainer tooling can reuse it.
"""

from __future__ import annotations

import re
from math import isfinite
from typing import Any, cast

from .const import SENSOR_TYPES

_WHITESPACE = re.compile(r"\s+")


def normalize_sensor_title(value: str) -> str:
    """Return a title reduced to its comparable form.

    Collectors emit titles such as ``"Grid  Power"``; collapsing internal runs
    of whitespace lets them resolve without a per-devcode mapping.
    """
    return _WHITESPACE.sub(" ", value.strip()).lower()


def _build_lookups() -> tuple[dict[str, str], dict[str, str]]:
    """Index the sensor definitions by their normalised key and friendly name."""
    by_key: dict[str, str] = {}
    by_name: dict[str, str] = {}
    for key, config in cast(dict[str, dict[str, Any]], SENSOR_TYPES).items():
        by_key.setdefault(normalize_sensor_title(key), key)
        friendly_name = config.get("name")
        if isinstance(friendly_name, str):
            by_name.setdefault(normalize_sensor_title(friendly_name), key)
    return by_key, by_name


_KEYS_BY_NORMALIZED, _KEYS_BY_FRIENDLY_NAME = _build_lookups()


def resolve_sensor_key(*candidates: str | None) -> str | None:
    """Return the canonical ``SENSOR_TYPES`` key matching the first usable candidate.

    Candidates are tried in the order given, so a devcode-mapped title takes
    precedence over the raw one. A canonical key always wins over another
    entry's friendly name.
    """
    for candidate in candidates:
        if not candidate:
            continue
        if candidate in SENSOR_TYPES:
            return candidate
        normalized = normalize_sensor_title(candidate)
        key = _KEYS_BY_NORMALIZED.get(normalized) or _KEYS_BY_FRIENDLY_NAME.get(
            normalized
        )
        if key:
            return key
    return None


def sensor_display_name(title: str, raw_devcode: Any = None) -> str:
    """Return the normalised entity name a title publishes, or "" for none.

    Two definitions can carry the same friendly name while being separate keys:
    ``energyToday`` and ``Energy Today`` are both shown as "Energy Today".
    Comparing keys treats them as different sensors, so a device that reports
    one of each publishes two entities with one name, which is a duplicate to
    the person reading it.

    ``raw_devcode`` consults that devcode's display-name override, so every
    seam that decides whether two readings would publish one name sees the
    name the entity will actually carry. Without it an override could
    reintroduce exactly the duplicate this function exists to catch (#106).
    """
    key = resolve_sensor_key(title)
    if key is None:
        return ""
    override = sensor_display_name_override(raw_devcode, key)
    if override:
        return normalize_sensor_title(override)
    config = cast(dict[str, Any], SENSOR_TYPES[key])
    name = config.get("name")
    return normalize_sensor_title(str(name) if isinstance(name, str) else key)


def sensor_display_name_override(raw_devcode: Any, key: str) -> str | None:
    """Return the display name one devcode gives a shared key, if any.

    A reading's canonical key carries its display name, and the key is shared
    by every devcode whose raw title resolves to it. A reading whose correct
    name is devcode-specific therefore had no way to be named: mapping the
    title onto a different key renames the entity's unique id with it and
    moves the entity on every installation already running that devcode,
    which is a worse outcome than an imprecise label (#106).

    The override is a name and nothing else. The key, the unique id and the
    entity id are untouched, so a devcode declaring one keeps its history.

    The profile import is deferred for the reason given in
    ``mapped_reading_title``: ``device_support`` reaches back into this
    module, which stays free of Home Assistant imports.
    """
    if key not in SENSOR_TYPES:
        return None
    try:
        devcode = int(raw_devcode)
    except (TypeError, ValueError):
        return None
    if not devcode:
        return None
    from .device_support import get_sensor_display_name_override

    return get_sensor_display_name_override(devcode, key)


def sensor_unit(title: str) -> str:
    """Return the canonical unit configured for a title, or an empty string."""
    key = resolve_sensor_key(title)
    if key is None:
        return ""
    return str(cast(dict[str, Any], SENSOR_TYPES[key]).get("unit", ""))


def cumulative_sensor_key(*candidates: str | None) -> str | None:
    """Return the canonical key of a reading that only ever counts upwards.

    A ``total_increasing`` reading is the only kind whose value Home Assistant
    reads a decrease in as a meter reset, so callers that arbitrate between two
    sources for the same reading need to know which ones those are, and need
    one name per reading rather than per spelling.
    """
    key = resolve_sensor_key(*candidates)
    if key is None:
        return None
    config = cast(dict[str, Any], SENSOR_TYPES[key])
    return key if config.get("state_class") == "total_increasing" else None


# Of the readings that only ever count upwards, the ones that start over on a
# calendar boundary. Midnight on a daily counter is a genuine meter reset and
# anything that treats it as a dropped sample is itself the defect.
RESETTING_CUMULATIVE_KEYS = frozenset(
    {
        "Battery Energy Month (Charge)",
        "Battery Energy Month (Discharge)",
        "Battery Energy Today (Charge)",
        "Battery Energy Today (Discharge)",
        "Battery Energy Year (Charge)",
        "Battery Energy Year (Discharge)",
        "Daily Battery Charge Ah",
        "Daily Battery Discharge Ah",
        "Daily Load Energy",
        "Daily Mains Charge Ah",
        "Daily Mains Load Energy",
        "Daily Running Time",
        "Energy Month",
        "Energy Today",
        "Energy Year",
        "Grid Energy Month (Export)",
        "Grid Energy Month (Import)",
        "Grid Energy Today (Export)",
        "Grid Energy Today (Import)",
        "Grid Energy Year (Export)",
        "Grid Energy Year (Import)",
        "Monthly Load Energy",
        "Yearly Load Energy",
        "energyToday",
    }
)

# And the ones that never do. A zero from one of these is a gap in the
# vendor's record, not a measurement: see the hold in ``__init__.py`` (#103).
LIFETIME_CUMULATIVE_KEYS = frozenset(
    {
        "Accumulated Battery Charge Ah",
        "Accumulated Battery Discharge Ah",
        "Accumulated Load Power",
        "Accumulated Mains Charge Ah",
        "Accumulated Mains Load Energy",
        "Accumulated PV Sell Power",
        "Accumulated Self_Use Power",
        "Accumulated Sell Power",
        "Energy Total",
        "Operating Time",
        "PV Cumulative Power Generation",
        "accumulated buy power",
        "accumulated charger power",
        "accumulated discharger power",
        "energyTotal",
    }
)


def lifetime_cumulative_key(*candidates: str | None) -> str | None:
    """Return the canonical key of a counter that has no legitimate way back.

    ``cumulative_sensor_key`` answers for every ``total_increasing`` reading,
    and half of those start over by design. Only a lifetime counter can be
    said to have dropped a sample rather than reset, so the two sets are kept
    apart explicitly rather than guessed from the name: a reading named for
    neither a period nor a lifetime would otherwise be classified by whichever
    word happened to be in it. ``tests/test_sensor_titles.py`` fails on a
    ``total_increasing`` key that is in neither set.
    """
    key = cumulative_sensor_key(*candidates)
    return key if key in LIFETIME_CUMULATIVE_KEYS else None


def mapped_reading_title(raw_devcode: Any, title: Any) -> str | None:
    """Return a reading's title as its devcode profile spells it.

    ``None`` for anything that is not a usable title. A devcode that will not
    parse as an integer is treated as absent rather than refused: the arbitration
    seams below want the canonical key or nothing, and a payload with no devcode
    still carries titles that resolve on their own.

    The profile import is deferred because ``device_support`` reaches back into
    this module, which is also why it stays free of Home Assistant imports.
    """
    if not isinstance(title, str) or not title.strip():
        return None
    from .device_support import map_sensor_title

    try:
        devcode = int(raw_devcode)
    except (TypeError, ValueError):
        return title
    return map_sensor_title(devcode, title) if devcode else title


def cumulative_key_for(raw_devcode: Any, title: Any) -> str | None:
    """Return the canonical key of a reading that only ever counts upwards."""
    mapped = mapped_reading_title(raw_devcode, title)
    return None if mapped is None else cumulative_sensor_key(mapped, title)


def lifetime_key_for(raw_devcode: Any, title: Any) -> str | None:
    """Return the canonical key of a counter that never starts over."""
    mapped = mapped_reading_title(raw_devcode, title)
    return None if mapped is None else lifetime_cumulative_key(mapped, title)


def reading_float(value: Any) -> float | None:
    """Return a finite float for a reading, or None when it is not numeric.

    A reading arrives as the vendor's own text and a seam that arbitrates
    between two of them needs a number or nothing: "unknown", an empty string
    and an infinity are all "nothing" here, and none of them is an error.
    """
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return None
    return parsed if isfinite(parsed) else None
