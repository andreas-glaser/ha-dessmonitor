"""Replay identifier-free register frames from the IVEM5048 hardware probe."""

from __future__ import annotations

import asyncio
import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.helpers.update_coordinator import UpdateFailed

from custom_components.dessmonitor import DessMonitorDataUpdateCoordinator
from custom_components.dessmonitor.local import felicity
from custom_components.dessmonitor.local.coordinator import (
    DessMonitorLocalCoordinator,
    InverterSilent,
)
from custom_components.dessmonitor.local.drivers import (
    FelicityDriver,
    discover_supported_devices,
)
from custom_components.dessmonitor.local.hybrid import (
    DessMonitorHybridCoordinator,
    merge_cloud_and_local,
)
from custom_components.dessmonitor.local.modbus import (
    ModbusError,
    build_read_holding_request,
    build_read_holding_response,
    crc16_modbus,
)
from custom_components.dessmonitor.local.server import CollectorIdentity
from custom_components.dessmonitor.sensor import _build_sensor_entities

ROWS = json.loads(
    (Path(__file__).parents[1] / "fixtures" / "felicity_ivem5048_rtu.json").read_text()
)
FRAMES = {row["request_hex"]: bytes.fromhex(row["response_hex"]) for row in ROWS}
OPTIONAL_READS = json.loads(
    (
        Path(__file__).parents[1] / "fixtures" / "felicity_ivem5048_optional_reads.json"
    ).read_text()
)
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
    timestamp = device.metadata["sample_timestamps"]["Battery Status"]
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


@pytest.fixture
async def optional_device():
    async def send(request, code, address):
        assert (code, address) == (258, 1)
        return FRAMES[request.hex(" ")]

    driver = FelicityDriver()
    (device,) = await driver.discover(send, **OPTIONS)
    device.values = await driver.poll(send, device, cycle=1)
    return driver, device, send


async def test_recorded_optional_samples_follow_slow_cadence(optional_device):
    driver, device, core_send = optional_device
    bms, load = OPTIONAL_READS["bms"], OPTIONAL_READS["load"]
    send = AsyncMock(
        side_effect=[
            build_read_holding_response(1, sample["words"])
            for sample in (bms[0], load[0], bms[1], load[1])
        ]
    )
    for cycle in range(1, 11):
        previous = device.metadata["sample_timestamps"].copy()
        device.values = await driver.poll(core_send, device, cycle=cycle)
        timestamps = device.metadata["sample_timestamps"]
        for title in ("BMS State of Charge", "Load Percent"):
            if title in previous:
                assert timestamps[title] == previous[title]
        changed = await driver.poll_optional(
            send, device, now=(cycle - 1) * 5, poll_interval=5
        )
        assert changed == (cycle in (1, 4, 7, 10))
        assert (
            device.values["BMS State of Charge"]
            == bms[(cycle - 1) // 6]["display_percent"]
        )
        if cycle >= 4:
            assert device.values["Load Percent"] == load[(cycle - 4) // 6]["words"][0]
    assert [call.args for call in send.await_args_list] == [
        (build_read_holding_request(1, register, count), 258, 1)
        for register, count in ((0x1130, 3), (0x1120, 1)) * 2
    ]


@pytest.mark.parametrize(
    "words,expected",
    [
        ([0xFF00, 1, 0], 0),
        ([0xFFFF, 1, 100], 100),
        ([0, 0, 87], None),
        ([0, 0xFFFF, 87], None),
        ([0, 1, 101], None),
        ([0, 1, 0xFFFF], None),
    ],
)
async def test_bms_soc_validity_uses_pack_count_and_range(words, expected):
    send = AsyncMock(return_value=build_read_holding_response(1, words))
    assert await felicity.read_bms_soc(send) == expected


@pytest.mark.parametrize("word,expected", [(0, 0), (115, 115), (0xFFFF, None)])
async def test_optional_load_accepts_zero_and_overload(word, expected):
    send = AsyncMock(return_value=build_read_holding_response(1, [word]))
    assert await felicity.read_load_percent(send) == expected


@pytest.mark.parametrize("word", [0x0001, 0x8000])
@pytest.mark.parametrize("core_failure", [False, True])
async def test_only_confirmed_disconnected_battery_withdraws_soc(
    optional_device, word, core_failure
):
    driver, device, core_send = optional_device
    optional_send = AsyncMock(
        return_value=build_read_holding_response(1, [65453, 1, 87])
    )
    assert await driver.poll_optional(
        optional_send, device, now=(1 - 1) * 5, poll_interval=5
    )

    async def send(request, *route):
        if request == build_read_holding_request(1, 0x1104, 1):
            return build_read_holding_response(1, [word])
        if core_failure and request == build_read_holding_request(1, 0x1117, 1):
            raise TimeoutError
        return await core_send(request, *route)

    if core_failure:
        with pytest.raises(TimeoutError):
            await driver.poll(send, device, cycle=7)
    else:
        device.values = await driver.poll(send, device, cycle=7)
    assert device.values.get("BMS State of Charge") == (87 if word == 0x8000 else None)
    assert not await driver.poll_optional(
        optional_send, device, now=30, poll_interval=5
    )
    assert [call.args[0] for call in optional_send.await_args_list] == [
        build_read_holding_request(1, 0x1130, 3),
        build_read_holding_request(1, 0x1120, 1),
    ]


async def test_unverified_firmware_never_reads_optional_registers(optional_device):
    driver, device, _ = optional_device
    device.firmware = "1.400"
    send = AsyncMock()
    for cycle in (1, 4):
        assert not await driver.poll_optional(
            send, device, now=(cycle - 1) * 5, poll_interval=5
        )
    send.assert_not_awaited()


@pytest.mark.parametrize(
    "response",
    [
        TimeoutError(),
        ConnectionError(),
        b"",
        b"\x01\x03\x02\x00\x64\x00\x00",
        build_read_holding_response(2, [100]),
        checked(b"\x01\x04\x02\x00\x64"),
        build_read_holding_response(1, [1, 1, 75]),
        checked(b"\x01\x83\x02"),
    ],
)
async def test_optional_failure_retains_fresh_reading(optional_device, response):
    driver, device, _ = optional_device
    send = AsyncMock(return_value=build_read_holding_response(1, [9]))
    device.metadata["optional_due"] = {"BMS State of Charge": 60, "Load Percent": 15}
    assert await driver.poll_optional(send, device, now=(4 - 1) * 5, poll_interval=5)
    old = device.values.copy()
    timestamps = device.metadata["sample_timestamps"].copy()
    if isinstance(response, Exception):
        send.side_effect = response
    else:
        send.return_value = response
    assert not await driver.poll_optional(
        send, device, now=(10 - 1) * 5, poll_interval=5
    )
    assert device.values == old
    assert device.metadata["sample_timestamps"] == timestamps
    assert send.await_count == 2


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
                point("BMSSoc", 65535, sample_timestamp="invalid-cloud-stamp"),
                point("BMSSoc", 73, sample_timestamp="cloud-soc-stamp"),
                point("Load percentage", 12, unit="%"),
                point("Battery connect", "Battery connected"),
                point("Batter flow", "Battery discharging"),
                point("Line flow", "Draw power from Line"),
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
                point(
                    "Battery Status",
                    "Battery disconnected",
                    sample_timestamp="local-stamp",
                    sample_source="Local",
                ),
                point("Battery Flow", None),
                point(
                    "Line Flow",
                    "No power flow",
                    sample_timestamp="local-stamp",
                    sample_source="Local",
                ),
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
        "last_updated": "cloud-soc-stamp",
        "reading_source": "Cloud",
    }
    assert entities["CLOUD-SN_grid_frequency"].native_value == 50
    battery_status = entities["CLOUD-SN_battery_status"]
    battery_flow = entities["CLOUD-SN_battery_flow"]
    line_flow = entities["CLOUD-SN_line_flow"]
    assert battery_status.native_value == "Battery disconnected"
    assert battery_status.extra_state_attributes["last_updated"] == "local-stamp"
    assert battery_status.extra_state_attributes["reading_source"] == "Local"
    assert battery_flow.native_value == "Battery discharging"
    assert battery_flow.extra_state_attributes["last_updated"] == "cloud-stamp"
    assert line_flow.native_value == "No power flow"
    coordinator.data = merge_cloud_and_local(
        cloud, local, local_available=True, cloud_source="Cached Cloud"
    )
    assert battery_flow.extra_state_attributes["reading_source"] == "Cached Cloud"
    assert battery_flow.extra_state_attributes["last_updated"] == "cloud-stamp"
    assert line_flow.extra_state_attributes["reading_source"] == "Local"
    points = local["TEST-PN-1"]["data"]
    for title, value in (("BMS State of Charge", 0), ("Load Percent", 115)):
        points.append(
            point(
                title,
                value,
                unit="%",
                sample_timestamp="optional-stamp",
                sample_source="Local",
            )
        )
    coordinator.data = merge_cloud_and_local(
        cloud, local, local_available=True, cloud_source="Cached Cloud"
    )
    assert soc.native_value == 0
    assert soc.device_class == "battery"
    assert soc.state_class == "measurement"
    assert soc.native_unit_of_measurement == "%"
    assert soc.extra_state_attributes["reading_source"] == "Local"
    assert soc.extra_state_attributes["last_updated"] == "optional-stamp"
    assert entities["CLOUD-SN_load_percent"].native_value == 115
    points.pop()
    points.pop()
    coordinator.data = merge_cloud_and_local(
        cloud, local, local_available=True, cloud_source="Cached Cloud"
    )
    assert soc.native_value == 73
    assert soc.extra_state_attributes["reading_source"] == "Cached Cloud"
    assert soc.extra_state_attributes["last_updated"] == "cloud-soc-stamp"
    points.append(
        point(
            "BMS State of Charge",
            86,
            unit="%",
            sample_timestamp="recovered-stamp",
            sample_source="Local",
        )
    )
    coordinator.data = merge_cloud_and_local(
        cloud, local, local_available=True, cloud_source="Cached Cloud"
    )
    assert soc.native_value == 86
    assert soc.extra_state_attributes["last_updated"] == "recovered-stamp"
    assert (
        sum(
            entity.unique_id == soc.unique_id
            for entity in _build_sensor_entities(coordinator, set())
        )
        == 1
    )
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
    coordinator._driver = FelicityDriver()
    coordinator.last_update_success = True
    coordinator._poll_interval = 0
    coordinator._coordinator_data.return_value = {}
    coordinator._poll_once = AsyncMock(return_value=False)
    coordinator._poll_once.side_effect = [False, asyncio.CancelledError()]
    with pytest.raises(asyncio.CancelledError):
        await DessMonitorLocalCoordinator._poll_loop(coordinator)
    assert coordinator.data == {}
    coordinator.async_set_update_error.assert_called_once()
    assert (
        str(coordinator.async_set_update_error.call_args.args[0]) == "Local poll failed"
    )
    coordinator.async_update_listeners.assert_not_called()
    coordinator.async_set_updated_data.assert_not_called()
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


@pytest.mark.parametrize("timeout", [False, True])
async def test_core_sample_is_published_before_optional_read(
    hass, optional_device, timeout
):
    driver, device, core_send = optional_device
    coordinator = DessMonitorLocalCoordinator(
        hass, {"local_listen_ip": "127.0.0.1", "local_collector_ip": "127.0.0.1"}
    )
    coordinator._driver = driver
    coordinator._identity = MagicMock(product_number="TEST-PN", peer_ip="127.0.0.1")
    coordinator._device_code = 258
    coordinator._devices = {device.serial: device}
    coordinator._server = MagicMock(connected=True, session_facts={"connected": True})
    core_points = {}

    async def send(request, *, device_code, device_address):
        if request == build_read_holding_request(1, 0x1130, 3):
            points = coordinator.data[device.serial]["data"]
            assert any(p["title"] == "PV Power" and p["val"] == 782 for p in points)
            core_points.update({p["title"]: p for p in points})
            coordinator._server.connected = False
            coordinator._polled_serials.clear()
            if timeout:
                raise TimeoutError
            return build_read_holding_response(1, [65453, 1, 87])
        return await core_send(request, device_code, device_address)

    coordinator._server.send_command = AsyncMock(side_effect=send)
    with patch.object(asyncio, "sleep", new=AsyncMock()):
        await coordinator._poll_loop()
    if coordinator._optional_expiry_handle is not None:
        coordinator._optional_expiry_handle.cancel()
    assert coordinator.last_update_success
    assert coordinator._server.send_command.await_count == 10
    points = {p["title"]: p for p in coordinator.data[device.serial]["data"]}
    assert points["PV Power"] == core_points["PV Power"]
    assert points["Timestamp"] == core_points["Timestamp"]
    assert "BMS State of Charge" not in points
    assert not device.metadata.get("optional_history")


@pytest.mark.parametrize("empty_schedule", [False, True])
async def test_reconnect_before_first_optional_poll(
    hass, optional_device, monkeypatch, empty_schedule
):
    driver, device, core_send = optional_device
    local = DessMonitorLocalCoordinator(
        hass,
        {
            "local_listen_ip": "127.0.0.1",
            "local_collector_ip": "127.0.0.1",
            "local_poll_interval": 30,
        },
    )
    identity = CollectorIdentity("TEST-PN", "127.0.0.1", 258)
    local._identity = identity
    local._announcer.start = AsyncMock()
    local._announcer.stop = AsyncMock()
    local._server = MagicMock(
        connected=True, session_facts={"connected": True}, disconnect=AsyncMock()
    )
    tick = 0
    epoch = datetime(2026, 1, 1, tzinfo=timezone.utc)
    monkeypatch.setattr(
        "homeassistant.util.dt.utcnow", lambda: epoch + timedelta(seconds=tick)
    )
    for module in ("coordinator", "drivers"):
        monkeypatch.setattr(
            f"custom_components.dessmonitor.local.{module}.monotonic", lambda: tick
        )
    soc = build_read_holding_request(1, 0x1130, 3)
    load = build_read_holding_request(1, 0x1120, 1)
    attempted = []

    async def send(request, code, address):
        if request in (soc, load):
            points = local.data[device.serial]["data"]
            assert any(point["title"] == "PV Power" for point in points)
            attempted.append((tick, request))
            return build_read_holding_response(
                1, [65453, 1, 55] if request == soc else [9]
            )
        return await core_send(request, code, address)

    async def sleep(delay):
        nonlocal tick
        assert delay == 30
        tick += 30
        if tick == 60:
            local._server.connected = False

    local._send_command = send
    rediscovered = replace(
        device, values={}, metadata={"firmware_sample_timestamp": epoch.isoformat()}
    )
    discover = AsyncMock(side_effect=[(driver, (device,)), (driver, (rediscovered,))])
    with patch(
        "custom_components.dessmonitor.local.coordinator.discover_supported_devices",
        new=discover,
    ):
        try:
            await local._discover(identity)
            if empty_schedule:
                device.metadata["optional_due"] = {}
            await local._async_collector_disconnected()
            with (
                patch.object(asyncio.get_running_loop(), "time", new=lambda: tick),
                patch.object(asyncio, "sleep", new=sleep),
            ):
                await local._async_collector_ready(identity)
                await local._session_task
        finally:
            local._cancel_optional_expiry()

    local._server.disconnect.assert_not_awaited()
    assert local.last_update_success
    assert attempted == [(t, request) for t in (0, 30) for request in (soc, load)]
    values, stamps = driver.retained_readings(rediscovered)
    assert values == {"BMS State of Charge": 55, "Load Percent": 9}
    assert set(stamps.values()) == {(epoch + timedelta(seconds=30)).isoformat()}
    assert set(rediscovered.metadata["optional_deadlines"].values()) == {150}


@pytest.mark.parametrize("session_failure", [None, "silent_tunnel", "disconnect"])
async def test_retained_soc_and_load_survive_interleaved_hybrid_updates(
    hass, optional_device, monkeypatch, session_failure
):
    driver, device, core_send = optional_device
    now = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
    received = now
    initial_soc = 55 if session_failure else 84
    monkeypatch.setattr("homeassistant.util.dt.utcnow", lambda: now)
    for module in ("drivers", "coordinator"):
        monkeypatch.setattr(
            f"custom_components.dessmonitor.local.{module}.monotonic",
            lambda: now.timestamp(),
        )
    hybrid = DessMonitorHybridCoordinator(
        hass,
        MagicMock(close=AsyncMock()),
        300,
        {"local_listen_ip": "127.0.0.1", "local_collector_ip": "127.0.0.1"},
        "retained-test",
    )
    local = hybrid.local
    local._driver = driver
    local._identity = MagicMock(product_number="TEST-PN", peer_ip="127.0.0.1")
    local._device_code = 258
    local._devices = {device.serial: device}
    local._send_command = core_send
    stamp = "2026-01-01T00:00:00+00:00"
    hybrid._cached_cloud_data = {
        "CLOUD-SN": {
            "collector": {"pn": "TEST-PN"},
            "device": {"devcode": 2490, "devaddr": 1},
            "data": [
                {"title": "Timestamp", "val": stamp},
                {"title": "BMSSoc", "val": 37},
                {"title": "Load percentage", "val": 12},
            ],
        }
    }
    hybrid.data = hybrid._cached_cloud_data
    entities = {
        sensor.unique_id: sensor for sensor in _build_sensor_entities(hybrid, set())
    }
    soc = entities["CLOUD-SN_bms_state_of_charge"]
    load = entities["CLOUD-SN_load_percent"]
    freshness = entities["CLOUD-SN_last_reading_received"]
    hybrid._initial_refresh_completed = True
    hybrid._cloud_stale = True
    publications = []
    remove_listener = hybrid.async_add_listener(
        lambda: publications.append(
            (soc.native_value, soc.extra_state_attributes.copy())
        )
    )

    def flush_local_push():
        # Flush the local coordinator's coalesced callback before the next event.
        hybrid._local_push_handle.cancel()
        hybrid._publish_local_update()
        freshness._note_reported_stamp()

    async def publish_local():
        local.async_set_updated_data(local._coordinator_data())
        flush_local_push()

    async def optional(cycle, words):
        send = AsyncMock(return_value=build_read_holding_response(1, words))
        assert await driver.poll_optional(
            send, device, now=(cycle - 1) * 5, poll_interval=5
        )
        await publish_local()

    entered, release = asyncio.Event(), asyncio.Event()

    async def failed_cloud():
        entered.set()
        await release.wait()
        raise TimeoutError

    refresh = None
    try:
        assert await local._poll_once(cycle=1)
        await optional(1, [65453, 1, initial_soc])
        soc_stamp = now.isoformat()
        now += timedelta(seconds=15)
        assert await local._poll_once(cycle=4)
        await optional(4, [9])
        load_stamp = now.isoformat()
        with patch.object(
            DessMonitorDataUpdateCoordinator,
            "_async_update_data",
            side_effect=failed_cloud,
        ):
            refresh = asyncio.create_task(hybrid.async_refresh())
            await entered.wait()
            for cycle in (5, 6, 7, 8):
                now += timedelta(seconds=5)
                local._send_command = (
                    AsyncMock(side_effect=TimeoutError) if cycle == 6 else core_send
                )
                assert await local._poll_once(cycle=cycle) == (cycle != 6)
                await publish_local()
                if cycle == 7:
                    assert not await driver.poll_optional(
                        AsyncMock(return_value=b""),
                        device,
                        now=(cycle - 1) * 5,
                        poll_interval=5,
                    )
                assert soc.native_value == initial_soc
                assert soc.extra_state_attributes["last_updated"] == soc_stamp
                assert load.native_value == 9
                assert load.extra_state_attributes["reading_source"] == "Local"
                assert load.extra_state_attributes["last_updated"] == load_stamp
            release.set()
            await refresh
        assert publications and all(
            value == initial_soc
            and attrs["reading_source"] == "Local"
            and attrs["last_updated"] == soc_stamp
            for value, attrs in publications
        )
        if session_failure:
            last_received = freshness.native_value
            now = received + timedelta(seconds=37, microseconds=506626)
            if session_failure == "silent_tunnel":
                monkeypatch.setattr(
                    local._server, "async_probe_liveness", AsyncMock(return_value=True)
                )
                await local._handle_silent_tunnel(
                    InverterSilent("Local inverter stopped answering status requests")
                )
            else:
                monkeypatch.setattr(local._announcer, "start", AsyncMock())
                await local._async_collector_disconnected()
            flush_local_push()
            assert not local.last_update_success
            assert not hybrid.local_overlay_active
            assert freshness.native_value == last_received
            aggregate = {p["title"]: p["val"] for p in hybrid.data["CLOUD-SN"]["data"]}
            assert aggregate["Data Source"] == "Cached Cloud"
            assert aggregate["Timestamp"] == stamp
            points = local.hybrid_data()[device.serial]["data"]
            assert {p["title"] for p in points} == {
                "BMS State of Charge",
                "Load Percent",
                "Timestamp",
                "Data Source",
            }
            assert load.native_value == 9
            assert load.extra_state_attributes["last_updated"] == load_stamp
            observed = (
                soc.native_value,
                soc.extra_state_attributes["reading_source"],
                soc.extra_state_attributes["last_updated"],
            )
            now = received + timedelta(seconds=49, microseconds=966698)
            assert await local._poll_once(cycle=13)
            await optional(13, [65201, 1, 55])
            assert soc.native_value == 55
            assert soc.extra_state_attributes["last_updated"] == now.isoformat()
            assert observed == (55, "Local", soc_stamp)
            assert freshness.native_value > last_received
            last_received = freshness.native_value

            local._schedule_optional_expiry()
            deadline = local._optional_expiry_handle
            assert deadline is not None
            await local._async_collector_disconnected()
            flush_local_push()
            assert soc.native_value == 55
            now += timedelta(seconds=120)
            deadline.cancel()
            local._expire_optional_readings()
            flush_local_push()
            assert not local.last_update_success
            assert soc.native_value == 55
            assert soc.extra_state_attributes["reading_source"] == "Held Local"
            assert load.native_value == 9
            assert load.extra_state_attributes["reading_source"] == "Held Local"
            assert freshness.native_value == last_received
            return
        # Miss the two scheduled slots independently, as the real loop does.
        assert not await driver.poll_optional(
            AsyncMock(return_value=b""), device, now=45, poll_interval=5
        )
        now += timedelta(seconds=25)
        assert await local._poll_once(cycle=13)
        await publish_local()
        assert soc.native_value == initial_soc
        assert soc.extra_state_attributes["reading_source"] == "Local"
        assert soc.extra_state_attributes["last_updated"] == soc_stamp
        assert load.native_value == 9
        await optional(13, [65201, 1, 83])
        assert soc.native_value == 83
        assert soc.extra_state_attributes["reading_source"] == "Local"
        assert soc.extra_state_attributes["last_updated"] == now.isoformat()
        now += timedelta(seconds=15)
        assert await local._poll_once(cycle=16)
        await publish_local()
        assert load.native_value == 9
        await optional(16, [0])
        assert load.native_value == 0
        await optional(19, [0, 0, 87])
        assert soc.native_value == 37
        await optional(25, [0, 1, 0])
        assert soc.native_value == 0
    finally:
        if refresh is not None and not refresh.done():
            release.set()
            await refresh
        remove_listener()
        await hybrid.async_shutdown()


@pytest.mark.parametrize("mismatch", [None, "collector", "route"])
async def test_rediscovery_only_retains_readings_on_same_verified_route(
    hass, optional_device, monkeypatch, mismatch
):
    driver, device, core_send = optional_device
    now = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
    monkeypatch.setattr("homeassistant.util.dt.utcnow", lambda: now)
    for module in ("drivers", "coordinator"):
        monkeypatch.setattr(
            f"custom_components.dessmonitor.local.{module}.monotonic",
            lambda: now.timestamp(),
        )
    local = DessMonitorLocalCoordinator(
        hass, {"local_listen_ip": "127.0.0.1", "local_collector_ip": "127.0.0.1"}
    )
    identity = CollectorIdentity("TEST-PN", "127.0.0.1", 258)
    local._identity = identity
    local._driver = driver
    local._devices = {device.serial: device}
    local._device_code = 258
    local._send_command = core_send
    local._announcer.start = AsyncMock()
    local._announcer.stop = AsyncMock()
    assert await local._poll_once(cycle=1)
    for cycle, words in ((1, [65201, 1, 55]), (4, [12])):
        send = AsyncMock(return_value=build_read_holding_response(1, words))
        assert await driver.poll_optional(
            send, device, now=(cycle - 1) * 5, poll_interval=5
        )
    start = now
    original_timestamp = start.isoformat()
    local.async_set_updated_data(local._coordinator_data())
    local._schedule_optional_expiry()
    expiry = local._optional_expiry_handle
    assert expiry is not None
    now += timedelta(seconds=37)
    try:
        for _ in range(2):
            await local._async_collector_disconnected()
            assert not local.last_update_success
            rediscovered = replace(
                device,
                values={},
                metadata={"firmware_sample_timestamp": now.isoformat()},
                collector_address=2 if mismatch == "route" else 1,
            )
            new_identity = (
                CollectorIdentity("OTHER-PN", "127.0.0.1", 258)
                if mismatch == "collector"
                else identity
            )
            with (
                patch.object(local, "_run_session", new=AsyncMock()),
                patch(
                    "custom_components.dessmonitor.local.coordinator.discover_supported_devices",
                    new=AsyncMock(return_value=(driver, (rediscovered,))),
                ),
            ):
                await local._async_collector_ready(new_identity)
                if mismatch == "collector":
                    assert local.hybrid_data() == {}
                await local._discover(new_identity)
            assert local.last_update_success
            if mismatch:
                assert "BMS State of Charge" not in rediscovered.values
                assert "Load Percent" not in rediscovered.values
                return
            for title, expected in (("BMS State of Charge", 55), ("Load Percent", 12)):
                assert rediscovered.values[title] == expected
                assert (
                    rediscovered.metadata["sample_timestamps"][title]
                    == original_timestamp
                )
            # Rediscovery cannot move the scheduled expiration.
            assert local._optional_expiry_handle is expiry
            now += timedelta(seconds=5)
        await local._async_collector_disconnected()
        now = start + timedelta(seconds=120)
        assert local.hybrid_data()[device.serial]["held_optional"] == {
            "BMS State of Charge": (55, original_timestamp),
            "Load Percent": (12, original_timestamp),
        }
        expiry.cancel()
        local._expire_optional_readings()
        assert local._optional_expiry_handle is None
        assert not local.last_update_success

        # A new valid measurement establishes its own deadline.
        assert await local._poll_once(cycle=13)
        send = AsyncMock(return_value=build_read_holding_response(1, [65201, 1, 54]))
        assert await driver.poll_optional(
            send, rediscovered, now=(13 - 1) * 5, poll_interval=5
        )
        assert (
            rediscovered.metadata["sample_timestamps"]["BMS State of Charge"]
            == now.isoformat()
        )

        # A valid frame reporting no pack invalidates the retained SOC immediately.
        send.return_value = build_read_holding_response(1, [65201, 0, 54])
        assert await driver.poll_optional(
            send, rediscovered, now=(19 - 1) * 5, poll_interval=5
        )
        await local._async_collector_disconnected()
        assert (
            "BMS State of Charge"
            not in local.hybrid_data()[device.serial]["held_optional"]
        )
        assert "BMS State of Charge" not in rediscovered.metadata["sample_timestamps"]
        replacement = replace(
            rediscovered,
            values={},
            metadata={"firmware_sample_timestamp": now.isoformat()},
        )
        with patch(
            "custom_components.dessmonitor.local.coordinator.discover_supported_devices",
            new=AsyncMock(return_value=(driver, (replacement,))),
        ):
            await local._discover(identity)
        assert "BMS State of Charge" not in replacement.values
    finally:
        if local._optional_expiry_handle is not None:
            local._optional_expiry_handle.cancel()
        await local._cancel_session()


@pytest.mark.parametrize("error", [ConnectionResetError, asyncio.CancelledError])
async def test_confirmed_disconnect_invalidates_soc_before_core_poll_ends(
    optional_device, error
):
    driver, device, core_send = optional_device
    send = AsyncMock(return_value=build_read_holding_response(1, [65201, 1, 0]))
    assert await driver.poll_optional(send, device, now=(1 - 1) * 5, poll_interval=5)

    async def interrupted(request, *route):
        if request == build_read_holding_request(1, 0x1104, 1):
            return build_read_holding_response(1, [0x0001])
        if request == build_read_holding_request(1, 0x1117, 1):
            assert "BMS State of Charge" not in driver.retained_readings(device)[0]
            raise error
        return await core_send(request, *route)

    with pytest.raises(error):
        await driver.poll(interrupted, device, cycle=2)
    assert device.values == {}
    assert not device.metadata["optional_deadlines"]


async def test_expiry_uses_receipt_clock_and_shutdown_cancels_timer(
    hass, optional_device, monkeypatch
):
    driver, device, _ = optional_device
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    ticks = 100.0
    monkeypatch.setattr("homeassistant.util.dt.utcnow", lambda: now)
    for module in ("drivers", "coordinator"):
        monkeypatch.setattr(
            f"custom_components.dessmonitor.local.{module}.monotonic", lambda: ticks
        )
    local = DessMonitorLocalCoordinator(
        hass, {"local_listen_ip": "127.0.0.1", "local_collector_ip": "127.0.0.1"}
    )
    local._driver = driver
    local._identity = CollectorIdentity("TEST-PN", "127.0.0.1", 258)
    local._device_code = 258
    local._devices = {device.serial: device}
    local._polled_serials = {device.serial}
    send = AsyncMock(return_value=build_read_holding_response(1, [65201, 1, 54]))
    try:
        assert await driver.poll_optional(
            send, device, now=(1 - 1) * 5, poll_interval=5
        )
        local._schedule_optional_expiry()
        old_timer = local._optional_expiry_handle
        assert old_timer is not None
        ticks += 30
        now += timedelta(seconds=30)
        send.return_value = build_read_holding_response(1, [65201, 1, 0])
        assert await driver.poll_optional(
            send, device, now=(7 - 1) * 5, poll_interval=5
        )
        local._schedule_optional_expiry()
        new_timer = local._optional_expiry_handle
        assert new_timer is not None
        assert old_timer.cancelled()

        # Evaluate an expiry wake-up at the old deadline with a backwards wall clock.
        ticks = 220
        now -= timedelta(hours=1)
        local._expire_optional_readings()
        assert new_timer.cancelled()
        live_timer = local._optional_expiry_handle
        assert live_timer is not None
        points = local.hybrid_data()[device.serial]["data"]
        assert (
            next(p["val"] for p in points if p["title"] == "BMS State of Charge") == 0
        )
        ticks = 250
        # Publication filters at the deadline, even before the timer is serviced.
        monkeypatch.setattr(
            DessMonitorLocalCoordinator, "connected", property(lambda _: True)
        )
        points = (await local._async_update_data())[device.serial]["data"]
        assert not any(p["title"] == "BMS State of Charge" for p in points)
        local.async_set_update_error(UpdateFailed("Local collector disconnected"))
        with pytest.raises(UpdateFailed, match="telemetry is unavailable"):
            await local._async_update_data()
    finally:
        await local.async_shutdown()
    assert live_timer.cancelled()
    assert local._optional_expiry_handle is None
    local._expire_optional_readings()
    assert local._optional_expiry_handle is None


@pytest.mark.parametrize(
    "ambiguous", ["address", "collector", "cloud", "local", "unverified"]
)
@pytest.mark.parametrize("expired", [False, True])
def test_retained_only_snapshot_requires_unique_verified_cloud_route(
    ambiguous, expired
):
    cloud = {
        "CLOUD-SN": {
            "collector": {"pn": "TEST-PN"},
            "device": {"devcode": 2490, "devaddr": 1},
            "data": [{"title": "BMSSoc", "val": 37}],
        }
    }
    local = {
        "TEST-PN-1": {
            "collector": {"pn": "TEST-PN" if ambiguous != "collector" else "OTHER-PN"},
            "device": {
                "devaddr": 2 if ambiguous == "address" else 1,
                "local_protocol": felicity.DRIVER_KEY,
                "devcode": 2490,
                "local_address_verified": ambiguous != "unverified",
            },
            "data": [{"title": "BMS State of Charge", "val": 55}],
            "retained_only": True,
        }
    }
    if expired:
        local["TEST-PN-1"]["data"] = []
        local["TEST-PN-1"]["held_optional"] = {
            "BMS State of Charge": (55, "2026-01-01T00:00:00+00:00")
        }
    if ambiguous == "cloud":
        cloud["OTHER-SN"] = cloud["CLOUD-SN"].copy()
    if ambiguous == "local":
        local["DUPLICATE"] = local["TEST-PN-1"].copy()
    if ambiguous == "collector":
        local["CLOUD-SN"] = local.pop("TEST-PN-1")
    merged = merge_cloud_and_local(cloud, local, local_available=True)
    assert all(
        point["val"] != 55 for payload in merged.values() for point in payload["data"]
    )


@pytest.mark.parametrize(
    "local_title,cloud_title,local_value,cloud_value",
    [
        ("BMS State of Charge", "BMSSoc", 0, 37),
        ("Load Percent", "Load percentage", 0, 12),
        (
            "Battery Status",
            "Battery connect",
            "Battery connected",
            "Battery disconnected",
        ),
        ("Battery Flow", "Batter flow", "Battery discharging", "Battery charging"),
        ("PV Status", "PV input connect", "PV input normal", "PV input abnormal"),
        (
            "Load Connection Permission",
            "Load connect",
            "Load connect allowable",
            "Load connect unallowed",
        ),
        ("Load Status", "Load flow", "Load connected", "No power flow"),
        ("Line Flow", "Line flow", "Draw power from Line", "No power flow"),
        ("PV MPPT Flow", "PV MPPT flow", "PV MPPT working", "No power flow"),
    ],
)
def test_expanded_telemetry_aliases_follow_both_sources(
    hass, local_title, cloud_title, local_value, cloud_value
):
    stamp_cloud = "2026-01-01T00:00:00+00:00"
    stamp_local = "2026-01-01T00:00:05+00:00"
    cloud = {
        "CLOUD": {
            "collector": {"pn": "TEST"},
            "device": {"devaddr": 1, "devcode": 2490},
            "data": [
                {"title": "Timestamp", "val": stamp_cloud},
                {
                    "title": cloud_title,
                    "val": cloud_value,
                    "sample_timestamp": stamp_cloud,
                    "sample_source": "Cloud",
                },
            ],
        }
    }
    local = {
        "LOCAL": {
            "collector": {"pn": "TEST"},
            "device": {
                "devaddr": 1,
                "devcode": 2490,
                "local_protocol": felicity.DRIVER_KEY,
                "local_address_verified": True,
            },
            "data": [
                {
                    "title": local_title,
                    "val": local_value,
                    "sample_timestamp": stamp_local,
                    "sample_source": "Local",
                }
            ],
        }
    }
    from_local = merge_cloud_and_local(cloud, local, local_available=True)
    cloud = merge_cloud_and_local(cloud, {}, local_available=False)
    local_coordinator = MagicMock(hass=hass, data=from_local)
    cloud_coordinator = MagicMock(hass=hass, data=cloud)
    local_entities = {
        s.unique_id: s for s in _build_sensor_entities(local_coordinator, set())
    }
    cloud_entities = {
        s.unique_id: s for s in _build_sensor_entities(cloud_coordinator, set())
    }
    assert local_entities.keys() == cloud_entities.keys()
    identity = next(
        key
        for key in cloud_entities
        if not key.endswith(("last_reading_received", "data_source"))
    )
    for data, value, source, stamp in (
        (from_local, local_value, "Local", stamp_local),
        (cloud, cloud_value, "Cloud", stamp_cloud),
        (from_local, local_value, "Local", stamp_local),
    ):
        local_coordinator.data = cloud_coordinator.data = data
        for entity in (local_entities[identity], cloud_entities[identity]):
            assert entity.native_value == value
            assert entity.extra_state_attributes["reading_source"] == source
            assert entity.extra_state_attributes["last_updated"] == stamp


@pytest.mark.parametrize("interval", [2, 5, 10, 30, 60])
async def test_optional_cadence_tolerates_two_missed_reads(
    optional_device, monkeypatch, interval
):
    driver, device, _ = optional_device
    ticks = 0
    failed = False
    calls = []
    monkeypatch.setattr(
        "custom_components.dessmonitor.local.drivers.monotonic", lambda: ticks
    )

    async def send(request, *_):
        calls.append((ticks, request[2:4]))
        if failed:
            raise TimeoutError
        return build_read_holding_response(
            1, [0, 1, 0] if request[2:4] == b"\x11\x30" else [0]
        )

    period = max(30, interval)
    for ticks in range(0, 4 * period + 1, interval):
        failed = 2 * period <= ticks < 4 * period
        if ticks:
            assert driver.retained_readings(device)[0]["BMS State of Charge"] == 0
        await driver.poll_optional(send, device, now=ticks, poll_interval=interval)
    for register in (b"\x11\x30", b"\x11\x20"):
        times = [tick for tick, address in calls if address == register]
        assert len(times) >= 4
        assert set(b - a for a, b in zip(times, times[1:])) == {period}
    ticks += 4 * period - 0.001
    assert driver.retained_readings(device)[0]["BMS State of Charge"] == 0
    ticks += 0.001
    assert "BMS State of Charge" not in driver.retained_readings(device)[0]


@pytest.mark.parametrize("interval", [30, 60])
async def test_slow_core_cloud_outage_preserves_optional_history(
    hass, optional_device, monkeypatch, interval
):
    driver, device, _ = optional_device
    epoch = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
    tick = 0
    monkeypatch.setattr(
        "custom_components.dessmonitor.local.drivers.monotonic", lambda: tick
    )
    monkeypatch.setattr(
        "homeassistant.util.dt.utcnow", lambda: epoch + timedelta(seconds=tick)
    )
    hybrid = DessMonitorHybridCoordinator(
        hass,
        MagicMock(close=AsyncMock()),
        300,
        {"local_listen_ip": "127.0.0.1", "local_collector_ip": "127.0.0.1"},
        "slow-core-test",
    )
    local = hybrid.local
    local._driver = driver
    local._identity = CollectorIdentity("TEST-PN", "127.0.0.1", 258)
    local._device_code = 258
    local._devices = {device.serial: device}
    local._polled_serials = {device.serial}
    hybrid._cloud_stale = True
    cloud_stamp = "2026-01-01 01:00:00"
    cloud = {
        "CLOUD-SN": {
            "collector": {"pn": "TEST-PN"},
            "device": {"devcode": 2490, "devaddr": 1},
            "data": [
                {"title": "Timestamp", "val": cloud_stamp},
                {"title": "BMSSoc", "val": 37},
                {"title": "Load percentage", "val": 12},
            ],
        },
    }
    hybrid._cached_cloud_data = cloud
    hybrid.data = cloud
    entities = {e.unique_id: e for e in _build_sensor_entities(hybrid, set())}
    soc = entities["CLOUD-SN_bms_state_of_charge"]
    load = entities["CLOUD-SN_load_percent"]
    freshness = entities["CLOUD-SN_last_reading_received"]
    failures = False
    invalidate = False

    async def send(request, *_):
        assert request[1] == 3
        if failures:
            raise TimeoutError
        words = [0, 0 if invalidate else 1, 0] if request[2:4] == b"\x11\x30" else [0]
        return build_read_holding_response(1, words)

    def publish():
        hybrid._publish_local_update()
        freshness._note_reported_stamp()

    try:
        publish()
        assert (soc.native_value, load.native_value) == (37, 12)
        for tick in (0, interval, 2 * interval):
            assert await driver.poll_optional(
                send, device, now=tick, poll_interval=interval
            )
            local.async_set_updated_data(local._coordinator_data())
            publish()
            assert (soc.native_value, load.native_value) == (0, 0)
            assert soc.extra_state_attributes["reading_source"] == "Local"
        original = (epoch + timedelta(seconds=tick)).isoformat()
        failures = True
        for tick in (3 * interval, 4 * interval, 5 * interval):
            assert not await driver.poll_optional(
                send, device, now=tick, poll_interval=interval
            )
            publish()
            for entity in (soc, load):
                assert entity.native_value == 0
                assert entity.extra_state_attributes["reading_source"] == "Local"
                assert entity.extra_state_attributes["last_updated"] == original

        tick = 6 * interval
        publish()
        assert hybrid.local_overlay_active
        assert any(p["title"] == "PV Power" for p in hybrid.data["CLOUD-SN"]["data"])
        for entity in (soc, load):
            assert entity.native_value == 0
            assert entity.extra_state_attributes["reading_source"] == "Held Local"
            assert entity.extra_state_attributes["last_updated"] == original
        before_disconnect = freshness.native_value
        local._polled_serials.clear()
        local.async_set_update_error(UpdateFailed("disconnected"))
        publish()
        assert not hybrid.local_overlay_active
        assert freshness.native_value == before_disconnect
        assert (soc.native_value, load.native_value) == (0, 0)

        # Repeated refreshes and an older cloud candidate keep measurement age.
        for stamp in (None, epoch.isoformat()):
            candidate = cloud["CLOUD-SN"]["data"][1]
            candidate.pop("sample_timestamp", None)
            if stamp is not None:
                candidate["sample_timestamp"] = stamp
            publish()
            for entity in (soc, load):
                assert entity.native_value == 0
                assert entity.extra_state_attributes["reading_source"] == "Held Local"
                assert entity.extra_state_attributes["last_updated"] == original
        cloud["CLOUD-SN"]["data"][1]["sample_timestamp"] = (
            epoch + timedelta(seconds=3 * interval)
        ).isoformat()
        publish()
        assert soc.native_value == 37
        assert soc.extra_state_attributes["reading_source"] == "Cached Cloud"
        assert load.extra_state_attributes["reading_source"] == "Held Local"

        tick = 7 * interval
        failures = False
        invalidate = True
        assert await driver.poll_optional(
            send, device, now=tick, poll_interval=interval
        )
        local._polled_serials.add(device.serial)
        local.async_set_updated_data(local._coordinator_data())
        publish()
        assert "BMS State of Charge" not in device.metadata["optional_history"]
        assert load.extra_state_attributes["reading_source"] == "Local"
        assert load.native_value == 0
        assert load.extra_state_attributes["last_updated"] == (
            epoch + timedelta(seconds=tick)
        ).isoformat()
        tick = 8 * interval
        invalidate = False
        assert await driver.poll_optional(
            send, device, now=tick, poll_interval=interval
        )
        publish()
        assert soc.native_value == 0
        assert soc.extra_state_attributes["reading_source"] == "Local"
    finally:
        await hybrid.async_shutdown()


@pytest.mark.usefixtures("socket_enabled")
@pytest.mark.parametrize("interval", [2, 5, 10, 30, 60])
@pytest.mark.parametrize("carry_old_reply", [False, True])
async def test_cross_socket_delayed_reply(hass, monkeypatch, interval, carry_old_reply):
    from types import SimpleNamespace

    from custom_components.dessmonitor.local import coordinator
    from custom_components.dessmonitor.local.protocol import (
        FC_FORWARD_TO_DEVICE,
        FC_HEARTBEAT,
        HEADER_SIZE,
        decode_header,
        encode_header,
    )
    from custom_components.dessmonitor.local.server import CollectorServer

    def frame(transaction, payload, function=FC_FORWARD_TO_DEVICE):
        return (
            encode_header(transaction, 258, HEADER_SIZE + len(payload), 1, function)
            + payload
        )

    async def read_frame(reader):
        header = decode_header(await reader.readexactly(HEADER_SIZE))
        return header, await reader.readexactly(header.payload_length)

    async def connect(server):
        reader, writer = await asyncio.open_connection(
            "127.0.0.1", server.listening_port
        )
        header, _ = await read_frame(reader)
        assert header.function_code == FC_HEARTBEAT
        writer.write(frame(header.transaction_id, b"PN123456789012", FC_HEARTBEAT))
        await writer.drain()
        return reader, writer

    ready = asyncio.Queue()

    async def on_ready(identity):
        ready.put_nowait(identity)

    # An integration reload constructs a new CollectorServer, resetting allocation.
    old = CollectorServer(
        "127.0.0.1", 0, "127.0.0.1", heartbeat_interval=3600, on_ready=on_ready
    )
    await old.start()
    old_reader, old_writer = await connect(old)
    await ready.get()
    old._transaction_id = 4910  # Skip the long pre-reload run.
    outstanding = asyncio.create_task(
        old.send_command(b"old request", device_code=258, device_address=1)
    )
    old_header, _ = await read_frame(old_reader)
    assert old_header.transaction_id == 4911
    await old.stop()
    with pytest.raises(ConnectionError):
        await outstanding
    old_writer.close()
    await old_writer.wait_closed()

    local = DessMonitorLocalCoordinator(
        hass,
        {
            "local_listen_ip": "127.0.0.1",
            "local_collector_ip": "127.0.0.1",
            "local_poll_interval": interval,
            "local_device_address": 1,
        },
    )
    server = CollectorServer(
        "127.0.0.1", 0, "127.0.0.1", heartbeat_interval=3600, on_ready=on_ready
    )
    local._server = server
    local._driver = FelicityDriver()  # Limit discovery to the relevant protocol.
    await server.start()
    reader, writer = await connect(server)
    local._identity = identity = await ready.get()
    assert not server.session_facts["answers_late"]
    tick = 0
    epoch = datetime(2026, 1, 1, tzinfo=timezone.utc)
    monkeypatch.setattr(
        "homeassistant.util.dt.utcnow", lambda: epoch + timedelta(seconds=tick)
    )
    attempts = []
    core_cycles = []
    optional = {
        build_read_holding_request(1, 0x1130, 3): [65453, 1, 55],
        build_read_holding_request(1, 0x1120, 1): [9],
    }

    async def answer_frames():
        first = True
        while True:
            header, request = await read_frame(reader)
            assert header.function_code == FC_FORWARD_TO_DEVICE
            if first:
                assert header.transaction_id == 2
                if carry_old_reply:
                    writer.write(frame(old_header.transaction_id, b"STALE"))
                    writer.write(frame(65535, b"UNKNOWN"))
                first = False
            if request in optional:
                attempts.append((tick, request))
                payload = build_read_holding_response(1, optional[request])
            else:
                payload = FRAMES[request.hex(" ")]
            writer.write(frame(header.transaction_id, payload))
            await writer.drain()

    class EndObservation(Exception):
        pass

    async def advance(delay):
        nonlocal tick
        assert delay == interval
        assert local.last_update_success
        assert server.session_facts["requests_in_flight"] == 0
        assert server.session_facts["answers_late"] is carry_old_reply
        core_cycles.append(tick)
        tick += interval
        if tick > 4 * max(30, interval):
            raise EndObservation

    peer = asyncio.create_task(answer_frames())
    peer.add_done_callback(lambda _: writer.close())
    try:
        await local._discover(identity)
        assert next(iter(local._devices.values())).firmware == "1.401"
        # Freeze only coordinator scheduling. Real socket timeouts and heartbeat
        # timers still use the real loop clock.
        loop = asyncio.get_running_loop()
        monkeypatch.setattr(
            coordinator,
            "asyncio",
            SimpleNamespace(
                get_running_loop=lambda: SimpleNamespace(
                    time=lambda: tick, call_later=loop.call_later
                ),
                sleep=advance,
            ),
        )
        monkeypatch.setattr(coordinator, "monotonic", lambda: tick)
        monkeypatch.setattr(
            "custom_components.dessmonitor.local.drivers.monotonic", lambda: tick
        )
        with pytest.raises(EndObservation):
            await local._poll_loop()
        assert len(core_cycles) >= 5
        device = next(iter(local._devices.values()))
        period = ((30 + interval - 1) // interval) * interval
        expected = sorted(
            (tick, request)
            for index, request in enumerate(optional)
            for tick in range(
                (
                    ((15 * index + interval - 1) // interval) * interval
                    if interval < 30
                    else 0
                ),
                4 * max(30, interval) + 1,
                period,
            )
        )
        assert sorted(attempts) == expected
        assert not server.session_facts["confirmed_late"]
        assert device.values["BMS State of Charge"] == 55
        assert device.values["Load Percent"] == 9
        for title, request in zip(("BMS State of Charge", "Load Percent"), optional):
            last = max(tick for tick, sent in expected if sent == request)
            assert (
                device.metadata["sample_timestamps"][title]
                == (epoch + timedelta(seconds=last)).isoformat()
            )
        print(
            f"interval={interval} crossed_reply={carry_old_reply} core_cycles={len(core_cycles)} optional_attempts={len(attempts)}"
        )
    finally:
        local._cancel_optional_expiry()
        peer.cancel()
        result = (await asyncio.gather(peer, return_exceptions=True))[0]
        if isinstance(result, Exception):
            raise result
        writer.close()
        await writer.wait_closed()
        await server.stop()


@pytest.mark.parametrize("facts", [{"confirmed_late": True}, {"requests_in_flight": 1}])
async def test_optional_poll_waits_for_transport_protection(
    hass, optional_device, facts
):
    driver, device, _ = optional_device
    local = DessMonitorLocalCoordinator(
        hass, {"local_listen_ip": "127.0.0.1", "local_collector_ip": "127.0.0.1"}
    )
    local._driver = driver
    local._devices = {device.serial: device}
    local._polled_serials = {device.serial}
    local._server = MagicMock(
        connected=True, session_facts={"connected": True, **facts}
    )
    local._send_command = AsyncMock()
    await local._poll_optional(now=0)
    local._send_command.assert_not_awaited()
    assert "optional_due" not in device.metadata
