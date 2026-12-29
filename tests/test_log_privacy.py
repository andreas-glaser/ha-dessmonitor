"""Logs are attached to public issues, so no line may name a device (#127)."""

from __future__ import annotations

import ast
import logging
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.core import HomeAssistant

from custom_components.dessmonitor import DessMonitorDataUpdateCoordinator
from custom_components.dessmonitor.api import DessMonitorError
from custom_components.dessmonitor.sensor import DessMonitorSensor
from custom_components.dessmonitor.support_report import log_unique_id, short_identity

PACKAGE = Path(__file__).parent.parent / "custom_components" / "dessmonitor"
SERIAL = "99990000111122"
COLLECTOR = "Q00001111222233"

# Expressions that hold a serial, a collector number or an account name.
IDENTIFIERS = {
    "sn",
    "device_sn",
    "self._device_sn",
    "serial",
    "cloud_serial",
    "pn",
    "collector",
    "collector_id",
    "cloud_collector",
    "device_alias",
    "username",
    "self.username",
    "self._attr_unique_id",
    "legacy_id",
    "current_id",
    "old_unique_id",
    "new_unique_id",
    'device["sn"]',
    'device.get("sn")',
}


def test_no_log_call_passes_an_identifier_unhashed() -> None:
    offenders = []
    for path in sorted(PACKAGE.rglob("*.py")):
        source = path.read_text(encoding="utf-8")
        for node in ast.walk(ast.parse(source)):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "_LOGGER"
            ):
                offenders += [
                    f"{path.name}:{arg.lineno} {segment}"
                    for arg in node.args
                    if (segment := ast.get_source_segment(source, arg)) in IDENTIFIERS
                ]

    assert offenders == []


@pytest.mark.parametrize("answers", [True, False])
async def test_a_cloud_refresh_and_its_sensors_log_no_identifier(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture, answers: bool
) -> None:
    """A failed refresh is logged by Home Assistant from the error text."""
    api = AsyncMock()
    api.get_collectors.return_value = ([{"pn": COLLECTOR, "pid": 1}], [])
    api.get_collector_devices.return_value = {
        "dev": [{"sn": SERIAL, "devcode": 6544, "devaddr": 1, "alias": SERIAL}]
    }
    if answers:
        api.get_device_last_data.return_value = [
            {"title": "Battery Voltage", "val": "53.1", "unit": "V"}
        ]
    else:
        api.get_device_last_data.side_effect = DessMonitorError("ERR_FAIL")

    coordinator = DessMonitorDataUpdateCoordinator(hass, api, 300)
    try:
        with (
            caplog.at_level(logging.DEBUG),
            patch.object(coordinator, "_merge_summary_data", AsyncMock()),
        ):
            await coordinator.async_refresh()
            if answers:
                payload = coordinator.data[SERIAL]
                DessMonitorSensor(
                    coordinator,
                    SERIAL,
                    payload["device"],
                    payload["collector"],
                    "Battery Voltage",
                    payload["data"][0],
                )
    finally:
        await coordinator.async_shutdown()

    assert coordinator.last_update_success is answers
    assert short_identity(SERIAL) in caplog.text
    assert SERIAL not in caplog.text
    assert COLLECTOR not in caplog.text


def test_a_logged_unique_id_still_names_its_reading() -> None:
    assert log_unique_id(f"{SERIAL}_battery_voltage", SERIAL) == (
        f"{short_identity(SERIAL)}_battery_voltage"
    )
    assert log_unique_id("status", "") == "status"
