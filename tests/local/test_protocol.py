"""Tests for strict local collector and inverter framing."""

from __future__ import annotations

import struct
from binascii import crc_hqx
from datetime import datetime, timezone

import pytest

from custom_components.dessmonitor.local.protocol import (
    FC_FORWARD_TO_DEVICE,
    HEADER_SIZE,
    MAX_FRAME_SIZE,
    ProtocolError,
    build_forward_request,
    build_heartbeat_request,
    build_p17_poll,
    build_p17_response,
    crc16_xmodem,
    decode_header,
    encode_header,
    parse_p17_response,
    parse_transport_frame,
)


def test_crc16_xmodem_standard_vector() -> None:
    """Use the standard independent CRC-16/XMODEM check value."""
    assert crc16_xmodem(b"123456789") == 0x31C3


def test_transport_frame_round_trip() -> None:
    """Transport headers preserve all request metadata and payload bytes."""
    payload = build_p17_poll("PI")
    frame = build_forward_request(0x1234, payload, 0x0994, 7)

    header, parsed_payload = parse_transport_frame(frame)

    assert header.transaction_id == 0x1234
    assert header.device_code == 0x0994
    assert header.device_address == 7
    assert header.function_code == FC_FORWARD_TO_DEVICE
    assert parsed_payload == payload


@pytest.mark.parametrize("total_length", [HEADER_SIZE - 1, MAX_FRAME_SIZE + 1])
def test_transport_rejects_out_of_bounds_length(total_length: int) -> None:
    """Builders cannot create underflowing or resource-exhausting frames."""
    with pytest.raises(ProtocolError):
        encode_header(1, 1, total_length, 1, 1)


@pytest.mark.parametrize("wire_length", [0, 1])
def test_transport_reads_a_payload_only_length_as_a_bare_header(
    wire_length: int,
) -> None:
    """A length field that omits the address pair still frames one header.

    The collector in #98 answers a forward request with eight header bytes
    and a length field of 0, which read as a six-byte frame is shorter than
    its own header and used to end the session. The drivers already treat an
    empty inverter reply as an ordinary outcome.
    """
    frame = struct.pack(">HHHBB", 7, 0x0994, wire_length, 1, FC_FORWARD_TO_DEVICE)

    header = decode_header(frame)

    assert header.length_field_counts_payload_only is True
    assert header.payload_length == 0
    assert header.total_length == HEADER_SIZE
    assert parse_transport_frame(frame) == (header, b"")


def test_transport_still_rejects_an_oversized_length() -> None:
    """A length a collector could exhaust memory with is refused."""
    frame = struct.pack(">HHHBB", 7, 0x0994, MAX_FRAME_SIZE, 1, FC_FORWARD_TO_DEVICE)
    with pytest.raises(ProtocolError, match="outside the allowed range"):
        decode_header(frame)


def test_a_full_length_field_still_frames_its_payload() -> None:
    """The ordinary convention is unchanged: the pair is counted."""
    header = decode_header(
        struct.pack(">HHHBB", 7, 0x0994, 2, 1, FC_FORWARD_TO_DEVICE)
    )

    assert header.length_field_counts_payload_only is False
    assert header.payload_length == 0


def test_transport_rejects_declared_length_mismatch() -> None:
    """Complete-frame parsing requires the exact declared byte count."""
    frame = encode_header(1, 1, HEADER_SIZE + 2, 1, 1) + b"x"
    with pytest.raises(ProtocolError, match="declares"):
        parse_transport_frame(frame)


def test_decode_header_requires_exact_header() -> None:
    """Trailing or missing bytes cannot be mistaken for header data."""
    with pytest.raises(ProtocolError, match="exactly"):
        decode_header(b"\x00" * (HEADER_SIZE + 1))


def test_heartbeat_uses_utc_fields_and_interval() -> None:
    """Heartbeat payload uses calendar fields rather than a Unix timestamp."""
    now = datetime(2026, 8, 29, 3, 4, 5, tzinfo=timezone.utc)
    header, payload = parse_transport_frame(build_heartbeat_request(9, 30, now))

    assert header.transaction_id == 9
    assert payload == bytes((26, 8, 29, 3, 4, 5, 0, 30))


def test_p17_poll_known_shape() -> None:
    """Read-only commands contain a declared length, CRC, and CR terminator."""
    frame = build_p17_poll("PI")

    assert frame.startswith(b"^P005PI")
    assert frame.endswith(b"\r")
    assert len(frame) == 10


def test_p17_response_round_trip() -> None:
    """A valid response is decoded only after its CRC is checked."""
    parsed = parse_p17_response(build_p17_response("D", "17"))
    assert parsed.response_type == "D"
    assert parsed.data == "17"


@pytest.mark.parametrize("index", [-2, 2, 5])
def test_p17_response_rejects_tampering(index: int) -> None:
    """Changes to CRC, declared length, or payload are rejected."""
    frame = bytearray(build_p17_response("D", "17"))
    frame[index] ^= 1
    with pytest.raises(ProtocolError):
        parse_p17_response(bytes(frame))


def test_p17_response_rejects_trailing_data() -> None:
    """A valid prefix cannot hide unvalidated trailing bytes."""
    frame = build_p17_response("D", "17")
    with pytest.raises(ProtocolError):
        parse_p17_response(frame[:-1] + b"x\r")


@pytest.mark.parametrize(
    ("content", "crc", "escaped_crc"),
    [
        (b"^D01100000083", b"\x65\x0a", b"\x65\x0b"),
        (b"^D01100000158", b"\x95\x0d", b"\x95\x0e"),
        (b"^D02012345,67890,00000", b"\x3e\x28", b"\x3e\x29"),
    ],
)
def test_pi18_replies_may_carry_either_crc_encoding(content, crc, escaped_crc) -> None:
    """Independent vectors cover every reserved byte (#121).

    PI18 firmware exists that escapes the CRC of its replies, so both forms
    are accepted there. P17 always escapes and stays strict.
    """
    data = content[5:].decode()
    for accepted in (crc, escaped_crc):
        frame = content + accepted + b"\r"
        assert parse_p17_response(frame, escape_crc=False).data == data
    assert parse_p17_response(content + escaped_crc + b"\r").data == data
    with pytest.raises(ProtocolError, match="CRC does not match"):
        parse_p17_response(content + crc + b"\r")


@pytest.mark.parametrize("crc", [b"\x65\x0c", b"\x66\x0a", b"\x66\x0b"])
def test_pi18_accepts_no_crc_beyond_the_two_encodings(crc) -> None:
    """Only a reserved byte has a second spelling, and only plus one."""
    with pytest.raises(ProtocolError, match="CRC does not match"):
        parse_p17_response(b"^D01100000083" + crc + b"\r", escape_crc=False)


def test_pi18_rejects_an_incremented_crc_without_a_reserved_byte() -> None:
    """The second encoding is not a general off-by-one tolerance."""
    content = b"^D00518"
    crc = crc_hqx(content, 0).to_bytes(2, "big")
    assert not set(crc) & {0x28, 0x0A, 0x0D}
    altered = bytes((crc[0], crc[1] + 1))
    with pytest.raises(ProtocolError, match="CRC does not match"):
        parse_p17_response(content + altered + b"\r", escape_crc=False)


@pytest.mark.parametrize("index", [-2, 2, 5])
def test_pi18_rejects_corrupted_frames(index) -> None:
    """Raw CRC support must retain validation of length, content and checksum."""
    frame = bytearray(b"^D01100000083\x65\x0a\r")
    # Not bit 0: 0x0a with it flipped is 0x0b, the escaped form of this CRC.
    frame[index] ^= 2
    with pytest.raises(ProtocolError):
        parse_p17_response(bytes(frame), escape_crc=False)


@pytest.mark.parametrize("length", [b"+05", b" 05", b"0_5"])
def test_pi18_rejects_non_decimal_length_fields(length) -> None:
    """A correct CRC does not make signs, spaces or separators valid wire lengths."""
    content = b"^D" + length + b"18"
    frame = content + crc_hqx(content, 0).to_bytes(2, "big") + b"\r"
    with pytest.raises(ProtocolError, match="invalid P17 length field"):
        parse_p17_response(frame, escape_crc=False)
