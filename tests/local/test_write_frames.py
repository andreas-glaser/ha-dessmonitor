"""Setter framing, checked against independently encoded wire bytes.

The CRCs here are computed with ``binascii.crc_hqx`` rather than with the
production helper, so a change to either side of the encoding has to be made
twice to go unnoticed.
"""

from __future__ import annotations

from binascii import crc_hqx

import pytest

from custom_components.dessmonitor.local.protocol import (
    ProtocolError,
    build_p17_setter,
    build_pi30_setter,
    parse_p17_response,
)

_STUFFED = (0x28, 0x0A, 0x0D)


def _crc(content: bytes, *, escape: bool = True) -> bytes:
    """Encode a CRC the way each protocol carries it."""
    raw = crc_hqx(content, 0).to_bytes(2, "big")
    if not escape:
        return raw
    return bytes(byte + 1 if byte in _STUFFED else byte for byte in raw)


@pytest.mark.parametrize(
    "command",
    [
        "POP02",
        "PCP01",
        "PBT02",
        "PCVV58.0",
        "PBFT54.0",
        "PSDV42.0",
        "PGR01",
        "F50",
        "MUCHGC030",
    ],
)
def test_a_pi30_setter_is_the_command_its_crc_and_a_terminator(command) -> None:
    """PI30 sends the command text exactly as the vendor documents it."""
    expected = command.encode("ascii")
    assert build_pi30_setter(command) == expected + _crc(expected) + b"\r"


@pytest.mark.parametrize(
    ("command", "length"),
    [
        ("POP0", 7),
        ("PCP0,1", 9),
        ("PSDV450", 10),
        ("MCHGV552,540", 15),
        ("BUCD440,480", 14),
        ("MCHGC0,030", 13),
    ],
)
def test_a_pi18_setter_declares_its_own_length(command, length) -> None:
    """The caret form counts its length field the way the read form does.

    ``POP0`` is four characters and is sent as ``^S007POP0``: three for the
    length field itself plus the command text.
    """
    content = f"^S{length:03d}{command}".encode("ascii")
    assert (
        build_p17_setter(command, escape_crc=False)
        == content + _crc(content, escape=False) + b"\r"
    )
    assert build_p17_setter(command) == content + _crc(content) + b"\r"


def test_a_p17_setter_stuffs_the_reserved_crc_bytes() -> None:
    """P17 escapes the three bytes the transport reserves; PI18 does not."""
    escaped = build_p17_setter("PCP0,2")
    raw = build_p17_setter("PCP0,2", escape_crc=False)
    assert escaped[:-3] == raw[:-3]
    assert all(byte not in _STUFFED for byte in escaped[-3:-1])


@pytest.mark.parametrize(
    ("builder", "command"),
    [
        (build_pi30_setter, "QPIGS"),
        (build_pi30_setter, "QPIRI"),
        (build_pi30_setter, "RTEY"),
        (build_pi30_setter, "PF"),
        (build_p17_setter, "DAT190518224530"),
        (build_p17_setter, "PF"),
        (build_p17_setter, "LON1"),
    ],
)
def test_an_undeclared_command_cannot_be_framed(builder, command) -> None:
    """Only the commands a setting declares may reach an inverter.

    The builders hold the list, so a command this integration has no setting
    for - an inquiry, a factory reset, a data-log erase, a clock write whose
    digit count two sources disagree on - cannot be sent even by mistake.
    """
    with pytest.raises(ProtocolError):
        builder(command)


@pytest.mark.parametrize("builder", [build_pi30_setter, build_p17_setter])
@pytest.mark.parametrize("argument", ["X", "0;QPIGS", " 0", "0 0", "0\r"])
def test_a_non_numeric_argument_cannot_be_framed(builder, argument) -> None:
    """Every documented setter takes digits, a dot, a comma or a sign."""
    with pytest.raises(ProtocolError):
        builder(f"POP{argument}")


@pytest.mark.parametrize("builder", [build_pi30_setter, build_p17_setter])
def test_a_setter_without_a_value_is_refused(builder) -> None:
    """A bare command name is a different command on both protocols."""
    with pytest.raises(ProtocolError):
        builder("POP")


def test_a_pi30_acknowledgement_is_recognised() -> None:
    """``(ACK`` is success and ``(NAK`` is a refusal, both CRC-checked."""
    for data, response_type in (("ACK", "A"), ("NAK", "N")):
        content = f"({data}".encode("ascii")
        assert parse_p17_response(content + _crc(content) + b"\r").response_type == (
            response_type
        )


def test_a_pi18_acknowledgement_is_recognised() -> None:
    """PI18 answers a setter with ``^1`` or ``^0`` and no payload."""
    for marker, response_type in ((b"^1", "A"), (b"^0", "N")):
        assert (
            parse_p17_response(
                marker + _crc(marker, escape=False) + b"\r", escape_crc=False
            ).response_type
            == response_type
        )


def test_an_acknowledgement_with_a_wrong_crc_is_rejected() -> None:
    """A corrupted reply is never read as a successful write."""
    with pytest.raises(ProtocolError, match="CRC"):
        parse_p17_response(b"(ACK\x00\x00\r")


def test_the_integration_still_polls_only_its_own_closed_list() -> None:
    """``build_pi30_probe`` must not become a way round this.

    The integration polls a fixed set of inquiries and an arbitrary command
    must not reach an inverter through it. The maintainer probe tool frames
    any inquiry, deliberately and under its own name, so what keeps that from
    being a hole is this: the builder the integration itself calls keeps its
    list.
    """
    from custom_components.dessmonitor.local.protocol import (
        ProtocolError,
        build_pi30_poll,
        build_pi30_probe,
    )

    allowed = (
        "QPI",
        "QID",
        "QVFW",
        "QPIRI",
        "QPIGS",
        "QPIGS2",
        "QMOD",
        "QMUCHGCR",
        "QED20261204",
    )
    for command in allowed:
        assert build_pi30_poll(command) == build_pi30_probe(command)

    for command in (
        "QED",
        "QED2026120",
        "QED202612040",
        "QET",
        "POP02",
        "QPIGS3",
        "F60",
    ):
        with pytest.raises(ProtocolError, match="unsupported PI30 read-only command"):
            build_pi30_poll(command)


def test_the_probe_builder_is_not_called_by_the_integration() -> None:
    """It exists for tools/cli, and the import graph should say so."""
    from pathlib import Path

    import custom_components.dessmonitor as package

    root = Path(package.__file__).parent
    callers = [
        path.relative_to(root).as_posix()
        for path in root.rglob("*.py")
        if path.name != "protocol.py" and "build_pi30_probe" in path.read_text()
    ]
    assert not callers, (
        f"build_pi30_probe is called from {callers}. It frames any inquiry and "
        "exists for the maintainer probe tool; the integration polls through "
        "build_pi30_poll and its closed list."
    )


def test_a_payload_is_described_as_both_hex_and_text() -> None:
    """The reporter in #98 asked to see the frames, not to count them.

    Two renderings because the tunnel carries two kinds of traffic. A PI30
    command is ASCII with a binary checksum on the end, so the text half reads
    it and the hex half shows the checksum; an SMG reply is Modbus, where the
    text half is noise and the hex half is the whole content.
    """
    from custom_components.dessmonitor.local.protocol import describe_payload

    assert describe_payload(b"QPIGS\xb7\xa9\r") == (
        "51 50 49 47 53 b7 a9 0d | QPIGS..."
    )
    # A Modbus read of register 184, which has no sensible text rendering.
    assert describe_payload(bytes([0x01, 0x03, 0x00, 0xB8, 0x00, 0x01])) == (
        "01 03 00 b8 00 01 | ......"
    )
    assert describe_payload(b"") == " | "


def test_a_described_payload_cannot_fill_the_log() -> None:
    """A desynchronised stream can hand up a frame-sized reply.

    The cap is above any reply this integration has seen - a PI30 status is
    about 110 bytes - so a normal frame is shown whole and only an abnormal
    one is cut, which the trailing marker says.
    """
    from custom_components.dessmonitor.local.protocol import (
        MAX_FRAME_SIZE,
        describe_payload,
    )

    described = describe_payload(b"A" * MAX_FRAME_SIZE)

    assert described.endswith("...")
    assert described.count("...") == 2
    assert len(described) < 1024
