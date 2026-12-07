"""The shared resolver that maps vendor titles onto sensor definitions.

Both the cloud coordinator and the local poller go through this seam, so a
collector whose titles differ only in spacing or case is understood the same way
wherever its readings arrive from.
"""

from __future__ import annotations

import pytest

from custom_components.dessmonitor.const import SENSOR_TYPES
from custom_components.dessmonitor.sensor_titles import (
    normalize_sensor_title,
    resolve_sensor_key,
    sensor_unit,
)


@pytest.mark.parametrize(
    "title,expected",
    [
        ("Grid Power", "Grid Power"),
        ("Grid  Power", "Grid Power"),
        ("  Grid   Power  ", "Grid Power"),
        ("grid power", "Grid Power"),
        ("GRID POWER", "Grid Power"),
        ("Grid\tPower", "Grid Power"),
        # Resolves through the definition's friendly name.
        ("Solar Power", "PV Power"),
        ("Load Percentage", "Load Percent"),
        ("Not A Sensor", None),
        ("", None),
        (None, None),
    ],
)
def test_resolve_sensor_key(title: str | None, expected: str | None) -> None:
    assert resolve_sensor_key(title) == expected


def test_first_matching_candidate_wins() -> None:
    """A devcode-mapped title takes precedence over the raw one."""
    assert resolve_sensor_key("Battery Power", "Grid Power") == "Battery Power"
    assert resolve_sensor_key(None, "Grid Power") == "Grid Power"
    assert resolve_sensor_key("Not A Sensor", "Grid Power") == "Grid Power"


def test_a_canonical_key_beats_another_entrys_friendly_name() -> None:
    """ "Energy Today" is a key of its own and the friendly name of "energyToday"."""
    assert resolve_sensor_key("Energy Today") == "Energy Today"


def test_sensor_unit_uses_the_canonical_definition() -> None:
    assert sensor_unit("Grid  Power") == "W"
    assert sensor_unit("battery voltage") == "V"
    assert sensor_unit("Load L2 Percentage") == "%"
    assert sensor_unit("Not A Sensor") == ""


def test_normalize_sensor_title() -> None:
    assert normalize_sensor_title("  Output  L1   Voltage ") == "output l1 voltage"


def test_no_two_sensor_definitions_differ_only_in_case_or_spacing() -> None:
    """One reading, one canonical key.

    `Grid Frequency` and `Grid frequency` were both defined, with identical
    configuration, the same display name and the same unique id. Nothing chose
    between them: whichever spelling a collector used became that entity's
    sensor type, which is how the cloud and a local driver ended up matching
    different raw titles for one reading (#53). A new pair would recreate that,
    and the resolver already ignores case and collapses whitespace, so the
    second entry can never be reached by a different route either.
    """
    by_normalized: dict[str, list[str]] = {}
    for key in SENSOR_TYPES:
        by_normalized.setdefault(normalize_sensor_title(key), []).append(key)

    duplicates = {
        normalized: keys
        for normalized, keys in by_normalized.items()
        if len(keys) > 1
    }

    assert not duplicates, (
        "these SENSOR_TYPES keys name one reading twice: "
        f"{duplicates}. Keep one and let the resolver match the other spelling."
    )


def test_every_diagnostic_sensor_says_so_in_one_place() -> None:
    """``SENSOR_TYPES`` is the only place that decides the entity category.

    A second list in ``sensor.py`` named seven titles while thirteen entries
    declared ``entity_category``, so eight sensors that said they were
    diagnostic were published as ordinary ones, and one name in that list was
    not a sensor key at all. A reader who adds a declaration and sees nothing
    happen is the failure this guards against.
    """
    from custom_components.dessmonitor import sensor as sensor_platform

    assert not hasattr(sensor_platform, "DIAGNOSTIC_SENSOR_TITLES"), (
        "the second list is back; keep the decision in SENSOR_TYPES, which "
        "_apply_sensor_traits reads"
    )

    declared = {
        key
        for key, config in SENSOR_TYPES.items()
        if config.get("entity_category") == "diagnostic"
    }
    # The nameplate ratings and the reconnect timer are the ones that were
    # declared and not applied; the rest were in both places already.
    assert {
        "rated current",
        "rated frequency",
        "rated voltage",
        "rated apparent power",
        "battery rated voltage",
        "grid rated current",
        "grid rated voltage",
        "Grid Reconnect Waiting Time",
        "Output Voltage Setting",
        "rated power",
        "Software version",
        "Output priority",
        "Charger Source Priority",
        "charger work enable",
    } <= declared

    unknown = sorted(
        key
        for key, config in SENSOR_TYPES.items()
        if "entity_category" in config and config["entity_category"] != "diagnostic"
    )
    assert not unknown, (
        f"these entries name a category nothing applies: {unknown}. "
        "Only 'diagnostic' is honoured."
    )


def test_every_cumulative_reading_says_whether_it_resets() -> None:
    """A counter classified by guesswork is the whole risk in holding a zero.

    Only a lifetime counter can be said to have dropped a sample rather than
    reset, and nothing in ``SENSOR_TYPES`` distinguishes the two: "Energy
    Today" and "Energy Total" carry the same state class. So the two sets are
    written out, and a new ``total_increasing`` key that lands in neither
    fails here rather than being treated as whichever the code happens to
    default to (#103).
    """
    from custom_components.dessmonitor.sensor_titles import (
        LIFETIME_CUMULATIVE_KEYS,
        RESETTING_CUMULATIVE_KEYS,
    )

    cumulative = {
        key
        for key, config in SENSOR_TYPES.items()
        if config.get("state_class") == "total_increasing"
    }

    unclassified = sorted(
        cumulative - LIFETIME_CUMULATIVE_KEYS - RESETTING_CUMULATIVE_KEYS
    )
    assert not unclassified, (
        f"these counters say neither: {unclassified}. Add each to "
        "LIFETIME_CUMULATIVE_KEYS if it never starts over, or to "
        "RESETTING_CUMULATIVE_KEYS if a calendar boundary clears it."
    )
    assert not LIFETIME_CUMULATIVE_KEYS & RESETTING_CUMULATIVE_KEYS
    # And neither set names a reading that is not a cumulative counter at all.
    assert (LIFETIME_CUMULATIVE_KEYS | RESETTING_CUMULATIVE_KEYS) <= cumulative


def test_only_a_lifetime_counter_resolves_as_one() -> None:
    """Including through a devcode's own spelling for it."""
    from custom_components.dessmonitor.sensor_titles import lifetime_cumulative_key

    assert (
        lifetime_cumulative_key("PV Cumulative Power Generation")
        == "PV Cumulative Power Generation"
    )
    assert lifetime_cumulative_key("Energy Total") == "Energy Total"
    assert lifetime_cumulative_key("Energy Today") is None
    assert lifetime_cumulative_key("Energy Month") is None
    assert lifetime_cumulative_key("Battery Voltage") is None
    assert lifetime_cumulative_key("not a reading at all") is None
