"""A gap in the vendor's record is not a meter reset (#103).

The account in #103 runs devcode 697 on ShineMonitor, where the lifetime array
counter arrives as "Accumulated PV Power" and the profile maps it on to
``PV Cumulative Power Generation``. At 04:49 on 2026-11-14 it read 0 for one
sample and then returned to 3932. Home Assistant reads a ``total_increasing``
sensor's decrease as a meter reset, so that pair is a reset followed by
3932 kWh of new generation at five in the morning - a spike the energy
dashboard keeps.

A lifetime counter has no legitimate route back to zero. A daily one does, and
holding midnight would be the defect, so the two are held apart by name rather
than by behaviour.
"""

from __future__ import annotations

from unittest.mock import AsyncMock

from homeassistant.core import HomeAssistant

from custom_components.dessmonitor import (
    MAX_HELD_ZERO_LIFETIME_SAMPLES,
    DessMonitorDataUpdateCoordinator,
)

SERIAL = "TEST"


def _coordinator(hass: HomeAssistant) -> DessMonitorDataUpdateCoordinator:
    return DessMonitorDataUpdateCoordinator(hass, AsyncMock(), 300)


def _snapshot(devcode: int, *points: tuple[str, str]) -> dict:
    return {
        SERIAL: {
            "collector": {"pn": "PN"},
            "device": {"devcode": devcode, "devaddr": 1, "alias": "Inverter"},
            "data": [
                {"title": title, "val": value, "unit": "kWh"}
                for title, value in points
            ],
        }
    }


def _value(snapshot: dict, title: str) -> str:
    return next(
        point["val"] for point in snapshot[SERIAL]["data"] if point["title"] == title
    )


async def test_a_single_zero_on_a_lifetime_counter_is_held(
    hass: HomeAssistant,
) -> None:
    """The reporter's own sequence, through the devcode's own title."""
    coordinator = _coordinator(hass)
    try:
        first = _snapshot(697, ("Accumulated PV Power", "3932.0"))
        coordinator._hold_dropped_lifetime_totals(first)
        assert _value(first, "Accumulated PV Power") == "3932.0"

        dropped = _snapshot(697, ("Accumulated PV Power", "0"))
        dropped[SERIAL]["data"][0]["cloud_provenance"] = {
            "endpoint": "queryDeviceLastData"
        }
        coordinator._hold_dropped_lifetime_totals(dropped)
        assert "cloud_provenance" not in dropped[SERIAL]["data"][0]
        assert _value(dropped, "Accumulated PV Power") == "3932.0"

        recovered = _snapshot(697, ("Accumulated PV Power", "3932.0"))
        coordinator._hold_dropped_lifetime_totals(recovered)
        assert _value(recovered, "Accumulated PV Power") == "3932.0"
    finally:
        await coordinator.async_shutdown()


async def test_a_counter_that_really_is_at_zero_gets_there(
    hass: HomeAssistant,
) -> None:
    """Replaced hardware, or totals cleared from the panel, must still land.

    Holding a zero forever would freeze the sensor, which is worse than the
    spike: the bound is what makes this a dropped-sample guard rather than a
    floor.
    """
    coordinator = _coordinator(hass)
    try:
        coordinator._hold_dropped_lifetime_totals(
            _snapshot(697, ("Accumulated PV Power", "3932.0"))
        )
        for _ in range(MAX_HELD_ZERO_LIFETIME_SAMPLES):
            held = _snapshot(697, ("Accumulated PV Power", "0"))
            coordinator._hold_dropped_lifetime_totals(held)
            assert _value(held, "Accumulated PV Power") == "3932.0"

        published = _snapshot(697, ("Accumulated PV Power", "0"))
        coordinator._hold_dropped_lifetime_totals(published)
        assert _value(published, "Accumulated PV Power") == "0"
    finally:
        await coordinator.async_shutdown()


async def test_midnight_on_a_daily_counter_is_published_as_sent(
    hass: HomeAssistant,
) -> None:
    """A periodic counter's zero is a measurement, and the only one it has."""
    coordinator = _coordinator(hass)
    try:
        coordinator._hold_dropped_lifetime_totals(
            _snapshot(697, ("Energy Today", "18.4"), ("Energy Month", "402.0"))
        )
        midnight = _snapshot(697, ("Energy Today", "0"), ("Energy Month", "0"))
        coordinator._hold_dropped_lifetime_totals(midnight)

        assert _value(midnight, "Energy Today") == "0"
        assert _value(midnight, "Energy Month") == "0"
    finally:
        await coordinator.async_shutdown()


async def test_a_counter_starting_from_zero_is_not_held_back(
    hass: HomeAssistant,
) -> None:
    """A new installation has no positive figure to hold, so nothing is held."""
    coordinator = _coordinator(hass)
    try:
        for _ in range(MAX_HELD_ZERO_LIFETIME_SAMPLES + 2):
            fresh = _snapshot(697, ("Accumulated PV Power", "0"))
            coordinator._hold_dropped_lifetime_totals(fresh)
            assert _value(fresh, "Accumulated PV Power") == "0"

        first_yield = _snapshot(697, ("Accumulated PV Power", "0.4"))
        coordinator._hold_dropped_lifetime_totals(first_yield)
        assert _value(first_yield, "Accumulated PV Power") == "0.4"
    finally:
        await coordinator.async_shutdown()


async def test_a_decrease_that_is_not_zero_is_left_alone(
    hass: HomeAssistant,
) -> None:
    """Only a zero is held here.

    A counter that steps back by a little is two sources disagreeing about the
    same total, which is the hybrid coordinator's arbitration to make with
    both figures in hand (#53), and a large genuine decrease is a reset. This
    guard claims only the case that cannot be a measurement.
    """
    coordinator = _coordinator(hass)
    try:
        coordinator._hold_dropped_lifetime_totals(
            _snapshot(697, ("Accumulated PV Power", "3932.0"))
        )
        stepped = _snapshot(697, ("Accumulated PV Power", "3931.9"))
        coordinator._hold_dropped_lifetime_totals(stepped)
        assert _value(stepped, "Accumulated PV Power") == "3931.9"
    finally:
        await coordinator.async_shutdown()


async def test_a_non_numeric_reading_is_never_rewritten(
    hass: HomeAssistant,
) -> None:
    """An unparseable value says nothing about the counter."""
    coordinator = _coordinator(hass)
    try:
        coordinator._hold_dropped_lifetime_totals(
            _snapshot(697, ("Accumulated PV Power", "3932.0"))
        )
        odd = _snapshot(697, ("Accumulated PV Power", "unknown"))
        coordinator._hold_dropped_lifetime_totals(odd)
        assert _value(odd, "Accumulated PV Power") == "unknown"
    finally:
        await coordinator.async_shutdown()


async def test_the_hold_is_per_device(hass: HomeAssistant) -> None:
    """One inverter's dropped frame must not reach another's counter."""
    coordinator = _coordinator(hass)
    try:
        both = {
            "A": _snapshot(697, ("Accumulated PV Power", "100.0"))[SERIAL],
            "B": _snapshot(697, ("Accumulated PV Power", "900.0"))[SERIAL],
        }
        coordinator._hold_dropped_lifetime_totals(both)

        dropped = {
            "A": _snapshot(697, ("Accumulated PV Power", "0"))[SERIAL],
            "B": _snapshot(697, ("Accumulated PV Power", "901.0"))[SERIAL],
        }
        coordinator._hold_dropped_lifetime_totals(dropped)

        assert dropped["A"]["data"][0]["val"] == "100.0"
        assert dropped["B"]["data"][0]["val"] == "901.0"
    finally:
        await coordinator.async_shutdown()


async def test_the_hold_runs_before_the_snapshot_is_cached(
    hass: HomeAssistant,
) -> None:
    """Otherwise a cached-cloud fallback would serve the zero back for hours."""
    from unittest.mock import patch

    coordinator = _coordinator(hass)
    try:
        for value in ("3932.0", "0"):
            data = _snapshot(697, ("Accumulated PV Power", value))
            with (
                patch.object(
                    coordinator, "_fetch_collectors", AsyncMock(return_value=[])
                ),
                patch.object(
                    coordinator,
                    "_gather_all_device_data",
                    AsyncMock(return_value=data),
                ),
                patch.object(coordinator, "_merge_summary_data", AsyncMock()),
            ):
                published = await coordinator._async_update_data()

        assert _value(published, "Accumulated PV Power") == "3932.0"
        assert (
            _value(coordinator._cached_cloud_data, "Accumulated PV Power") == "3932.0"
        )
    finally:
        await coordinator.async_shutdown()
