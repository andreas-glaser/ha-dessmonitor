"""Replay identifier-free register frames from the IVEM5048 hardware probe."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.dessmonitor.local import felicity
from custom_components.dessmonitor.local.coordinator import DessMonitorLocalCoordinator
from custom_components.dessmonitor.local.drivers import (
    FelicityDriver,
    discover_supported_devices,
)
from custom_components.dessmonitor.local.hybrid import merge_cloud_and_local
from custom_components.dessmonitor.local.modbus import (
    ModbusError,
    build_read_holding_response,
    crc16_modbus,
)
from custom_components.dessmonitor.sensor import _build_sensor_entities

ROWS = json.loads(
    (Path(__file__).parents[1] / "fixtures" / "felicity_ivem5048_rtu.json").read_text()
)
FRAMES = {row["request_hex"]: bytes.fromhex(row["response_hex"]) for row in ROWS}
OPTIONS = {
    "collector_product_number": "TEST-PN",
    "configured_device_code": 0,
    "reported_device_code": 258,
    "max_address": 16,
}


async def test_discovery_and_repeated_poll_use_verified_frames():
    async def send(request, code, address):
        if (code, address) == (258, 1) and request.hex(" ") in FRAMES:
            return FRAMES[request.hex(" ")]
        raise TimeoutError

    driver, (device,) = await discover_supported_devices(send, **OPTIONS)
    assert driver.key == felicity.DRIVER_KEY
    assert driver.settings is None
    assert device.firmware == "1.401"
    recorder = AsyncMock(side_effect=send)
    for cycle in range(2):
        assert await driver.poll(recorder, device, cycle=cycle) == {
            "Operating mode": "Battery",
            "Charge Mode": "Bulk charge",
            "Grid Status": "Line abnormal",
            "Grid Voltage": 0.0,
            "Grid Frequency": None,
            "Battery Voltage": 53.37,
            "Battery Current": 5,
            "Battery Power": 298,
            "Output Voltage": 229.9,
            "Output Active Power": 354,
            "Output Apparent Power": 437,
            "PV Voltage": 258.0,
            "PV Power": 782,
            "Software version": "1.401",
        }
    assert recorder.await_count == 18
    assert all(
        c.args[0][1] == 3 and c.args[0][2] == 0x11 for c in recorder.await_args_list
    )


@pytest.mark.parametrize("words", [[0x51, 0x408], [0x50, 0x204]])
async def test_wrong_identity_never_reads_firmware(words):
    send = AsyncMock(return_value=build_read_holding_response(1, words))
    assert await FelicityDriver().discover(send, **OPTIONS) == ()
    assert send.await_count == 1


def checked(payload):
    return payload + crc16_modbus(payload).to_bytes(2, "little")


@pytest.mark.parametrize(
    "response",
    [
        bytes.fromhex("01 03 04 00 50 04 08 00 00"),
        build_read_holding_response(2, [0x50, 0x408]),
        checked(bytes.fromhex("01 04 04 00 50 04 08")),
        checked(bytes.fromhex("01 03 02 00 50")),
        checked(bytes.fromhex("01 83 02")),
        b"\x01\x03",
    ],
)
async def test_bad_frames_fail_closed(response):
    with pytest.raises(ModbusError):
        await FelicityDriver().discover(AsyncMock(return_value=response), **OPTIONS)


async def test_timeout_and_cancellation_propagate():
    with pytest.raises(TimeoutError):
        await felicity.read_telemetry(AsyncMock(side_effect=TimeoutError))
    with pytest.raises(asyncio.CancelledError):
        await felicity.read_telemetry(AsyncMock(side_effect=asyncio.CancelledError))


@pytest.mark.parametrize(
    "mode,expected", list(felicity.MODES.items()) + [(9, "Unknown")]
)
@pytest.mark.parametrize("flow,line_status", [(0x4000, None), (0x4001, "Line normal")])
async def test_modes_version_gating_and_negative_battery(
    mode, expected, flow, line_status
):
    async def send(request, *_route):
        register = int.from_bytes(request[2:4], "big")
        if register == 0x1101:
            return build_read_holding_response(1, [mode, 9])
        if register == 0x1104:
            return build_read_holding_response(1, [flow])
        if register == 0x1108:
            return build_read_holding_response(1, [5300, 0xFFF9, 0xFE66])
        return FRAMES[request.hex(" ")]

    readings = await felicity.read_telemetry(send)
    assert readings["Operating mode"] == expected
    assert readings["Grid Status"] == line_status
    assert readings["Charge Mode"] is None
    assert readings["Battery Current"] == -7
    assert readings["Battery Power"] == -410


def test_hybrid_keeps_entity_and_per_reading_freshness(hass):
    def point(title, value, **kwargs):
        return {"title": title, "val": value, **kwargs}

    cloud = {
        "CLOUD-SN": {
            "collector": {"pn": "TEST-PN"},
            "device": {"devcode": 2490, "devaddr": 1},
            "data": [
                point("Timestamp", "cloud-stamp"),
                point("AC intput voltage", 219),
                point("AC intput frequency", 50),
                point("BMSSoc", 73),
                point("energyToday", 5),
            ],
        }
    }
    local = {
        "TEST-PN-1": {
            "collector": {"pn": "TEST-PN"},
            "device": {"devaddr": 1, "local_protocol": felicity.DRIVER_KEY},
            "data": [
                point("Timestamp", "local-stamp"),
                point(
                    "Grid Voltage",
                    0,
                    sample_timestamp="local-stamp",
                    sample_source="Local",
                ),
                point("Grid Frequency", None),
            ],
        }
    }
    coordinator = MagicMock(hass=hass, data=cloud)
    entities = {s.unique_id: s for s in _build_sensor_entities(coordinator, set())}
    grid = entities["CLOUD-SN_grid_voltage"]
    soc = entities["CLOUD-SN_bms_state_of_charge"]
    coordinator.data = merge_cloud_and_local(cloud, local, local_available=True)
    assert list(coordinator.data) == ["CLOUD-SN"]
    assert grid.native_value == 0
    assert grid.extra_state_attributes["last_updated"] == "local-stamp"
    assert soc.native_value == 73
    assert soc.extra_state_attributes == {
        "last_updated": "cloud-stamp",
        "reading_source": "Cloud",
    }
    assert entities["CLOUD-SN_grid_frequency"].native_value == 50
    rebuilt = [
        s
        for s in _build_sensor_entities(coordinator, set())
        if s.unique_id == grid.unique_id
    ]
    assert len(rebuilt) == 1
    coordinator.data = merge_cloud_and_local(cloud, local, local_available=False)
    assert grid.native_value == rebuilt[0].native_value == 219
    assert grid.extra_state_attributes["last_updated"] == "cloud-stamp"
    cloud["CLOUD-SN"]["device"]["devcode"] = 2452
    assert (
        merge_cloud_and_local(cloud, local, local_available=True)["CLOUD-SN"]["data"][
            -1
        ]["val"]
        == "Cloud"
    )


async def test_poll_loop_withdraws_failed_sample_and_cancels():
    coordinator = MagicMock()
    coordinator._server.connected = True
    coordinator.driver_key = felicity.DRIVER_KEY
    coordinator._poll_interval = 0
    coordinator._poll_once = AsyncMock(return_value=False)
    coordinator._poll_once.side_effect = [False, asyncio.CancelledError()]
    with pytest.raises(asyncio.CancelledError):
        await DessMonitorLocalCoordinator._poll_loop(coordinator)
    coordinator.async_set_updated_data.assert_called_once_with({})
    assert [
        call.kwargs["cycle"] for call in coordinator._poll_once.await_args_list
    ] == [1, 2]
