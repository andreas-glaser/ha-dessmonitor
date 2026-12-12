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
        changed = await driver.poll_optional(send, device, cycle=cycle, allow_read=True)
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
async def test_disconnected_or_unknown_battery_withdraws_soc(optional_device, word):
    driver, device, core_send = optional_device
    optional_send = AsyncMock(
        return_value=build_read_holding_response(1, [65453, 1, 87])
    )
    assert await driver.poll_optional(optional_send, device, cycle=1, allow_read=True)

    async def send(request, *route):
        if request == build_read_holding_request(1, 0x1104, 1):
            return build_read_holding_response(1, [word])
        return await core_send(request, *route)

    device.values = await driver.poll(send, device, cycle=7)
    assert "BMS State of Charge" not in device.values
    assert not await driver.poll_optional(
        optional_send, device, cycle=7, allow_read=True
    )
    optional_send.assert_awaited_once()


async def test_unverified_firmware_never_reads_optional_registers(optional_device):
    driver, device, _ = optional_device
    device.firmware = "1.400"
    send = AsyncMock()
    for cycle in (1, 4):
        assert not await driver.poll_optional(
            send, device, cycle=cycle, allow_read=True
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
async def test_optional_failure_withdraws_only_optional_reading(
    optional_device, response
):
    driver, device, _ = optional_device
    send = AsyncMock(return_value=build_read_holding_response(1, [9]))
    assert await driver.poll_optional(send, device, cycle=4, allow_read=True)
    old = device.values.copy()
    if isinstance(response, Exception):
        send.side_effect = response
    else:
        send.return_value = response
    assert await driver.poll_optional(send, device, cycle=10, allow_read=True)
    assert device.values == {
        key: value for key, value in old.items() if key != "Load Percent"
    }
    assert "Load Percent" not in device.metadata["sample_timestamps"]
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
    coordinator._poll_interval = 0
    coordinator._server = MagicMock(connected=True, session_facts={"connected": True})
    core_points = {}

    async def send(request, *, device_code, device_address):
        if request == build_read_holding_request(1, 0x1130, 3):
            points = coordinator.data[device.serial]["data"]
            assert any(p["title"] == "PV Power" and p["val"] == 782 for p in points)
            core_points.update({p["title"]: p for p in points})
            coordinator._server.connected = False
            if timeout:
                raise TimeoutError
            return build_read_holding_response(1, [65453, 1, 87])
        return await core_send(request, device_code, device_address)

    coordinator._server.send_command = AsyncMock(side_effect=send)
    await coordinator._poll_loop()
    assert coordinator.last_update_success
    assert coordinator._server.send_command.await_count == 10
    points = {p["title"]: p for p in coordinator.data[device.serial]["data"]}
    assert points["PV Power"] == core_points["PV Power"]
    assert points["Timestamp"] == core_points["Timestamp"]
    if timeout:
        assert "BMS State of Charge" not in points
    else:
        assert points["BMS State of Charge"]["val"] == 87
        assert points["BMS State of Charge"]["sample_timestamp"] == (
            device.metadata["sample_timestamps"]["BMS State of Charge"]
        )
