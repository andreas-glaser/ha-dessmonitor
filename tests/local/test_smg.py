"""Tests for read-only SMG discovery, decoding, and polling."""

from __future__ import annotations

import pytest

from custom_components.dessmonitor.local.modbus import (
    ModbusError,
    build_read_holding_response,
    crc16_modbus,
)
from custom_components.dessmonitor.local.smg import (
    SMG_TUNNEL_COLLECTOR_ADDRESS,
    SMG_TUNNEL_DEVICE_CODE,
    decode_live_registers,
    discover_smg,
    poll_smg,
)


def _live_registers() -> list[int]:
    """Return a plausible complete 201..234 SMG block."""
    values = [0] * 34

    def set_register(register: int, value: int) -> None:
        values[register - 201] = value & 0xFFFF

    set_register(201, 3)
    set_register(202, 2301)
    set_register(203, 5000)
    set_register(204, -120)
    set_register(210, 2298)
    set_register(211, 52)
    set_register(212, 5001)
    set_register(213, 1180)
    set_register(214, 1230)
    set_register(215, 523)
    set_register(217, -400)
    set_register(219, 3205)
    set_register(220, 43)
    set_register(223, 1380)
    set_register(225, 19)
    set_register(226, 36)
    set_register(227, 41)
    set_register(229, 82)
    set_register(232, -76)
    return values


def _request_fields(payload: bytes) -> tuple[int, int, int, int]:
    """Validate and decode a Modbus read request from the driver."""
    assert len(payload) == 8
    assert int.from_bytes(payload[-2:], "little") == crc16_modbus(payload[:-2])
    return (
        payload[0],
        payload[1],
        int.from_bytes(payload[2:4], "big"),
        int.from_bytes(payload[4:6], "big"),
    )


def _ascii_registers(value: str, count: int) -> list[int]:
    """Encode two ASCII characters per register."""
    raw = value.encode("ascii").ljust(count * 2, b"\x00")[: count * 2]
    return [
        int.from_bytes(raw[index : index + 2], "big") for index in range(0, len(raw), 2)
    ]


def test_live_decoder_uses_canonical_titles_and_scaling() -> None:
    """The SMG profile maps onto existing recorder-stable entity keys."""
    values = decode_live_registers(tuple(_live_registers()))
    assert values["Operating mode"] == "Off-Grid Mode"
    assert values["Grid Voltage"] == 230.1
    assert values["Output Active Power"] == 1180
    assert values["Battery Voltage"] == 52.3
    assert values["Battery Power"] == -400
    assert values["State of Charge"] == 82
    assert values["Battery Current"] == -7.6


def test_live_decoder_rejects_empty_and_implausible_blocks() -> None:
    """Zero-filled and shape-invalid replies cannot create phantom devices."""
    with pytest.raises(ModbusError, match="no usable data"):
        decode_live_registers(tuple([0] * 34))
    invalid = _live_registers()
    invalid[0] = 99
    with pytest.raises(ModbusError, match="operating mode"):
        decode_live_registers(tuple(invalid))


async def test_discovery_and_poll_send_only_function_three_reads() -> None:
    """Discovery identifies the SMG tunnel and every command remains read-only."""
    calls: list[tuple[int, int, int, int, int, int]] = []

    async def send(payload: bytes, device_code: int, collector_address: int) -> bytes:
        slave, function, register, count = _request_fields(payload)
        calls.append((device_code, collector_address, slave, function, register, count))
        if device_code != 1 or collector_address != 0xFF or slave != 1:
            return b""
        if register == 201:
            values = _live_registers()
        elif register == 186:
            values = _ascii_registers("SMG123456789", count)
        elif register == 171:
            values = [0x1E00]
        elif register == 184:
            values = [1]
        elif register == 643:
            values = [6200]
        elif register == 100:
            values = [0, 2]
        elif register == 108:
            values = [0, 4]
        else:
            return b""
        return build_read_holding_response(slave, values)

    devices = await discover_smg(
        send,
        collector_product_number="PN123456789012",
        configured_device_code=2376,
        max_address=2,
    )
    assert len(devices) == 1
    device = devices[0]
    assert device.route.device_code == SMG_TUNNEL_DEVICE_CODE
    assert device.route.collector_address == SMG_TUNNEL_COLLECTOR_ADDRESS
    assert device.serial == "SMG123456789"
    assert "6200W" in device.model

    values = await poll_smg(send, device.route, include_status=True)
    assert values["Fault Code"] == 2
    assert values["Warning Code"] == 4
    assert calls
    assert {call[3] for call in calls} == {3}


async def test_reported_collector_code_258_prefers_standard_smg_tunnel() -> None:
    """Known Eybond SMG heartbeats avoid slow unrelated P17/tunnel probes."""
    routes: list[tuple[int, int]] = []

    async def send(payload: bytes, device_code: int, collector_address: int) -> bytes:
        slave, function, register, count = _request_fields(payload)
        routes.append((device_code, collector_address))
        if device_code != 1 or collector_address != 0xFF or slave != 1:
            return b""
        if register == 201:
            values = _live_registers()
        elif register == 186:
            values = _ascii_registers("SMG123456789", count)
        elif register in (171, 184, 643):
            values = [0]
        else:
            return b""
        return build_read_holding_response(slave, values)

    devices = await discover_smg(
        send,
        collector_product_number="PN123456789012",
        reported_device_code=258,
        max_address=1,
    )

    assert devices
    assert routes[0] == (1, 0xFF)


@pytest.mark.parametrize("address", [5, 247])
async def test_explicit_slave_address_is_preserved_when_polling(address) -> None:
    async def send(payload, _code, collector_address):
        slave, function, register, count = _request_fields(payload)
        assert slave == address
        assert collector_address == 255
        assert function == 3
        values = _live_registers() if register == 201 else [0] * count
        return build_read_holding_response(slave, values)

    (device,) = await discover_smg(
        send, collector_product_number="TEST", device_address=address
    )
    assert device.route.slave_address == address
    assert device.serial == f"TEST-{address}"
    assert (await poll_smg(send, device.route))["Battery Voltage"] == 52.3


def _answering_slave_one(dead_from_slave: int = 2, *, alive: bool = True):
    """A collector that answers slave 1 and whose session dies on the next one.

    This is the sequence in #98's log: register 184, the whole 201..234 live
    block, the serial block and both identity registers all answered at
    slave 1, and the session then dropped while slave 2 was being probed.
    """
    calls: list[tuple[int, int]] = []

    async def send(payload: bytes, device_code: int, collector_address: int) -> bytes:
        slave, _function, register, count = _request_fields(payload)
        calls.append((slave, register))
        if slave >= dead_from_slave or not alive:
            raise ConnectionError("local collector connection closed")
        if device_code != 1 or collector_address != 0xFF:
            return b""
        if register == 201:
            values = _live_registers()
        elif register == 186:
            values = _ascii_registers("SMG123456789", count)
        elif register == 171:
            values = [0x1E00]
        elif register == 184:
            values = [1]
        elif register == 643:
            values = [6200]
        else:
            return b""
        return build_read_holding_response(slave, values)

    return send, calls


async def test_a_session_lost_on_the_next_address_keeps_the_inverter_found() -> None:
    """#98: an OSError mid-sweep carried a finished inverter out with it."""
    send, calls = _answering_slave_one()

    devices = await discover_smg(
        send,
        collector_product_number="PN123456789012",
        configured_device_code=2376,
        max_address=4,
    )

    assert len(devices) == 1
    assert devices[0].serial == "SMG123456789"
    assert devices[0].initial_values["Grid Voltage"] == 230.1
    # The sweep stopped at the address that killed the session rather than
    # walking the rest of the range against a dead connection.
    assert max(slave for slave, _register in calls) == 2


async def test_a_session_lost_before_anything_answered_is_reported_as_itself() -> None:
    """With nothing verified, the lost connection is the finding, not a protocol fault."""
    send, _calls = _answering_slave_one(alive=False)

    with pytest.raises(ConnectionError):
        await discover_smg(
            send,
            collector_product_number="PN123456789012",
            configured_device_code=2376,
            max_address=4,
        )


async def test_an_address_past_a_verified_inverter_is_asked_once() -> None:
    """#98: the retry on a device that is not there cost the session.

    The collector answers address 1 completely and returns an empty reply for
    address 2, which is how a tunnel reports that nothing answered. Asking
    again is what preceded the close in five sessions out of five, so the
    sweep spends one query there and stops.
    """
    calls: list[tuple[int, int]] = []

    async def send(payload: bytes, device_code: int, collector_address: int) -> bytes:
        slave, _function, register, count = _request_fields(payload)
        calls.append((slave, register))
        if slave != 1:
            return b""
        if register == 201:
            values = _live_registers()
        elif register == 186:
            values = _ascii_registers("SMG123456789", count)
        elif register == 171:
            values = [0x1E00]
        elif register == 184:
            values = [1]
        elif register == 643:
            values = [6200]
        else:
            return b""
        return build_read_holding_response(slave, values)

    devices = await discover_smg(
        send,
        collector_product_number="PN123456789012",
        configured_device_code=2376,
        max_address=4,
    )

    assert len(devices) == 1
    assert devices[0].serial == "SMG123456789"
    beyond = [(slave, register) for slave, register in calls if slave > 1]
    assert beyond == [(2, 184)], beyond


async def test_a_second_inverter_is_still_found_without_a_layout_register() -> None:
    """The cheap sweep must not skip legacy firmware's other slaves.

    Some firmware has no register 184 at all, so a silent layout read says
    nothing about whether an inverter is listening. Where the first device
    was verified that way, the live maps are still tried on the next address.
    """
    calls: list[tuple[int, int]] = []

    async def send(payload: bytes, device_code: int, collector_address: int) -> bytes:
        slave, _function, register, count = _request_fields(payload)
        calls.append((slave, register))
        if slave not in (1, 2) or register == 184:
            return b""
        if register == 201:
            values = _live_registers()
        elif register == 186:
            values = _ascii_registers(f"SMG00000000{slave}", count)
        elif register in (171, 643):
            values = [0x1E00]
        else:
            return b""
        return build_read_holding_response(slave, values)

    devices = await discover_smg(
        send,
        collector_product_number="PN123456789012",
        configured_device_code=2376,
        max_address=3,
    )

    assert [device.route.slave_address for device in devices] == [1, 2]
    assert {device.serial for device in devices} == {"SMG000000001", "SMG000000002"}
    assert (2, 201) in calls
