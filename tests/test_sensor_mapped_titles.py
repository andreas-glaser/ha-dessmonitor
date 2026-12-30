"""A sensor built from a local title still reads the cloud's title for it (#99)."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

from custom_components.dessmonitor.local.hybrid import merge_cloud_and_local
from custom_components.dessmonitor.sensor import (
    DessMonitorSensor,
    _build_sensor_entities,
)

SERIAL = "TEST-SERIAL"


def _payload(points: list[dict[str, Any]], devcode: int = 2449) -> dict[str, Any]:
    return {
        SERIAL: {
            "device": {"sn": SERIAL, "devcode": devcode, "devaddr": 1},
            "collector": {"pn": "TEST-COLLECTOR"},
            "data": points,
        }
    }


def _entities(data: dict[str, Any]) -> tuple[MagicMock, dict[str, DessMonitorSensor]]:
    coordinator = MagicMock()
    coordinator.data = data
    return coordinator, {
        entity._sensor_type: entity
        for entity in _build_sensor_entities(coordinator, set())
    }


def test_sensors_keep_reading_when_the_local_link_drops() -> None:
    cloud = _payload(
        [
            {"title": "Battery Capacity", "val": "46", "unit": "%"},
            {"title": "AC Output Voltage", "val": "229.8", "unit": "V"},
            {"title": "AC Output Active Power", "val": "310", "unit": "W"},
            {"title": "Battery Voltage", "val": "52.2", "unit": "V"},
        ]
    )
    local = _payload(
        [
            {"title": "State of Charge", "val": 47, "unit": "%"},
            {"title": "Output Voltage", "val": 230.1, "unit": "V"},
            {"title": "Output Active Power", "val": 320, "unit": "W"},
            {"title": "Battery Voltage", "val": 52.1, "unit": "V"},
        ]
    )
    coordinator, entities = _entities(
        merge_cloud_and_local(cloud, local, local_available=True)
    )
    titles = (
        "State of Charge",
        "Output Voltage",
        "Output Active Power",
        "Battery Voltage",
    )
    assert [entities[t].native_value for t in titles] == [47, 230.1, 320, 52.1]

    coordinator.data = merge_cloud_and_local(cloud, local, local_available=False)

    assert [entities[t].native_value for t in titles] == [46, 229.8, 310, 52.2]


def test_the_sensors_own_title_wins_over_another_title_for_it() -> None:
    coordinator, entities = _entities(
        _payload([{"title": "State of Charge", "val": 47}])
    )
    coordinator.data = _payload(
        [
            {"title": "Battery Capacity", "val": "40"},
            {"title": "State of Charge", "val": 47},
        ]
    )
    assert entities["State of Charge"].native_value == 47


def test_a_blank_reading_is_not_replaced_by_another_title() -> None:
    """Two cloud titles can reach one sensor and mean different things."""
    points = [
        {"title": "Three-phase total load power H", "val": "900"},
        {"title": "R-phase load power H", "val": "300"},
    ]
    coordinator, entities = _entities(_payload(points, devcode=4743))
    assert entities["PLoad"].native_value == 900

    coordinator.data = _payload([{**points[0], "val": "-"}, points[1]], devcode=4743)

    assert entities["PLoad"].native_value is None
