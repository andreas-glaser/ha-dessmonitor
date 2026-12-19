"""A new devcode profile must not orphan the few sensors an owner already had.

Before a profile exists, an account publishes the plant summary's own
``energyToday``, ``energyTotal`` and ``outpower``. The profile re-keys those
titles onto canonical readings, which changes each unique id, so Home
Assistant registers a new entity and abandons the recorded one. Devcode 6400
owners are in exactly that position (#115), and so were the owners of every
devcode added before it.

The handover is refused where anything the owner can see would change, which
is why devcode 752's ``outpower`` is not carried: watts against kilowatts.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock
from urllib.parse import parse_qs

import pytest
from homeassistant.helpers import entity_registry as er

from custom_components.dessmonitor import DessMonitorDataUpdateCoordinator
from custom_components.dessmonitor.api import DessMonitorAPI
from custom_components.dessmonitor.const import DOMAIN, SENSOR_TYPES
from custom_components.dessmonitor.sensor import DessMonitorSensor, async_setup_entry
from custom_components.dessmonitor.summary_history import (
    migrate_replaced_summary_sensors,
    unique_suffix,
)

SERIAL = "REDACTED-SN"


def _routes(devcode: int, detailed: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "queryPlants": {"plant": [{"pid": 1}]},
        "webQueryCollectorsEs": {
            "collector": [{"pn": "REDACTED-PN", "pid": 1}],
            "total": 1,
        },
        "queryCollectorDevices": {
            "dev": [{"sn": SERIAL, "devcode": devcode, "devaddr": 1}]
        },
        "queryDeviceLastData": detailed,
        "webQueryDeviceEs": {
            "device": [
                {
                    "sn": SERIAL,
                    "outpower": 1.878,
                    "energyToday": 19.0,
                    "energyTotal": 610.9,
                }
            ]
        },
    }


async def _coordinator(
    hass, cloud_transport, routes
) -> DessMonitorDataUpdateCoordinator:
    def respond(request: bytes) -> dict[str, Any]:
        target = request.split(b"\r\n", 1)[0].decode().split(" ")[1]
        action = parse_qs(target.split("?", 1)[1])["action"][0]
        return {"err": 0, "dat": routes[action]}

    session, connector = cloud_transport
    connector.payload = respond
    api = DessMonitorAPI("test-user", "test-password", session=session)
    api.token, api.secret = "test-token", "test-secret"
    coordinator = DessMonitorDataUpdateCoordinator(hass, api, 300)
    await coordinator.async_refresh()
    assert coordinator.last_update_success
    return coordinator


def _record(hass, entry_id: str, suffix: str, object_id: str) -> str:
    """Register the entity an installation without a profile already has."""
    registry = er.async_get(hass)
    return registry.async_get_or_create(
        "sensor",
        DOMAIN,
        f"{SERIAL}_{suffix}",
        suggested_object_id=object_id,
        config_entry=MagicMock(entry_id=entry_id),
    ).entity_id


def test_unique_suffix_matches_the_one_the_sensor_builds() -> None:
    """The rename finds nothing if these two ever disagree."""
    for key in ("energyTotal", "Energy Total", "Output Active Power", "PV1 Power"):
        assert unique_suffix(key) == DessMonitorSensor._build_unique_suffix(key)


async def test_6400_energy_counters_keep_their_history(hass, cloud_transport) -> None:
    """The counters an owner had before devcode 6400 was supported."""
    routes = _routes(
        6400,
        [
            {"title": "Today generation", "val": "19000", "unit": "Wh"},
            {"title": "Total generation", "val": "610900", "unit": "Wh"},
        ],
    )
    entry = MagicMock(entry_id="entry")
    coordinator = await _coordinator(hass, cloud_transport, routes)
    try:
        total = _record(hass, "entry", "energytotal", "home_energy_total")
        today = _record(hass, "entry", "energytoday", "home_energy_today")

        migrate_replaced_summary_sensors(hass, entry, coordinator)

        registry = er.async_get(hass)
        assert registry.async_get(total).unique_id == f"{SERIAL}_energy_total"
        assert registry.async_get(today).unique_id == f"{SERIAL}_energy_today"
        # The entity id, and so every automation and statistic, is untouched.
        assert registry.async_get(total).entity_id == total

        # And the entity the platform publishes adopts that record.
        hass.data[DOMAIN] = {"entry": coordinator}
        added = MagicMock()
        await async_setup_entry(hass, entry, added)
        published = {
            entity.unique_id for call in added.call_args_list for entity in call.args[0]
        }
        assert f"{SERIAL}_energy_total" in published
        assert f"{SERIAL}_energytotal" not in published
    finally:
        await coordinator.async_shutdown()


async def test_752_output_power_is_not_carried_across_a_unit_change(
    hass, cloud_transport
) -> None:
    """kW against W: the figures recorded under one are not the other's."""
    assert (
        SENSOR_TYPES["outpower"]["unit"] != SENSOR_TYPES["Output Active Power"]["unit"]
    )
    routes = _routes(752, [{"title": "Total energy", "val": "4174.6", "unit": "kWh"}])
    entry = MagicMock(entry_id="entry")
    coordinator = await _coordinator(hass, cloud_transport, routes)
    try:
        outpower = _record(hass, "entry", "outpower", "home_inverter_output_power")
        total = _record(hass, "entry", "energytotal", "home_energy_total")
        # The device's own "Total energy" supplies Energy Total here, so the
        # summary point is dropped from the merge rather than re-keyed. The
        # record still has to be handed over.
        assert any(
            point["title"] == "energyTotal"
            for point in coordinator.summary_points_not_merged[SERIAL]
        )

        migrate_replaced_summary_sensors(hass, entry, coordinator)

        registry = er.async_get(hass)
        assert registry.async_get(outpower).unique_id == f"{SERIAL}_outpower"
        assert registry.async_get(total).unique_id == f"{SERIAL}_energy_total"
    finally:
        await coordinator.async_shutdown()


async def test_an_existing_canonical_entity_is_left_alone(
    hass, cloud_transport
) -> None:
    """Both entities present means the new one already holds the history."""
    routes = _routes(
        6400, [{"title": "Total generation", "val": "610900", "unit": "Wh"}]
    )
    entry = MagicMock(entry_id="entry")
    coordinator = await _coordinator(hass, cloud_transport, routes)
    try:
        old = _record(hass, "entry", "energytotal", "home_energy_total_2")
        new = _record(hass, "entry", "energy_total", "home_energy_total")

        migrate_replaced_summary_sensors(hass, entry, coordinator)

        registry = er.async_get(hass)
        assert registry.async_get(old).unique_id == f"{SERIAL}_energytotal"
        assert registry.async_get(new).unique_id == f"{SERIAL}_energy_total"
    finally:
        await coordinator.async_shutdown()


async def test_another_entrys_record_is_not_touched(hass, cloud_transport) -> None:
    """Two accounts can hold the same serial; only this entry's record moves."""
    routes = _routes(
        6400, [{"title": "Total generation", "val": "610900", "unit": "Wh"}]
    )
    coordinator = await _coordinator(hass, cloud_transport, routes)
    try:
        other = _record(hass, "other-entry", "energytotal", "home_energy_total")

        migrate_replaced_summary_sensors(hass, MagicMock(entry_id="entry"), coordinator)

        assert er.async_get(hass).async_get(other).unique_id == f"{SERIAL}_energytotal"
    finally:
        await coordinator.async_shutdown()


@pytest.mark.parametrize("devcode", [2451, 2452, 6416, 697])
async def test_a_devcode_already_supported_moves_nothing(
    hass, cloud_transport, devcode: int
) -> None:
    """An entry that has run on this profile has the canonical record already."""
    routes = _routes(
        devcode, [{"title": "Battery Voltage", "val": "52.2", "unit": "V"}]
    )
    entry = MagicMock(entry_id="entry")
    coordinator = await _coordinator(hass, cloud_transport, routes)
    try:
        registry = er.async_get(hass)
        before = {
            record.entity_id: record.unique_id for record in registry.entities.values()
        }

        migrate_replaced_summary_sensors(hass, entry, coordinator)

        assert {
            record.entity_id: record.unique_id for record in registry.entities.values()
        } == before
    finally:
        await coordinator.async_shutdown()
