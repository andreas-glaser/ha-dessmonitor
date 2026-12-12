"""Replay identifier-free register frames from the IVEM5048 hardware probe."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.helpers.update_coordinator import UpdateFailed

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
from custom_components.dessmonitor.local.server import CollectorIdentity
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


async def test_discovery_and_repeated_poll_use_verified_frames(hass):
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
            "Battery Status": "Battery connected",
            "PV Status": "PV input normal",
            "Load Connection Permission": "Load connect allowable",
            "Battery Flow": "Battery charging",
            "Line Flow": "No power flow",
            "PV MPPT Flow": "PV MPPT working",
            "Load Status": "Load connected",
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

    device.values = await driver.poll(send, device, cycle=2)
    coordinator = MagicMock(
        hass=hass,
        _identity=MagicMock(product_number="TEST-PN", peer_ip="192.0.2.1"),
        _device_code=258,
        _devices={device.serial: device},
        _polled_serials={device.serial},
    )
    coordinator.data = DessMonitorLocalCoordinator._coordinator_data(coordinator)
    entities = {s.unique_id: s for s in _build_sensor_entities(coordinator, set())}
    timestamp = coordinator.data[device.serial]["data"][-2]["val"]
    for suffix, expected in {
        "battery_status": "Battery connected",
        "pv_status": "PV input normal",
        "load_connection_permission": "Load connect allowable",
        "battery_flow": "Battery charging",
        "line_flow": "No power flow",
        "pv_mppt_flow": "PV MPPT working",
        "load_status": "Load connected",
    }.items():
        sensor = entities[f"{device.serial}_{suffix}"]
        assert sensor.native_value == expected
        assert sensor.extra_state_attributes["reading_source"] == "Local"
        assert sensor.extra_state_attributes["last_updated"] == timestamp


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


@pytest.mark.parametrize(
    "battery_code,battery_flow",
    enumerate(("No power flow", "Battery charging", "Battery discharging", None)),
)
@pytest.mark.parametrize(
    "line_code,line_flow",
    enumerate(("No power flow", "Draw power from Line", "Feed power to Line", None)),
)
async def test_power_flow_directions_are_independent(
    battery_code, battery_flow, line_code, line_flow
):
    async def send(request, *_route):
        if request[2:4] == b"\x11\x04":
            word = 1 | (battery_code << 10) | (line_code << 8)
            return build_read_holding_response(1, [word])
        return FRAMES[request.hex(" ")]

    readings = await felicity.read_telemetry(send)
    assert readings["Battery Flow"] == battery_flow
    assert readings["Line Flow"] == line_flow
    assert readings["Battery Status"] == "Battery disconnected"
    assert readings["PV Status"] == "PV input abnormal"
    assert readings["Load Connection Permission"] == "Load connect unallowed"
    assert readings["PV MPPT Flow"] == readings["Load Status"] == "No power flow"


async def test_unsupported_power_flow_ignores_all_flags():
    async def send(request, *_route):
        if request[2:4] == b"\x11\x04":
            return build_read_holding_response(1, [0xFFFE])
        return FRAMES[request.hex(" ")]

    readings = await felicity.read_telemetry(send)
    assert readings["Grid Status"] is None
    assert not readings.keys() & {
        "Battery Status",
        "PV Status",
        "Load Connection Permission",
        "Battery Flow",
        "Line Flow",
        "PV MPPT Flow",
        "Load Status",
    }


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
            "device": {
                "devaddr": 1,
                "local_protocol": felicity.DRIVER_KEY,
                "devcode": 2490,
                "local_address_verified": True,
            },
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


@pytest.mark.parametrize("devcode", [2490, "2490"])
@pytest.mark.parametrize(
    "association",
    [
        "exact",
        "wrong_address",
        "wrong_collector",
        "duplicate_local",
        "duplicate_cloud",
        "unverified",
        "wrong_devcode",
    ],
)
def test_felicity_overlay_requires_unique_collector_and_address(devcode, association):
    def cloud(pn, address, code=2490):
        return {
            "collector": {"pn": pn},
            "device": {"devaddr": address, "devcode": code},
            "data": [{"title": "AC intput voltage", "val": 219}],
        }

    def local(pn, address, voltage, verified=True):
        return {
            "collector": {"pn": pn},
            "device": {
                "devaddr": address,
                "local_protocol": felicity.DRIVER_KEY,
                "devcode": 2490,
                "local_address_verified": verified,
            },
            "data": [{"title": "Grid Voltage", "val": voltage}],
        }

    snapshots = {
        "cloud-a": cloud("A", "1" if association == "exact" else 1, devcode),
        "cloud-b": cloud("B", 1, devcode),
    }
    peers = {
        "local-a": local("A", 1, 0, verified=association != "unverified"),
        "local-b": local("B", 1, 231),
    }
    if association == "exact":
        snapshots["cloud-a-other-address"] = cloud("A", 2)
    elif association == "wrong_address":
        snapshots["cloud-a"]["device"]["devaddr"] = 2
    elif association == "wrong_collector":
        # An equal key is not sufficient when the collector contradicts it.
        peers["cloud-a"] = local("C", 1, 0)
        del peers["local-a"]
    elif association == "duplicate_local":
        peers["other-local-a"] = local("A", 1, 220)
    elif association == "duplicate_cloud":
        snapshots["other-cloud-a"] = cloud("A", 1)
    elif association == "wrong_devcode":
        snapshots["cloud-a"]["device"]["devcode"] = "2452"
    merged = merge_cloud_and_local(snapshots, peers, local_available=True)
    overlaid = {
        name: tuple(p["val"] for p in payload["data"] if p["title"] == "Grid Voltage")
        for name, payload in merged.items()
    }
    assert overlaid["cloud-b"] == (231,)
    assert overlaid["cloud-a"] == ((0,) if association == "exact" else ())
    assert all(
        not points
        for name, points in overlaid.items()
        if name not in {"cloud-a", "cloud-b"}
    )


@pytest.mark.parametrize("hybrid", [False, True])
def test_2490_provenance_follows_selected_alias(hass, hybrid):
    cloud = {
        "CLOUD": {
            "collector": {"pn": "TEST"},
            "device": {"devcode": "2490", "devaddr": 1},
            "data": [
                {"title": "Timestamp", "val": "snapshot"},
                {
                    "title": "AC intput frequency",
                    "val": "0",
                    "sample_timestamp": "invalid-alias",
                },
                {
                    "title": "Grid Frequency",
                    "val": 50,
                    "sample_timestamp": "original-measurement",
                },
                {"title": "AC intput voltage", "val": 220},
            ],
        }
    }
    local = {
        "LOCAL": {
            "collector": {"pn": "TEST"},
            "device": {
                "devaddr": 1,
                "local_protocol": felicity.DRIVER_KEY,
                "devcode": 2490,
                "local_address_verified": True,
            },
            "data": [
                {"title": "Timestamp", "val": "latest-local"},
                {
                    "title": "Grid Frequency",
                    "val": None,
                    "sample_source": "Local",
                    "sample_timestamp": "latest-local",
                },
                {
                    "title": "Grid Voltage",
                    "val": 0,
                    "sample_source": "Local",
                    "sample_timestamp": "latest-local",
                },
            ],
        }
    }
    coordinator = MagicMock(hass=hass, data=cloud)
    entities = {e.unique_id: e for e in _build_sensor_entities(coordinator, set())}
    coordinator.data = merge_cloud_and_local(
        cloud,
        local if hybrid else None,
        local_available=hybrid,
        cloud_source="Cached Cloud",
    )
    frequency = entities["CLOUD_grid_frequency"]
    assert frequency.native_value == 50
    expected_frequency_attrs = {"last_updated": "original-measurement"}
    if hybrid:
        expected_frequency_attrs["reading_source"] = "Cached Cloud"
    assert frequency.extra_state_attributes == expected_frequency_attrs
    voltage = entities["CLOUD_grid_voltage"]
    assert voltage.native_value == (0 if hybrid else 220)
    assert voltage.extra_state_attributes == (
        {"reading_source": "Local", "last_updated": "latest-local"}
        if hybrid
        else {"last_updated": "snapshot"}
    )

    cloud["CLOUD"]["data"].pop(2)
    coordinator.data = merge_cloud_and_local(
        cloud,
        local if hybrid else None,
        local_available=hybrid,
        cloud_source="Cached Cloud",
    )
    assert frequency.native_value is None
    assert not frequency.extra_state_attributes


async def test_felicity_refresh_cannot_restore_local_sample_after_transport_error(hass):
    async def send(request, *_route):
        return FRAMES[request.hex(" ")]

    driver = FelicityDriver()
    (device,) = await driver.discover(send, **OPTIONS)
    local = DessMonitorLocalCoordinator(
        hass, {"local_listen_ip": "127.0.0.1", "local_collector_ip": "127.0.0.1"}
    )
    local._identity = CollectorIdentity("TEST-PN", "127.0.0.1", 258)
    local._driver = driver
    local._device_code = 258
    local._devices = {device.serial: device}
    local._send_command = AsyncMock(side_effect=send)
    assert await local._poll_once(cycle=1)
    local.async_set_updated_data(local._coordinator_data())
    assert local.data[device.serial]["data"]
    local.async_set_update_error(UpdateFailed("Local collector disconnected"))
    await local.async_refresh()
    assert not local.last_update_success
    assert local._send_command.await_count == 9
    local._server = MagicMock(connected=True)

    async def stop_after_cycle(_delay):
        local._server.connected = False

    async def run_one_cycle():
        local._server.connected = True
        with patch("asyncio.sleep", new=stop_after_cycle):
            await local._poll_loop()

    await run_one_cycle()
    assert local.last_update_success
    assert local._send_command.await_count == 18

    local._send_command.side_effect = TimeoutError
    await run_one_cycle()
    assert local.data == {}
    local._server.connected = True
    await local.async_refresh()
    assert local.data == {}
    assert local._send_command.await_count == 19

    local._send_command.side_effect = send
    await run_one_cycle()
    assert local.last_update_success
    assert local.data[device.serial]["data"]
    assert local._send_command.await_count == 28
