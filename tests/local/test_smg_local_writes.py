"""Writing the SMG output and charging priority registers (#120)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from homeassistant.core import HomeAssistant

from custom_components.dessmonitor.const import LOCAL_SETTINGS_REFRESH_CYCLES
from custom_components.dessmonitor.local.drivers import LocalDevice
from custom_components.dessmonitor.local.modbus import (
    build_read_holding_response,
    crc16_modbus,
)
from custom_components.dessmonitor.local.protocol import ProtocolError
from custom_components.dessmonitor.local.settings import SettingNotWritable
from custom_components.dessmonitor.local.smg_settings import REGISTERS, SETTINGS
from custom_components.dessmonitor.local.writer import (
    SettingsSnapshot,
    SmgSettingsBackend,
)
from tests.local.test_coordinator import SimulatedSmgCollector, _wait_until
from tests.local.test_hybrid_setting_readback import (
    CLOUD_SERIAL,
    LOCAL_SERIAL,
    _cloud,
    _hybrid,
    _wire_local,
)
from tests.local.test_local_control import _coordinator

SERIAL = "SMG123456789"
OUTPUT = "output_source_priority"
CHARGER = "charger_source_priority"
EVIDENCE = Path(__file__).parents[2] / "docs/evidence/devcodes"


@pytest.fixture(autouse=True)
def _no_settling_delay(monkeypatch) -> None:
    monkeypatch.setattr("custom_components.dessmonitor.local.writer._SETTLE_SECONDS", 0)


class PriorityCollector(SimulatedSmgCollector):
    """An SMG inverter whose priority registers can be read and written."""

    def __init__(self, port: int, priorities: dict[int, int]) -> None:
        super().__init__(port)
        self.priorities = priorities
        self.writes: list[tuple[int, int]] = []
        self.refusal: int | None = None
        self.apply = True

    def _response(self, slave, function, register, count) -> bytes:
        if register not in REGISTERS:
            return super()._response(slave, function, register, count)
        assert function == 3 and count == 1
        if register not in self.priorities:
            return b""
        return build_read_holding_response(slave, [self.priorities[register]])

    def _write_response(self, payload: bytes) -> bytes:
        assert len(payload) == 11 and payload[4:7] == b"\x00\x01\x02"
        register = int.from_bytes(payload[2:4], "big")
        value = int.from_bytes(payload[7:9], "big")
        self.writes.append((register, value))
        if self.refusal is not None:
            body = bytes((payload[0], 0x90, self.refusal))
        else:
            if self.apply:
                self.priorities[register] = value
            body = payload[:6]
        return body + crc16_modbus(body).to_bytes(2, "little")

    def setting_requests(self) -> int:
        return sum(1 for request in self.requests if request[2] in REGISTERS)

    def polls(self) -> int:
        return sum(1 for request in self.requests if request[2] == 201)


@pytest.fixture
async def started(hass: HomeAssistant, socket_enabled):
    """Start a coordinator and its collector, and stop both afterwards."""
    running = []

    async def start(priorities, *, control: bool = True):
        coordinator = _coordinator(hass, control=control)
        coordinator._poll_interval = 0.02
        await coordinator.async_setup()
        collector = PriorityCollector(coordinator._server.listening_port, priorities)
        running.append((coordinator, collector))
        await collector.start()
        await _wait_until(lambda: bool(coordinator.data))
        return coordinator, collector

    yield start
    for coordinator, collector in running:
        await collector.stop()
        await coordinator.async_shutdown()


async def test_a_write_reaches_the_register_and_is_read_back(started) -> None:
    coordinator, collector = await started({301: 0, 331: 1})

    result = await coordinator.async_set_control_value(SERIAL, OUTPUT, "3")
    await coordinator.async_set_control_value(SERIAL, CHARGER, "2")

    assert result.verified is True
    assert collector.writes == [(301, 3), (331, 2)]
    assert coordinator.settings_snapshot(SERIAL).values == {OUTPUT: "3", CHARGER: "2"}


async def test_a_refused_write_names_the_reason_and_is_not_repeated(started) -> None:
    coordinator, collector = await started({301: 0, 331: 1})
    collector.refusal = 7

    with pytest.raises(SettingNotWritable, match="current working mode"):
        await coordinator.async_set_control_value(SERIAL, OUTPUT, "2")

    assert collector.writes == [(301, 2)]
    assert coordinator.settings_snapshot(SERIAL).values[OUTPUT] == "0"


async def test_an_acknowledged_write_that_changed_nothing_is_a_failure(started) -> None:
    coordinator, collector = await started({301: 0, 331: 1})
    collector.apply = False

    with pytest.raises(SettingNotWritable, match="still reports '0'"):
        await coordinator.async_set_control_value(SERIAL, OUTPUT, "2")


@pytest.mark.parametrize(
    ("key", "value"), [(OUTPUT, "5"), (CHARGER, "4"), ("battery_bulk_voltage", "57")]
)
async def test_nothing_undeclared_is_ever_written(started, key, value) -> None:
    coordinator, collector = await started({301: 0, 331: 1})

    with pytest.raises(SettingNotWritable):
        await coordinator.async_set_control_value(SERIAL, key, value)

    assert collector.writes == []


async def test_a_local_only_entry_offers_no_control(started) -> None:
    """Without the cloud's list, nothing says which modes this inverter has."""
    coordinator, _collector = await started({301: 0, 331: 1})

    assert coordinator.settings_snapshot(SERIAL) is not None
    controls, _ = await coordinator.async_get_controls_with_values("", 2376, 1, SERIAL)
    assert controls == {}


async def test_diagnostics_name_the_model_and_not_the_unit(started) -> None:
    """A tested model has to be recognisable without a cloud devcode (#127)."""
    coordinator, _collector = await started({301: 0, 331: 1})
    (device,) = coordinator._devices.values()
    device.metadata["ID"] = SERIAL

    (facts,) = coordinator.diagnostics()["devices"].values()

    assert facts["model_facts"] == {
        "layout_code": 1,
        "register_map": "legacy",
        "model_code": 0x1E00,
        "rated_power": 6200,
    }
    assert SERIAL not in str(facts)


async def test_without_local_control_the_registers_are_left_alone(started) -> None:
    coordinator, collector = await started({301: 0, 331: 1}, control=False)
    polls = collector.polls()
    await _wait_until(
        lambda: collector.polls() >= polls + LOCAL_SETTINGS_REFRESH_CYCLES + 1
    )
    assert collector.setting_requests() == 0

    with pytest.raises(SettingNotWritable):
        await coordinator.async_set_control_value(SERIAL, OUTPUT, "2")
    assert collector.writes == []


async def test_silent_registers_do_not_hold_up_telemetry(started) -> None:
    coordinator, collector = await started({})
    await _wait_until(lambda: collector.setting_requests() == 3)
    polls = collector.polls()
    await _wait_until(lambda: collector.polls() >= polls + 5)

    assert collector.setting_requests() == 3
    assert coordinator.last_update_success is True
    assert coordinator.settings_error(SERIAL)


@pytest.mark.parametrize(
    ("register_map", "supported"),
    [("legacy", True), ("", True), ("protocol3", False), ("protocol4", False)],
)
def test_only_the_legacy_register_map_is_supported(register_map, supported) -> None:
    device = LocalDevice(
        driver_key="smg_modbus",
        transport_device_code=1,
        collector_address=0xFF,
        device_address=1,
        entity_device_code=2376,
        serial=SERIAL,
        model="",
        firmware="",
        metadata={"layout_code": 0, "register_map": register_map},
        values={},
    )
    assert SmgSettingsBackend().supports(device) is supported


async def test_the_backend_refuses_a_register_outside_its_table() -> None:
    async def send(*_args) -> bytes:
        raise AssertionError("no request expected")

    device = LocalDevice(
        driver_key="smg_modbus",
        transport_device_code=1,
        collector_address=0xFF,
        device_address=1,
        entity_device_code=2376,
        serial=SERIAL,
        model="",
        firmware="",
        metadata={},
        values={},
    )
    with pytest.raises(ProtocolError, match="not a declared setting"):
        await SmgSettingsBackend()._write(send, device, "320=2200")


def _evidence_controls(filename: str, *ids: str) -> dict[str, dict]:
    """Return the cloud controls a committed download offers, by name."""
    found: dict[str, dict] = {}

    def walk(node) -> None:
        if isinstance(node, dict):
            if node.get("id") in ids and node.get("options"):
                options = node["options"]
                if isinstance(options, list):
                    options = dict(option.split(": ", 1) for option in options)
                found[node["name"]] = {
                    "id": node["id"],
                    "type": "options",
                    "options": options,
                }
            for child in node.values():
                walk(child)
        elif isinstance(node, list):
            for child in node:
                walk(child)

    walk(json.loads((EVIDENCE / filename).read_text()))
    assert len(found) == len(ids)
    return found


PROFILES = [
    (2376, "analysis_2376.json", "bse_eybond_ctrl_49", "bat_eybond_ctrl_75"),
    (6514, "analysis_6514_anenji_4200.json", "bse_eybond_read_55", "bat_eybond_read_74"),
]


def _smg_entry(hass: HomeAssistant, devcode: int, controls, **values: str):
    coordinator = _hybrid(hass, controls=controls)
    cloud = _cloud()
    cloud[CLOUD_SERIAL]["device"]["devcode"] = devcode
    coordinator.async_set_updated_data(cloud)
    _wire_local(
        coordinator,
        SettingsSnapshot(SETTINGS, {OUTPUT: "2", CHARGER: "3"} | values, {}, ()),
    )
    return coordinator


@pytest.mark.parametrize(("devcode", "filename", "output", "charger"), PROFILES)
async def test_every_mode_the_cloud_offers_is_written_and_shown_locally(
    hass: HomeAssistant, devcode, filename, output, charger
) -> None:
    controls = _evidence_controls(filename, output, charger)
    for config in controls.values():
        key = OUTPUT if config["id"] == output else CHARGER
        for code, label in config["options"].items():
            coordinator = _smg_entry(hass, devcode, controls, **{key: code})
            route = coordinator._local_control_route(CLOUD_SERIAL, config["id"], code)
            assert route is not None and route[1:] == (LOCAL_SERIAL, key, code)
            assert coordinator.control_readback(CLOUD_SERIAL, config["id"]) == label


async def test_a_devcode_without_a_declaration_stays_on_the_cloud(
    hass: HomeAssistant,
) -> None:
    """A matching name and label are not enough for these two settings."""
    controls = {
        "Charger Source Priority": {
            "id": "undeclared",
            "type": "options",
            "options": {"0": "Utility first", "1": "Solar first"},
        }
    }
    coordinator = _smg_entry(hass, 9999, controls)

    assert (
        coordinator._local_control_route(CLOUD_SERIAL, "undeclared", "1") is None
    )
