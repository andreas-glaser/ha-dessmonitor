"""A devcode can name a shared reading without moving its entity (#106).

A reading's canonical key carries its display name, and the key is shared by
every devcode whose raw title resolves to it. The only lever a profile used to
have was ``sensor_title_mappings``, which maps the title onto a *different*
key - and the unique id is built from the key, so that renames the entity on
every installation already running the devcode. These tests hold the
replacement to what makes it safe: it changes the name and nothing else, it
reaches every seam that decides whether two readings would publish one name,
and it cannot be declared into a collision.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import pytest

from custom_components.dessmonitor.const import SENSOR_TYPES
from custom_components.dessmonitor.device_support.device_registry import (
    _DEVICE_REGISTRY,
    get_sensor_display_name_override,
)
from custom_components.dessmonitor.sensor import _build_sensor_entities, _name_marker
from custom_components.dessmonitor.sensor_titles import (
    sensor_display_name,
    sensor_display_name_override,
)

DECLARED = {
    devcode: dict(config.get("sensor_display_names", {}))
    for devcode, config in _DEVICE_REGISTRY.items()
    if config.get("sensor_display_names")
}


def _sensors(hass, devcode: int, points: list[dict[str, Any]]):
    coordinator = MagicMock(
        hass=hass,
        data={
            "TEST-SN": {
                "collector": {"pn": "TEST-PN"},
                "device": {"devcode": devcode, "alias": "Shed"},
                "data": points,
            }
        },
    )
    return _build_sensor_entities(coordinator, set())


def test_at_least_one_devcode_declares_an_override() -> None:
    """Otherwise every test below would pass by having nothing to check."""
    assert DECLARED


@pytest.mark.parametrize("devcode", sorted(DECLARED))
def test_an_override_names_a_key_that_exists(devcode: int) -> None:
    """A name for a key no reading resolves to would silently do nothing."""
    for key in DECLARED[devcode]:
        assert key in SENSOR_TYPES, f"devcode {devcode} overrides unknown key {key}"


@pytest.mark.parametrize("devcode", sorted(DECLARED))
def test_an_override_cannot_collide_with_another_name_on_the_same_device(
    devcode: int,
) -> None:
    """#58 in a new shape: one device publishing two entities with one name.

    ``_name_marker`` is what stops that, and it compares display names, so
    the second of two readings sharing a name is dropped in silence. Some
    keys collide by design - ``Batt Current`` and ``Battery Current`` are
    both shown as "Battery Current" - and that is the case the marker was
    written for. What must not happen is an override *introducing* one, so
    this asks only that an overridden name belongs to no other key on the
    same devcode.
    """
    for key, declared in DECLARED[devcode].items():
        name = sensor_display_name(key, devcode)
        others = {
            other
            for other in SENSOR_TYPES
            if other != key and sensor_display_name(other, devcode) == name
        }
        assert not others, (
            f"devcode {devcode} names {key!r} {declared!r}, which "
            f"{sorted(others)} already publishes"
        )


def test_a_devcode_with_no_override_is_unchanged() -> None:
    """The override is opt-in: no declaration, no difference anywhere."""
    for devcode in sorted(set(_DEVICE_REGISTRY) - set(DECLARED)):
        for key in SENSOR_TYPES:
            assert get_sensor_display_name_override(devcode, key) is None
            assert sensor_display_name(key, devcode) == sensor_display_name(key)


def test_an_unknown_or_absent_devcode_resolves_the_shared_name() -> None:
    """Every caller that has no devcode to offer still gets the shared name."""
    for raw in (None, "", "not-a-number", 0, 999999):
        assert sensor_display_name_override(raw, "Charger Current") is None
        assert sensor_display_name("Charger Current", raw) == sensor_display_name(
            "Charger Current"
        )


def test_the_override_reaches_the_duplicate_name_check(hass) -> None:
    """``_name_marker`` must see the published name, not the shared one.

    Devcode 697 renames ``Charger Current``, so its marker has to differ from
    the one the shared name produces - otherwise an override could collide
    with a name on the same device and the check would not notice.
    """
    assert _name_marker("TEST-SN", "Charger Current", 697) != _name_marker(
        "TEST-SN", "Charger Current"
    )
    assert _name_marker("TEST-SN", "Charger Current", 2500) == _name_marker(
        "TEST-SN", "Charger Current"
    )


def test_the_name_changes_and_the_identity_does_not(hass) -> None:
    overridden = _sensors(
        hass, 697, [{"title": "Charger Current", "val": "30.0", "unit": "A"}]
    )
    shared = _sensors(
        hass, 2500, [{"title": "Charger Current", "val": "30.0", "unit": "A"}]
    )

    (one,) = overridden
    (other,) = shared
    assert one.name == "Shed PV Charger Current"
    assert other.name == "Shed Charger Current"
    # The part an installation would lose if this were a title mapping.
    assert one.unique_id == other.unique_id == "TEST-SN_charger_current"
    assert (
        one.native_unit_of_measurement == other.native_unit_of_measurement == "A"
    )
    assert one.device_class == other.device_class
    assert one.state_class == other.state_class
