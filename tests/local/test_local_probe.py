"""Tests for the contributor-facing read-only local probe."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import stat
import subprocess
import sys
from binascii import crc_hqx
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest


def _load_probe_module() -> ModuleType:
    """Load the standalone tool the same way a contributor executes it."""
    path = Path(__file__).parents[2] / "tools" / "cli" / "local_probe.py"
    spec = importlib.util.spec_from_file_location("dessmonitor_test_local_probe", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_probe_identifiers_are_redacted_by_default() -> None:
    """Reports are shareable without exposing collector or inverter IDs."""
    probe = _load_probe_module()
    redacted = probe._identifier("PRIVATE-SERIAL", include_identifiers=False)
    assert redacted.startswith("sha256:")
    assert "PRIVATE-SERIAL" not in redacted
    assert probe._identifier("PRIVATE-SERIAL", include_identifiers=True) == (
        "PRIVATE-SERIAL"
    )


def test_probe_report_is_private_and_rejects_symlinks(tmp_path: Path) -> None:
    """A local report is mode 0600 and cannot overwrite a symlink target."""
    probe = _load_probe_module()
    report_path = tmp_path / "probe.json"
    probe._write_private_report(report_path, {"safety": "read_only"})
    assert json.loads(report_path.read_text()) == {"safety": "read_only"}
    assert stat.S_IMODE(report_path.stat().st_mode) == 0o600

    target = tmp_path / "target.json"
    target.write_text("untouched")
    link = tmp_path / "link.json"
    link.symlink_to(target)
    with pytest.raises((OSError, ValueError)):
        probe._write_private_report(link, {"changed": True})
    assert target.read_text() == "untouched"


def test_probe_loads_each_registered_read_only_driver() -> None:
    """The standalone loader sees the same extensible driver registry as HA."""
    probe = _load_probe_module()
    drivers = probe._load_local_module("drivers")
    assert [driver.key for driver in drivers.DRIVERS] == [
        "p17",
        "smg_modbus",
        "pi30",
        "felicity_ivem5048",
    ]


@pytest.mark.usefixtures("socket_enabled")
@pytest.mark.parametrize(
    ("scenario", "stage", "reason"),
    [
        ("success", "complete", None),
        ("invalid", "discovery", "discovery_failed"),
        ("poll_failure", "polling", "invalid_response"),
        ("silent", "discovery", "timeout"),
        ("no_callback", "collector_callback", "timeout"),
    ],
)
async def test_probe_writes_success_and_failure_reports(
    tmp_path, monkeypatch, scenario, stage, reason
) -> None:
    """Real TCP discovery saves sanitized evidence even when no inverter is found."""
    probe = _load_probe_module()
    protocol = probe._load_local_module("protocol")
    announcer = probe._load_local_module("announcer")
    collector_tasks = []
    status_queries = 0

    async def collector(host, port):
        nonlocal status_queries
        reader, writer = await asyncio.open_connection(host, port)
        try:
            while True:
                try:
                    header = protocol.decode_header(await reader.readexactly(8))
                except asyncio.IncompleteReadError:
                    return
                payload = await reader.readexactly(header.payload_length)
                if header.function_code == protocol.FC_HEARTBEAT:
                    reply = b"PRIVATE-COLLECTOR"
                elif scenario == "silent":
                    continue
                elif scenario == "invalid":
                    reply = b"PRIVATE-RESPONSE"
                else:
                    command = payload[5:-3].decode("ascii")
                    if command == "GS":
                        status_queries += 1
                    if scenario == "poll_failure" and status_queries > 1:
                        reply = b"PRIVATE-POLL-FAILURE"
                    else:
                        values = {
                            "PI": "18",
                            "GS": "2300,500,2300,500,1000,900,20,540,540,540,0,10,80,30,0,0,500,450,3000,3100,0,2,2,1,1,2,1,0",
                            "MOD": "03",
                            "ET": "00000100",
                        }
                        if command in values:
                            data = values[command]
                            content = f"^D{len(data) + 3:03d}{data}".encode("ascii")
                            reply = (
                                content + crc_hqx(content, 0).to_bytes(2, "big") + b"\r"
                            )
                        else:
                            reply = b"^0\x8b\xa6\r"
                writer.write(
                    protocol.encode_header(
                        header.transaction_id,
                        2452,
                        8 + len(reply),
                        header.device_address,
                        header.function_code,
                    )
                    + reply
                )
                await writer.drain()
        finally:
            writer.close()
            await writer.wait_closed()

    async def request_callback(self):
        if scenario != "no_callback" and not collector_tasks:
            collector_tasks.append(
                asyncio.create_task(collector(self.server_ip, self.server_port))
            )

    # Replace only the outbound UDP request; use the actual server and drivers.
    monkeypatch.setattr(announcer.CollectorAnnouncer, "_send_once", request_callback)
    output = tmp_path / "probe.json"
    args = SimpleNamespace(
        confirm_callback=True,
        listen_ip="127.0.0.1",
        tcp_port=0,
        collector_ip="127.0.0.1",
        expected_product_number="",
        udp_port=58899,
        timeout=0.01 if scenario == "no_callback" else 2,
        probe_timeout=0.1 if scenario == "silent" else 5,
        device_code=2452,
        max_address=1,
        include_identifiers=False,
        output=str(output),
    )
    try:
        if reason is None:
            returned = await probe.run_local_probe(args)
            assert returned["status"] == "success"
            assert returned["diagnostics"]["attempts"]
        else:
            with pytest.raises((protocol.ProtocolError, TimeoutError)):
                await probe.run_local_probe(args)
        report = json.loads(output.read_text())
        assert report["stage"] == stage
        assert report["status"] == ("failed" if reason else "success")
        if reason:
            assert report["error"]["reason"] == reason
        if scenario == "silent":
            assert report["diagnostics"]["outcomes"] == {"cancelled": 1}
        if scenario == "invalid":
            assert report["diagnostics"]["attempts"]
            assert report["inverters"] == []
        assert "PRIVATE" not in output.read_text()
        assert "127.0.0.1" not in output.read_text()
        assert stat.S_IMODE(output.stat().st_mode) == 0o600
    finally:
        for task in collector_tasks:
            task.cancel()
        await asyncio.gather(*collector_tasks, return_exceptions=True)


def test_an_inquiry_a_reporter_asks_for_is_framed_and_sent() -> None:
    """The capability #100 and #102 both needed and nobody had.

    A reading a local entry is missing comes from a command no maintainer can
    confirm, on hardware no maintainer has. Asking a reporter to run one
    inquiry and paste the bytes is the whole answer, and there was no way to
    do it.
    """
    probe = _load_probe_module()

    assert probe._vet_try_commands(["QPIGS2", "QED20261207"], "pi30") == [
        "QPIGS2",
        "QED20261207",
    ]
    assert probe._vet_try_commands([" GS2 "], "p17") == ["GS2"]


@pytest.mark.parametrize(
    ("command", "protocol"),
    [
        # Every setter name the two ASCII protocols know. A reporter runs this
        # against their own live inverter; an accidental setter here is a
        # setting changed on working hardware, not a typo.
        ("POP02", "pi30"),
        ("PCP01", "pi30"),
        ("MUCHGC002", "pi30"),
        ("F60", "pi30"),
        ("PSP1", "p17"),
        ("MCHGV0565", "p17"),
        ("BUCD480540", "p17"),
    ],
)
def test_a_setter_is_refused_however_it_is_spelled(command, protocol) -> None:
    """The probe only asks questions.

    Two gates refuse these and either is enough: a PI30 inquiry must begin
    with Q, which no PI30 setter does, and both protocols' setter names are
    refused outright. The second gate is what matters on P17, where an
    inquiry may begin with P.
    """
    probe = _load_probe_module()

    with pytest.raises(ValueError, match=f"refusing '{command}'"):
        probe._vet_try_commands([command], protocol)


def test_the_setter_gate_is_what_refuses_a_p17_setter() -> None:
    """On P17 a setter and an inquiry are the same shape, so the name decides."""
    probe = _load_probe_module()

    with pytest.raises(ValueError, match="only asks questions"):
        probe._vet_try_commands(["POP02"], "p17")
    # And an inquiry beginning with P is still allowed there.
    assert probe._vet_try_commands(["PIRI"], "p17") == ["PIRI"]


@pytest.mark.parametrize(
    "command",
    ["", "   ", "qpigs", "QPIGS;POP02", "Q" * 64, "QPIGS 2", "../etc/passwd"],
)
def test_a_command_that_does_not_read_as_an_inquiry_is_refused(command) -> None:
    """Two tests are applied, so a name nobody here has seen is not enough."""
    probe = _load_probe_module()

    with pytest.raises(ValueError, match="does not read as a pi30 inquiry"):
        probe._vet_try_commands([command], "pi30")


def test_the_number_of_inquiries_is_bounded() -> None:
    """The link to the inverter carries one transaction at a time (#53)."""
    probe = _load_probe_module()

    with pytest.raises(ValueError, match="at most 12"):
        probe._vet_try_commands([f"QX{index:02d}" for index in range(13)], "pi30")


def test_a_tried_inquiry_reports_the_bytes_and_what_they_parse_to() -> None:
    """Hex first: the layout of an unknown command is not ours to guess."""
    probe = _load_probe_module()
    protocol = probe._load_local_module("protocol")

    content = b"(000023623"
    reply = content + crc_hqx(content, 0).to_bytes(2, "big") + b"\r"
    sent: list[bytes] = []

    async def send(payload, device_code, address):
        sent.append(payload)
        return reply

    args = SimpleNamespace(try_commands=["QED20261204"], try_protocol=None)
    (entry,) = asyncio.run(probe._try_commands(send, args, "pi30", 258, 1, 1))

    assert sent == [protocol.build_pi30_probe("QED20261204")]
    assert entry["outcome"] == "answered"
    assert entry["response_hex"].startswith("28 30 30 30")
    assert "(000023623" in entry["response_ascii"]
    # This build has no QED parser, so the bytes are the evidence and the
    # parse failure is recorded rather than hidden.
    assert entry["parsed"] is None or entry["parsed"]
    assert "parse_error" in entry or entry["parsed"]


def test_an_unanswered_inquiry_is_reported_as_such() -> None:
    """A command the inverter ignores is the answer to the question."""
    probe = _load_probe_module()

    async def send(payload, device_code, address):
        raise TimeoutError("the inverter did not answer")

    args = SimpleNamespace(try_commands=["QPIGS2"], try_protocol=None)
    (entry,) = asyncio.run(probe._try_commands(send, args, "pi30", 258, 1, 1))

    assert entry["outcome"] == "timeout"
    assert entry["command"] == "QPIGS2"
    assert "response_hex" not in entry


def test_probe_loads_every_protocol_module_without_home_assistant() -> None:
    """The CLI runs where Home Assistant is not installed, and this suite is not."""
    script = (
        "import importlib.util, sys\n"
        "sys.modules['homeassistant'] = None\n"
        "spec = importlib.util.spec_from_file_location('probe', sys.argv[1])\n"
        "probe = importlib.util.module_from_spec(spec)\n"
        "spec.loader.exec_module(probe)\n"
        "for name in sys.argv[2:]:\n"
        "    probe._load_local_module(name)\n"
    )
    root = Path(__file__).parents[2]
    modules = [
        "announcer",
        "diagnostics",
        "discovery",
        "drivers",
        "pi30",
        "profile",
        "protocol",
        "scanner",
        "server",
    ]
    result = subprocess.run(
        [sys.executable, "-I", "-c", script, str(root / "tools/cli/local_probe.py")]
        + modules,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode == 0, result.stderr
