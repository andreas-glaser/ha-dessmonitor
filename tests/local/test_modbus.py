"""Tests for the strict Modbus RTU boundary."""

from __future__ import annotations

import pytest

from custom_components.dessmonitor.local.modbus import (
    ModbusError,
    build_read_holding_request,
    build_read_holding_response,
    build_write_register_request,
    crc16_modbus,
    parse_read_holding_response,
    parse_write_register_response,
    to_signed_16,
)


def test_published_smg_read_vectors() -> None:
    """Build and parse the example frames in the SMG protocol document."""
    request = build_read_holding_request(1, 202, 3)
    assert request.hex(" ") == "01 03 00 ca 00 03 25 f5"

    registers = parse_read_holding_response(
        bytes.fromhex("01 03 06 08 fc 13 88 04 b0 f7 f3"),
        slave_address=1,
        register_count=3,
    )
    # The prose says 220.0 V, but the document's actual 0x08FC wire value is
    # 2300. The parser must follow the frame bytes, not silently "fix" them.
    assert registers == (2300, 5000, 1200)


def test_response_builder_round_trip_and_signed_conversion() -> None:
    """Simulator frames use the same validator as physical responses."""
    frame = build_read_holding_response(7, [0, 0x7FFF, 0xFFFF, 0x8000])
    assert parse_read_holding_response(
        frame, slave_address=7, register_count=4
    ) == (0, 0x7FFF, 0xFFFF, 0x8000)
    assert to_signed_16(0xFFFF) == -1
    assert to_signed_16(0x8000) == -32768


@pytest.mark.parametrize(
    "mutation, message",
    (
        (lambda frame: frame[:-1] + bytes((frame[-1] ^ 1,)), "CRC"),
        (lambda frame: bytes((2,)) + frame[1:], "slave address"),
        (lambda frame: frame[:2] + bytes((frame[2] - 2,)) + frame[3:], "byte count"),
    ),
)
def test_malformed_responses_fail_closed(mutation, message: str) -> None:
    """CRC, identity, and exact length metadata are all authoritative."""
    valid = build_read_holding_response(1, [10, 20])
    invalid = mutation(valid)
    # Recompute CRC when testing metadata rather than CRC itself.
    if message != "CRC":
        invalid = invalid[:-2] + crc16_modbus(invalid[:-2]).to_bytes(2, "little")
    with pytest.raises(ModbusError, match=message):
        parse_read_holding_response(invalid, slave_address=1, register_count=2)


def test_read_request_bounds_are_enforced() -> None:
    """The local API cannot construct oversized or wrapping requests."""
    with pytest.raises(ModbusError):
        build_read_holding_request(1, 0, 0)
    with pytest.raises(ModbusError):
        build_read_holding_request(1, 0, 126)
    with pytest.raises(ModbusError):
        build_read_holding_request(1, 0xFFFF, 2)


def _frame(text: str) -> bytes:
    body = bytes.fromhex(text)
    return body + crc16_modbus(body).to_bytes(2, "little")


def test_a_register_write_follows_the_documented_frame() -> None:
    """The document's example reply is used byte for byte.

    Its example request leaves out the byte count that its own frame table
    requires, so the request is held to the table.
    """
    assert build_write_register_request(1, 320, 2200) == _frame(
        "01 10 01 40 00 01 02 08 98"
    )
    parse_write_register_response(
        bytes.fromhex("01 10 01 40 00 01 01 e1"), slave_address=1, register=320
    )


@pytest.mark.parametrize(
    ("frame", "message"),
    [
        (_frame("01 90 01"), "read-only"),
        (_frame("01 90 03"), "outside the accepted range"),
        (_frame("01 90 07"), "current working mode"),
        (_frame("01 90 0b"), "exception code 11"),
        (_frame("02 10 01 2d 00 01"), "slave address"),
        (_frame("01 10 01 4b 00 01"), "something else"),
        (_frame("01 10 01 2d 00 02"), "something else"),
        (_frame("01 03 02 00 01"), "something else"),
        (_frame("01 10 01 2d 00 01")[:-1] + b"\x00", "CRC"),
        (b"\x01\x10", "too short"),
    ],
)
def test_only_the_exact_acknowledgement_passes(frame: bytes, message: str) -> None:
    with pytest.raises(ModbusError, match=message):
        parse_write_register_response(frame, slave_address=1, register=301)


@pytest.mark.parametrize("value", [-1, 0x10000, True])
def test_a_register_write_refuses_a_value_that_does_not_fit(value) -> None:
    with pytest.raises(ModbusError):
        build_write_register_request(1, 301, value)


@pytest.mark.parametrize(
    ("code", "reason"),
    [(1, "write_refused"), (3, "write_refused"), (7, "write_refused")]
    + [(5, "modbus_exception"), (6, "modbus_exception")],
)
def test_only_a_documented_code_means_the_write_was_dropped(code, reason) -> None:
    """Code 5 is "accepted, still processing", so the read-back must wait."""
    body = bytes((1, 0x90, code))
    frame = body + crc16_modbus(body).to_bytes(2, "little")

    with pytest.raises(ModbusError) as error:
        parse_write_register_response(frame, slave_address=1, register=301)

    assert error.value.reason == reason
