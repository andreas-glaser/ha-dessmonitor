"""Interpret SP record clocks and compare diagnostic field identities."""

import re
from datetime import datetime, timedelta
from typing import Any

from .support_report import is_identifier_name


def decode_sp_wall_time(gts: object) -> datetime | None:
    """Decode milliseconds into a naive device wall-clock record time.

    Milliseconds describe representation precision. A fraction within the
    same LastData second does not establish a newer acquisition.
    """
    if not isinstance(gts, (str, int)) or isinstance(gts, bool):
        return None
    if isinstance(gts, int) and not 10**12 <= gts < 10**13:
        return None
    if isinstance(gts, str) and not re.fullmatch(r"[1-9][0-9]{12}", gts):
        return None
    return datetime(1970, 1, 1) + timedelta(hours=8, milliseconds=int(gts))


def field_identities(
    points: list[Any], name_key: str
) -> frozenset[tuple[str, str | None]]:
    """Extract original names and units, excluding identifying and clock rows."""
    identities = set()
    for point in points:
        if not isinstance(point, dict):
            continue
        name, unit = point.get(name_key), point.get("unit")
        if (
            isinstance(name, str)
            and name
            and name != "Timestamp"
            and not is_identifier_name(name)
            and (unit is None or isinstance(unit, str))
        ):
            identities.add((name, unit))
    return frozenset(identities)


def sp_evidence(
    data: object, last_good: frozenset[tuple[str, str | None]] | None
) -> dict[str, Any]:
    """Summarize SP without exporting response values or borrowing timestamps."""
    if not isinstance(data, dict) or not isinstance(data.get("pars"), dict):
        return {"status": "invalid_response"}
    groups = data["pars"].values()
    if any(not isinstance(group, list) for group in groups):
        return {"status": "invalid_response"}
    wall_time = decode_sp_wall_time(data.get("gts"))
    fields = field_identities([point for group in groups for point in group], "par")
    return {
        "record_wall_time": (
            wall_time.isoformat(timespec="milliseconds") if wall_time else None
        ),
        "matching_fields": (
            None
            if last_good is None
            else sorted({name for name, _ in fields & last_good})
        ),
    }
