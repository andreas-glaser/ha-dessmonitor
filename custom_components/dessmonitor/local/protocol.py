"""Strict Eybond transport and P17/PI18 framing helpers.

The collector transport is an eight-byte, big-endian header followed by a
bounded payload. P17 payloads carry their own length and CRC. Parsing is kept
independent of Home Assistant so malformed-device and recovery paths can be
tested without a running instance.
"""

from __future__ import annotations

import re
import struct
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime, timezone

HEADER_SIZE = 8
WIRE_LENGTH_OFFSET = 6
MAX_FRAME_SIZE = 4096
# The address and function-code pair the length field is meant to include.
MIN_WIRE_LENGTH = HEADER_SIZE - WIRE_LENGTH_OFFSET

FC_HEARTBEAT = 1
FC_FORWARD_TO_DEVICE = 4

P17_DEFAULT_DEVCODE = 0x0994
_CRC_STUFF_BYTES = frozenset((0x28, 0x0A, 0x0D))


class ProtocolError(ValueError):
    """Raised when a collector or inverter frame is malformed."""

    def __init__(
        self,
        message: str,
        *,
        reason: str = "invalid_response",
        details: dict[str, int] | None = None,
    ) -> None:
        super().__init__(message)
        self.reason = reason
        self.details = details or {}


@dataclass(frozen=True, slots=True)
class EybondHeader:
    """Decoded Eybond transport header."""

    transaction_id: int
    device_code: int
    wire_length: int
    device_address: int
    function_code: int

    @property
    def total_length(self) -> int:
        """Return the complete transport frame length.

        Some collector firmware reports a length of 0 for a reply the inverter
        gave nothing for, where others report 2. Read literally that frame is
        shorter than its own header, so it is read as the header by itself
        (#98). Undeclared bytes can follow it on the wire, which is why the
        server looks for the next header instead of assuming where it starts
        (#124).
        """
        return max(self.wire_length, MIN_WIRE_LENGTH) + WIRE_LENGTH_OFFSET

    @property
    def payload_length(self) -> int:
        """Return the number of bytes after the transport header."""
        return self.total_length - HEADER_SIZE

    @property
    def length_field_counts_payload_only(self) -> bool:
        """Return whether the length field omitted the address pair."""
        return self.wire_length < MIN_WIRE_LENGTH


@dataclass(frozen=True, slots=True)
class P17Response:
    """Validated inverter response."""

    response_type: str
    data: str


# How much of one inverter payload ``describe_payload`` shows. A PI30 status
# reply is about 110 bytes and an SMG register block about 70, so the whole of
# a normal reply fits; the cap is there so a desynchronised stream cannot put
# four kilobytes on one log line.
_DESCRIBED_PAYLOAD_BYTES = 192


def describe_payload(payload: bytes) -> str:
    """Render one inverter payload for a log line, as hex and as text.

    Both renderings, because this tunnel carries two kinds of traffic: PI30
    and P17 commands are ASCII with a binary checksum on the end, and SMG is
    Modbus, where every byte is a number. Reading a frame in the wrong one of
    those is how an hour goes missing.

    The reporter in #98 asked for this after four rounds of diagnosis in which
    every answer came from counting bytes rather than reading them - the
    firmware that counts its length field over the payload alone was found
    that way, and the question still open on that collector is what a
    *non-empty* reply from it looks like, which no log has ever shown.

    It is debug-level and off by default. A payload carries no credential:
    the vendor cloud's own account details never enter this tunnel. It can
    carry the inverter's serial number, which is why the support guide asks
    for a download rather than a log.
    """
    shown = payload[:_DESCRIBED_PAYLOAD_BYTES]
    text = "".join(chr(byte) if 0x20 <= byte <= 0x7E else "." for byte in shown)
    suffix = "..." if len(payload) > len(shown) else ""
    return f"{shown.hex(' ')}{suffix} | {text}{suffix}"


def crc16_xmodem(data: bytes, initial: int = 0) -> int:
    """Calculate CRC-16/XMODEM without a lookup table."""
    crc = initial & 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else crc << 1
    return crc & 0xFFFF


def _validate_uint(value: int, bits: int, name: str) -> None:
    """Validate an unsigned integer field."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise ProtocolError(f"{name} must be an integer")
    if not 0 <= value < 1 << bits:
        raise ProtocolError(f"{name} is outside the {bits}-bit range")


def encode_header(
    transaction_id: int,
    device_code: int,
    total_length: int,
    device_address: int,
    function_code: int,
) -> bytes:
    """Encode a validated Eybond transport header."""
    _validate_uint(transaction_id, 16, "transaction_id")
    _validate_uint(device_code, 16, "device_code")
    _validate_uint(device_address, 8, "device_address")
    _validate_uint(function_code, 8, "function_code")
    if not HEADER_SIZE <= total_length <= MAX_FRAME_SIZE:
        raise ProtocolError(
            f"total_length must be between {HEADER_SIZE} and {MAX_FRAME_SIZE}"
        )
    return struct.pack(
        ">HHHBB",
        transaction_id,
        device_code,
        total_length - WIRE_LENGTH_OFFSET,
        device_address,
        function_code,
    )


def decode_header(data: bytes) -> EybondHeader:
    """Decode and validate one complete Eybond header."""
    if len(data) != HEADER_SIZE:
        raise ProtocolError(f"header must be exactly {HEADER_SIZE} bytes")

    transaction_id, device_code, wire_length, device_address, function_code = (
        struct.unpack(">HHHBB", data)
    )
    header = EybondHeader(
        transaction_id,
        device_code,
        wire_length,
        device_address,
        function_code,
    )
    if header.total_length > MAX_FRAME_SIZE:
        raise ProtocolError(
            f"transport frame length {header.total_length} is outside the allowed range"
        )
    return header


def parse_transport_frame(data: bytes) -> tuple[EybondHeader, bytes]:
    """Validate a complete transport frame and return its payload."""
    if len(data) < HEADER_SIZE:
        raise ProtocolError("transport frame is shorter than its header")
    header = decode_header(data[:HEADER_SIZE])
    if len(data) != header.total_length:
        raise ProtocolError(
            f"transport frame declares {header.total_length} bytes, received {len(data)}"
        )
    return header, data[HEADER_SIZE:]


def find_frame_start(
    data: bytes, transaction_ids: Collection[int], product_number: str
) -> int | None:
    """Return where the next recognisable collector frame starts, if it is here.

    Only a frame this side can vouch for counts: a reply to a request it sent,
    or a heartbeat carrying the product number the session identified with.
    """
    product = product_number.encode("ascii")
    for offset in range(len(data) - HEADER_SIZE + 1):
        body = offset + HEADER_SIZE
        try:
            header = decode_header(data[offset:body])
        except ProtocolError:
            continue
        if header.function_code == FC_FORWARD_TO_DEVICE:
            if header.transaction_id in transaction_ids:
                return offset
        elif header.function_code == FC_HEARTBEAT and product:
            if header.payload_length >= len(product) and data.startswith(product, body):
                return offset
    return None


def build_heartbeat_request(
    transaction_id: int, interval: int, now: datetime | None = None
) -> bytes:
    """Build a collector heartbeat request using UTC calendar fields."""
    if not 1 <= interval <= 0xFFFF:
        raise ProtocolError("heartbeat interval must be between 1 and 65535 seconds")
    timestamp = now or datetime.now(timezone.utc)
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)
    timestamp = timestamp.astimezone(timezone.utc)
    payload = bytes(
        (
            (timestamp.year - 2000) & 0xFF,
            timestamp.month,
            timestamp.day,
            timestamp.hour,
            timestamp.minute,
            timestamp.second,
        )
    ) + struct.pack(">H", interval)
    return (
        encode_header(transaction_id, 0, HEADER_SIZE + len(payload), 1, FC_HEARTBEAT)
        + payload
    )


def parse_heartbeat_response(payload: bytes) -> str:
    """Decode and validate the collector product number."""
    if not 1 <= len(payload) <= 64:
        raise ProtocolError("collector identifier has an invalid length")
    raw = payload.rstrip(b"\x00 ")
    try:
        identifier = raw.decode("ascii")
    except UnicodeDecodeError as err:
        raise ProtocolError("collector identifier is not ASCII") from err
    if not identifier or any(
        ord(char) < 0x20 or ord(char) > 0x7E for char in identifier
    ):
        raise ProtocolError("collector identifier contains invalid characters")
    return identifier


def build_forward_request(
    transaction_id: int,
    payload: bytes,
    device_code: int,
    device_address: int,
) -> bytes:
    """Wrap an inverter command in an Eybond forward-to-device frame."""
    total_length = HEADER_SIZE + len(payload)
    return (
        encode_header(
            transaction_id,
            device_code,
            total_length,
            device_address,
            FC_FORWARD_TO_DEVICE,
        )
        + payload
    )


def _encode_crc(content: bytes, *, escape_crc: bool = True) -> bytes:
    """Return escaped P17 or raw PI18 CRC bytes for content."""
    crc = crc16_xmodem(content)
    encoded = ((crc >> 8) & 0xFF, crc & 0xFF)
    if not escape_crc:
        return bytes(encoded)
    return bytes(byte + 1 if byte in _CRC_STUFF_BYTES else byte for byte in encoded)


def _crc_matches(content: bytes, received: bytes, *, escape_crc: bool) -> bool:
    """Check a reply's CRC in the encodings its protocol is known to use.

    PI18 is specified with a raw CRC, but firmware exists that escapes it as
    P17 does (#121), so a PI18 reply may carry either. P17 stays strict.
    """
    if received == _encode_crc(content, escape_crc=True):
        return True
    return not escape_crc and received == _encode_crc(content, escape_crc=False)


def _ascii_command(command: str) -> bytes:
    """Validate and encode a bounded inverter command."""
    if not 1 <= len(command) <= 64:
        raise ProtocolError("P17 command must contain between 1 and 64 characters")
    try:
        encoded = command.encode("ascii")
    except UnicodeEncodeError as err:
        raise ProtocolError("P17 commands must be ASCII") from err
    if any(byte < 0x21 or byte > 0x7E for byte in encoded):
        raise ProtocolError("P17 command contains unsupported characters")
    return encoded


def build_p17_poll(command: str, *, escape_crc: bool = True) -> bytes:
    """Build a read-only poll with the identified protocol's CRC encoding."""
    encoded = _ascii_command(command)
    content = b"^P" + f"{3 + len(encoded):03d}".encode("ascii") + encoded
    return content + _encode_crc(content, escape_crc=escape_crc) + b"\r"


def build_pi30_probe(command: str) -> bytes:
    """Frame any PI30 inquiry, for the maintainer probe tool only.

    ``build_pi30_poll`` keeps a closed list because the integration polls a
    fixed set and an arbitrary command must not reach an inverter through it.
    That list is also why a question like "does your inverter answer QED, or
    QPIGS2, or the Axpert MAX totals?" could not be asked of a reporter at
    all, and both #100 and #102 stalled on exactly that: the readings a
    reporter is missing come from a command nobody here can confirm, on
    hardware no maintainer has.

    So the framing is available separately, under a name that says what it is
    for. ``tools/cli/dessmonitor_cli.py local-probe --try-command`` is the one
    caller; nothing in the integration calls this, and
    ``tests/local/test_write_frames.py`` holds ``build_pi30_poll`` to its list
    so this cannot become a way round it. An inquiry is read-only - a PI30
    setter is a different frame built by ``build_pi30_setter`` from its own
    closed list - and the tool refuses a command it cannot see is an inquiry.
    """
    encoded = _ascii_command(command)
    return encoded + _encode_crc(encoded) + b"\r"


# Setter command names each ASCII protocol may send. A local write exists to
# move one declared setting, so the frame builders accept only the commands the
# setting tables in ``pi30_settings.py`` and ``p17_settings.py`` declare, and
# ``tests/local/test_write_frames.py`` holds the two lists against each other.
# Keeping the names here rather than taking whatever string a caller passes
# means an arbitrary command cannot reach an inverter through this transport.
PI30_SETTER_COMMANDS = frozenset(
    (
        "POP",
        "PCP",
        "PBT",
        "PBCV",
        "PBDV",
        "PSDV",
        "PCVV",
        "PBFT",
        "PGR",
        "F",
        "MCHGC",
        "MNCHGC",
        "MUCHGC",
    )
)
P17_SETTER_COMMANDS = frozenset(
    ("POP", "PCP", "PSP", "PBT", "PSDV", "MCHGV", "BUCD", "MCHGC", "MUCHGC")
)


def _setter_name(command: str, allowed: frozenset[str]) -> str:
    """Return the vendor command name a setter text starts with."""
    encoded = _ascii_command(command)
    name = next(
        (
            candidate
            for candidate in sorted(allowed, key=len, reverse=True)
            if command.startswith(candidate)
        ),
        None,
    )
    if name is None:
        raise ProtocolError(f"{command[:8]!r} is not a declared setter command")
    argument = encoded[len(name) :]
    if not argument:
        raise ProtocolError(f"setter command {name} requires a value")
    # Every setter these protocols define takes a numeric argument, a pair of
    # them, or a signed one. The value itself is validated by the setting that
    # produced it; this is the transport refusing to carry anything else.
    if any(byte not in b"0123456789.,+-" for byte in argument):
        raise ProtocolError(f"setter command {name} has a non-numeric argument")
    return name


def build_pi30_setter(command: str) -> bytes:
    """Frame one declared PI30 setter, such as ``PCVV58.0``."""
    _setter_name(command, PI30_SETTER_COMMANDS)
    content = command.encode("ascii")
    return content + _encode_crc(content) + b"\r"


def build_p17_setter(command: str, *, escape_crc: bool = True) -> bytes:
    """Frame one declared PI18/P17 setter, such as ``MCHGV552,540``.

    The caret form carries its own length field, counted the way the read
    builder counts it, so ``POP0`` is sent as ``^S007POP0``.
    """
    encoded = _ascii_command(command)
    _setter_name(command, P17_SETTER_COMMANDS)
    content = b"^S" + f"{3 + len(encoded):03d}".encode("ascii") + encoded
    return content + _encode_crc(content, escape_crc=escape_crc) + b"\r"


def build_pi30_poll(command: str) -> bytes:
    """Encode only the PI30 inquiries implemented by the read-only driver."""
    if (
        command
        not in {
            "QPI",
            "QID",
            "QVFW",
            "QPIRI",
            "QPIGS",
            "QPIGS2",
            "QMOD",
            # Enumerate the total and utility charging limits this inverter
            # accepts, which is what makes those settings writable at all.
            "QMCHGCR",
            "QMUCHGCR",
        }
        and re.fullmatch(r"QED[0-9]{8}", command) is None
    ):
        raise ProtocolError("unsupported PI30 read-only command")
    content = command.encode("ascii")
    return content + _encode_crc(content) + b"\r"


def build_p17_response(response_type: str, data: str = "") -> bytes:
    """Build a P17 response, primarily for protocol simulators and tests."""
    if response_type not in {"D", "A", "N"}:
        raise ProtocolError("unsupported P17 response type")
    encoded = data.encode("ascii")
    content = (
        b"^"
        + response_type.encode("ascii")
        + f"{3 + len(encoded):03d}".encode("ascii")
        + encoded
    )
    return content + _encode_crc(content) + b"\r"


def parse_p17_response(frame: bytes, *, escape_crc: bool = True) -> P17Response:
    """Validate P17/Q-style or PI18 framing using the selected CRC encoding."""
    if len(frame) < 5 or frame[-1:] != b"\r":
        raise ProtocolError("inverter response is truncated or lacks its terminator")

    if frame.startswith(b"^"):
        return _parse_caret_response(frame, escape_crc=escape_crc)
    if escape_crc and frame.startswith(b"("):
        return _parse_q_response(frame)
    raise ProtocolError("inverter response uses unsupported framing")


def _parse_caret_response(frame: bytes, *, escape_crc: bool) -> P17Response:
    """Parse standard and short caret-framed responses."""
    if len(frame) == 5 and frame[1:2] in {b"0", b"1"}:
        content = frame[:2]
        if not _crc_matches(content, frame[2:4], escape_crc=escape_crc):
            raise ProtocolError(
                "inverter response CRC does not match", reason="crc_mismatch"
            )
        return P17Response("A" if frame[1:2] == b"1" else "N", "")

    if len(frame) < 8 or frame[1:2] not in {b"D", b"A", b"N"}:
        raise ProtocolError("invalid P17 response header")
    if not frame[2:5].isdigit():
        raise ProtocolError("invalid P17 length field")
    declared_length = int(frame[2:5])
    if declared_length < 3:
        raise ProtocolError("invalid P17 declared length")

    expected_length = declared_length + 5
    if len(frame) != expected_length:
        raise ProtocolError(
            f"P17 response declares {expected_length} bytes, received {len(frame)}"
        )
    content = frame[:-3]
    if not _crc_matches(content, frame[-3:-1], escape_crc=escape_crc):
        raise ProtocolError(
            "inverter response CRC does not match", reason="crc_mismatch"
        )
    try:
        decoded = frame[5:-3].decode("ascii")
    except UnicodeDecodeError as err:
        raise ProtocolError("P17 response payload is not ASCII") from err
    return P17Response(frame[1:2].decode("ascii"), decoded)


def _parse_q_response(frame: bytes) -> P17Response:
    """Parse a Q-style response with its CRC and terminator."""
    if len(frame) < 5:
        raise ProtocolError("Q response is too short")
    content = frame[:-3]
    if frame[-3:-1] != _encode_crc(content):
        raise ProtocolError(
            "inverter response CRC does not match", reason="crc_mismatch"
        )
    try:
        decoded = frame[1:-3].decode("ascii")
    except UnicodeDecodeError as err:
        raise ProtocolError("Q response payload is not ASCII") from err
    if decoded == "ACK":
        return P17Response("A", "")
    if decoded == "NAK":
        return P17Response("N", "")
    return P17Response("D", decoded)
