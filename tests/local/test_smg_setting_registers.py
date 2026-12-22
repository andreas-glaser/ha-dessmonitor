"""The SMG priority registers, read for the diagnostics download (#120)."""

from __future__ import annotations

import pytest
from homeassistant.core import HomeAssistant

from custom_components.dessmonitor.local.modbus import build_read_holding_response
from custom_components.dessmonitor.local.smg import (
    PROTOCOL4_REGISTER_MAP,
    SmgRoute,
    read_setting_registers,
)
from tests.local.test_coordinator import SimulatedSmgCollector, _wait_until
from tests.local.test_local_control import _coordinator

SERIAL = "SMG123456789"
REGISTERS = {301, 331}


class PriorityCollector(SimulatedSmgCollector):
    """An SMG inverter whose priority registers can be set or silenced."""

    def __init__(self, port: int, priorities: dict[int, int]) -> None:
        super().__init__(port)
        self.priorities = priorities

    def _response(self, slave, function, register, count) -> bytes:
        if register in REGISTERS:
            assert function == 3 and count == 1
            if register not in self.priorities:
                return b""
            return build_read_holding_response(slave, [self.priorities[register]])
        return super()._response(slave, function, register, count)

    def reads(self) -> int:
        return sum(1 for request in self.requests if request[2] in REGISTERS)

    def polls(self) -> int:
        return sum(1 for request in self.requests if request[2] == 201)


@pytest.fixture(autouse=True)
def _read_on_every_poll(monkeypatch) -> None:
    monkeypatch.setattr(
        "custom_components.dessmonitor.local.coordinator.LOCAL_SETTINGS_REFRESH_CYCLES",
        1,
    )


async def _start(hass: HomeAssistant, priorities, *, control: bool = True):
    coordinator = _coordinator(hass, control=control)
    coordinator._poll_interval = 0.02
    await coordinator.async_setup()
    collector = PriorityCollector(coordinator._server.listening_port, priorities)
    await collector.start()
    await _wait_until(lambda: bool(coordinator.data))
    return coordinator, collector


def _recorded(coordinator) -> dict:
    return coordinator.diagnostics()["devices"][SERIAL].get("setting_registers", {})


@pytest.mark.usefixtures("socket_enabled")
async def test_a_changed_priority_is_recorded_with_its_time(
    hass: HomeAssistant,
) -> None:
    coordinator, collector = await _start(hass, {301: 1, 331: 2})
    try:
        await _wait_until(lambda: bool(_recorded(coordinator)))
        assert _recorded(coordinator) == {
            "values": {"301": 1, "331": 2},
            "changes": [],
        }

        collector.priorities[301] = 3
        await _wait_until(lambda: bool(_recorded(coordinator)["changes"]))

        (change,) = _recorded(coordinator)["changes"]
        assert change.pop("at").endswith("+00:00")
        assert change == {"register": 301, "from": 1, "to": 3}
        assert _recorded(coordinator)["values"] == {"301": 3, "331": 2}
    finally:
        await collector.stop()
        await coordinator.async_shutdown()


@pytest.mark.usefixtures("socket_enabled")
async def test_the_registers_are_not_read_without_local_control(
    hass: HomeAssistant,
) -> None:
    coordinator, collector = await _start(hass, {301: 1, 331: 2}, control=False)
    try:
        polls = collector.polls()
        await _wait_until(lambda: collector.polls() >= polls + 3)
        assert collector.reads() == 0
        assert _recorded(coordinator) == {}
    finally:
        await collector.stop()
        await coordinator.async_shutdown()


@pytest.mark.usefixtures("socket_enabled")
async def test_silent_registers_are_given_up_on_and_telemetry_continues(
    hass: HomeAssistant,
) -> None:
    coordinator, collector = await _start(hass, {})
    try:
        await _wait_until(lambda: collector.reads() == 6)
        polls = collector.polls()
        await _wait_until(lambda: collector.polls() >= polls + 3)
        assert collector.reads() == 6
        assert coordinator.last_update_success is True
        assert _recorded(coordinator)["values"] == {"301": None, "331": None}
    finally:
        await collector.stop()
        await coordinator.async_shutdown()


async def test_another_register_map_is_never_asked() -> None:
    async def send(*_args) -> bytes:
        raise AssertionError("no request expected")

    route = SmgRoute(1, 0xFF, 1, 4, PROTOCOL4_REGISTER_MAP)
    assert await read_setting_registers(send, route) == {}
