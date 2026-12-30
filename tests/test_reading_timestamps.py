"""Live local readings carry no per-poll timestamp (#131)."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import pytest

from custom_components.dessmonitor.binary_sensor import DessMonitorStatusSensor
from custom_components.dessmonitor.sensor import _build_sensor_entities

SERIAL = "TEST-SERIAL"


def _payload(source: str, stamp: str, **metadata: Any) -> dict[str, Any]:
    if "sample_source" in metadata:
        metadata["sample_timestamp"] = stamp
    return {
        SERIAL: {
            "device": {"sn": SERIAL, "devcode": 6514, "status": 0},
            "collector": {"pn": "TEST-COLLECTOR"},
            "data": [
                {"title": "Battery Voltage", "val": 52.1, "unit": "V", **metadata},
                {"title": "Timestamp", "val": stamp},
                {"title": "Data Source", "val": source},
            ],
        }
    }


def _attributes_over_two_polls(source: str, **metadata: Any) -> list[dict[str, Any]]:
    coordinator = MagicMock()
    coordinator.data = _payload(source, "first", **metadata)
    sensor = next(
        entity
        for entity in _build_sensor_entities(coordinator, set())
        if entity._sensor_type == "Battery Voltage"
    )
    first = dict(sensor.extra_state_attributes or {})
    coordinator.data = _payload(source, "second", **metadata)
    return [first, dict(sensor.extra_state_attributes or {})]


@pytest.mark.parametrize("metadata", [{}, {"sample_source": "Local"}])
def test_an_unchanged_local_reading_keeps_its_attributes(
    metadata: dict[str, str],
) -> None:
    """A new attribute value makes the recorder store the state again."""
    first, second = _attributes_over_two_polls("Local", **metadata)
    assert first == second
    assert "last_updated" not in first


@pytest.mark.parametrize(
    ("source", "metadata"),
    [
        ("Cloud", {}),
        ("Cached Cloud", {}),
        ("Local", {"sample_source": "Cloud"}),
        ("Local", {"sample_source": "Held Local"}),
    ],
)
def test_other_readings_still_say_when_they_were_measured(
    source: str, metadata: dict[str, str]
) -> None:
    first, second = _attributes_over_two_polls(source, **metadata)
    assert (first["last_updated"], second["last_updated"]) == ("first", "second")


@pytest.mark.parametrize(("source", "present"), [("Local", False), ("Cloud", True)])
def test_the_status_sensor_follows_the_same_rule(source: str, present: bool) -> None:
    coordinator = MagicMock()
    coordinator.data = _payload(source, "first")
    payload = coordinator.data[SERIAL]
    entity = DessMonitorStatusSensor(
        coordinator, SERIAL, payload["device"], payload["collector"]
    )
    assert ("last_seen" in (entity.extra_state_attributes or {})) is present
