"""Async transport tests with a simulated Eybond collector."""

from __future__ import annotations

import asyncio
import logging
import socket
import struct

import pytest

from custom_components.dessmonitor.local.diagnostics import ProbeDiagnostics
from custom_components.dessmonitor.local.discovery import query_p17
from custom_components.dessmonitor.local.protocol import (
    FC_FORWARD_TO_DEVICE,
    FC_HEARTBEAT,
    HEADER_SIZE,
    MAX_FRAME_SIZE,
    ProtocolError,
    decode_header,
    encode_header,
)
from custom_components.dessmonitor.local.server import (
    CollectorDisconnectCallback,
    CollectorIdentity,
    CollectorServer,
)

pytestmark = pytest.mark.usefixtures("socket_enabled")


async def _read_frame(
    reader: asyncio.StreamReader,
) -> tuple[object, bytes]:
    """Read one complete transport frame from the simulated collector side."""
    header = decode_header(await reader.readexactly(HEADER_SIZE))
    payload = await reader.readexactly(header.payload_length)
    return header, payload


def _forward_response(transaction_id: int, payload: bytes) -> bytes:
    """One forward reply, as the collector would frame it."""
    return (
        encode_header(
            transaction_id,
            2452,
            HEADER_SIZE + len(payload),
            1,
            FC_FORWARD_TO_DEVICE,
        )
        + payload
    )


async def _identify(
    reader: asyncio.StreamReader,
    writer: asyncio.StreamWriter,
    *,
    product_number: bytes = b"PN123456789012",
) -> None:
    """Answer the server's first heartbeat."""
    header, _payload = await _read_frame(reader)
    assert header.function_code == FC_HEARTBEAT
    writer.write(
        encode_header(
            header.transaction_id,
            2452,
            HEADER_SIZE + len(product_number),
            1,
            FC_HEARTBEAT,
        )
        + product_number
    )
    await writer.drain()


async def test_server_round_trip_and_identity() -> None:
    """The pinned collector can identify and complete a matching request."""
    ready = asyncio.Event()
    identities: list[CollectorIdentity] = []

    async def on_ready(identity: CollectorIdentity) -> None:
        identities.append(identity)
        ready.set()

    server = CollectorServer(
        "127.0.0.1",
        0,
        "127.0.0.1",
        heartbeat_interval=30,
        on_ready=on_ready,
    )
    await server.start()
    reader, writer = await asyncio.open_connection("127.0.0.1", server.listening_port)
    try:
        await _identify(reader, writer)
        await asyncio.wait_for(ready.wait(), 1)

        request_task = asyncio.create_task(
            server.send_command(b"read-only", device_code=2452, device_address=1)
        )
        header, payload = await _read_frame(reader)
        assert header.function_code == FC_FORWARD_TO_DEVICE
        assert payload == b"read-only"

        response = b"validated response"
        writer.write(
            encode_header(
                header.transaction_id,
                header.device_code,
                HEADER_SIZE + len(response),
                header.device_address,
                FC_FORWARD_TO_DEVICE,
            )
            + response
        )
        await writer.drain()

        assert await request_task == response
        assert identities == [CollectorIdentity("PN123456789012", "127.0.0.1", 2452)]
    finally:
        writer.close()
        await writer.wait_closed()
        await server.stop()


@pytest.mark.parametrize(
    ("payload", "device_code", "address"),
    [(b"READ", 65536, 1), (b"READ", 2452, 256), (b"x" * 4096, 2452, 1)],
    ids=["invalid_code", "invalid_address", "oversized_payload"],
)
async def test_invalid_outbound_frame_does_not_leak_pending_request(
    payload, device_code, address
) -> None:
    """Validation failure must not retain a future that no reply can complete."""
    ready = asyncio.Event()

    async def on_ready(_identity):
        ready.set()

    server = CollectorServer("127.0.0.1", 0, "127.0.0.1", on_ready=on_ready)
    await server.start()
    reader, writer = await asyncio.open_connection("127.0.0.1", server.listening_port)
    try:
        await _identify(reader, writer)
        await asyncio.wait_for(ready.wait(), 1)
        with pytest.raises(ProtocolError):
            await server.send_command(
                payload, device_code=device_code, device_address=address
            )
        assert server._connection is not None
        assert not server._connection.pending
    finally:
        writer.close()
        await writer.wait_closed()
        await server.stop()


async def test_the_frames_stay_out_of_an_ordinary_debug_log(caplog) -> None:
    """Turning the integration up to debug must not start logging payloads.

    Every other debug line in the local package is payload-free and the
    local-mode guide says so, which is a promise to every installation rather
    than a detail. The frames live on a logger of their own, whose own level
    keeps it quiet until that logger is named.
    """
    ready = asyncio.Event()

    async def on_ready(_identity):
        ready.set()

    server = CollectorServer("127.0.0.1", 0, "127.0.0.1", on_ready=on_ready)
    await server.start()
    reader, writer = await asyncio.open_connection("127.0.0.1", server.listening_port)
    try:
        await _identify(reader, writer)
        await asyncio.wait_for(ready.wait(), 1)
        caplog.clear()
        caplog.set_level(logging.DEBUG, logger="custom_components.dessmonitor")

        pending = asyncio.create_task(
            server.send_command(b"QPIGS", device_code=2452, device_address=1)
        )
        header, _ = await _read_frame(reader)
        writer.write(_forward_response(header.transaction_id, b"SECRET-READING"))
        await writer.drain()
        assert await pending == b"SECRET-READING"

        # The metadata is there, which is what every other diagnosis uses.
        assert "Local forward request" in caplog.text
        assert "request_bytes=5" in caplog.text
        assert "response_bytes=14" in caplog.text
        # The bytes are not.
        assert "SECRET" not in caplog.text
        assert "QPIGS" not in caplog.text
    finally:
        writer.close()
        await writer.wait_closed()
        await server.stop()


async def test_the_frames_are_logged_when_their_own_logger_is_named(caplog) -> None:
    """And what the reporter in #98 asked for, once that line is in the YAML.

    Both renderings on one line: the text half reads a PI30 command and the hex
    half reads a Modbus reply, and a collector whose framing is in question
    needs whichever of the two its traffic is.
    """
    ready = asyncio.Event()

    async def on_ready(_identity):
        ready.set()

    server = CollectorServer("127.0.0.1", 0, "127.0.0.1", on_ready=on_ready)
    await server.start()
    reader, writer = await asyncio.open_connection("127.0.0.1", server.listening_port)
    try:
        await _identify(reader, writer)
        await asyncio.wait_for(ready.wait(), 1)
        caplog.clear()
        caplog.set_level(
            logging.DEBUG,
            logger="custom_components.dessmonitor.local.server.frames",
        )

        pending = asyncio.create_task(
            server.send_command(b"QPIGS", device_code=2452, device_address=1)
        )
        header, _ = await _read_frame(reader)
        writer.write(_forward_response(header.transaction_id, b"(230.0 50.0"))
        await writer.drain()
        assert await pending == b"(230.0 50.0"

        assert "request=51 50 49 47 53 | QPIGS" in caplog.text
        assert "response=28 32 33 30 2e 30 20 35 30 2e 30 | (230.0 50.0" in caplog.text
    finally:
        writer.close()
        await writer.wait_closed()
        await server.stop()


async def test_late_and_unknown_transactions_are_observable_but_never_reused(
    caplog,
) -> None:
    """Late replies cannot satisfy a newer query, and safe headers explain rejection."""
    ready = asyncio.Event()

    async def on_ready(_identity):
        ready.set()

    server = CollectorServer(
        "127.0.0.1", 0, "127.0.0.1", on_ready=on_ready, request_timeout=0.05
    )
    await server.start()
    reader, writer = await asyncio.open_connection("127.0.0.1", server.listening_port)
    try:
        await _identify(reader, writer)
        await asyncio.wait_for(ready.wait(), 1)
        caplog.clear()
        caplog.set_level(
            logging.DEBUG, logger="custom_components.dessmonitor.local.server"
        )
        first = asyncio.create_task(
            server.send_command(b"PRIVATE-REQUEST", device_code=2452, device_address=1)
        )
        old_header, _ = await _read_frame(reader)
        with pytest.raises(TimeoutError):
            await first

        second = asyncio.create_task(
            server.send_command(b"PRIVATE-REQUEST", device_code=2452, device_address=1)
        )
        new_header, _ = await _read_frame(reader)
        for transaction_id, response in (
            (old_header.transaction_id, b"PRIVATE-LATE"),
            (65535, b"PRIVATE-UNSOLICITED"),
            (new_header.transaction_id, b"PRIVATE-CURRENT"),
        ):
            writer.write(
                encode_header(
                    transaction_id,
                    2452,
                    HEADER_SIZE + len(response),
                    1,
                    FC_FORWARD_TO_DEVICE,
                )
                + response
            )
        await writer.drain()
        assert await second == b"PRIVATE-CURRENT"
        requests = [
            r for r in caplog.records if r.msg.startswith("Local forward request")
        ]
        replies = [
            r for r in caplog.records if r.msg.startswith("Local forward response")
        ]
        assert len(requests) == 2
        assert len(replies) == 3
        assert len({r.args[0] for r in requests + replies}) == 1
        assert f"transaction_id={old_header.transaction_id}" in replies[0].getMessage()
        assert (
            f"pending_transaction_id={new_header.transaction_id}"
            in replies[0].getMessage()
        )
        assert "outcome=unmatched_transaction" in replies[0].getMessage()
        assert "outcome=unmatched_transaction" in replies[1].getMessage()
        assert "outcome=matched" in replies[2].getMessage()
        assert "PRIVATE" not in caplog.text
    finally:
        writer.close()
        await writer.wait_closed()
        await server.stop()


@pytest.mark.parametrize(("response_code", "response_address"), [(258, 1), (2452, 2)])
async def test_server_rejects_response_metadata_mismatch(
    response_code, response_address
) -> None:
    """A transaction ID alone cannot redirect a response to the wrong request."""
    ready = asyncio.Event()

    async def on_ready(_identity: CollectorIdentity) -> None:
        ready.set()

    server = CollectorServer("127.0.0.1", 0, "127.0.0.1", on_ready=on_ready)
    await server.start()
    reader, writer = await asyncio.open_connection("127.0.0.1", server.listening_port)
    try:
        await _identify(reader, writer)
        await asyncio.wait_for(ready.wait(), 1)

        async def send(payload, device_code, address):
            return await server.send_command(
                payload, device_code=device_code, device_address=address
            )

        diagnostics = ProbeDiagnostics()
        with diagnostics.capture():
            request_task = asyncio.create_task(query_p17(send, 2452, 1, "PI"))
        header, _payload = await _read_frame(reader)
        writer.write(
            encode_header(
                header.transaction_id,
                response_code,
                HEADER_SIZE,
                response_address,
                FC_FORWARD_TO_DEVICE,
            )
        )
        await writer.drain()
        with pytest.raises(ProtocolError, match="metadata"):
            await request_task
        attempt = diagnostics.as_dict()["attempts"][0]
        assert attempt["outcome"] == "metadata_mismatch"
        assert attempt["response_bytes"] == 0
        assert attempt["details"] == {
            "expected_device_code": 2452,
            "received_device_code": response_code,
            "expected_device_address": 1,
            "received_device_address": response_address,
            "response_bytes": 0,
        }
    finally:
        writer.close()
        await writer.wait_closed()
        await server.stop()


async def test_server_rejects_unconfigured_peer() -> None:
    """Connections from another source address are closed before heartbeats."""
    server = CollectorServer("127.0.0.1", 0, "127.0.0.1")
    await server.start()
    reader, writer = await asyncio.open_connection(
        "127.0.0.1", server.listening_port, local_addr=("127.0.0.2", 0)
    )
    try:
        assert await asyncio.wait_for(reader.read(), 1) == b""
        assert not server.connected
    finally:
        writer.close()
        await writer.wait_closed()
        await server.stop()


async def test_server_pins_expected_product_number() -> None:
    """A peer at the right IP still has to match the optional collector ID."""
    server = CollectorServer(
        "127.0.0.1",
        0,
        "127.0.0.1",
        expected_product_number="EXPECTED",
    )
    await server.start()
    reader, writer = await asyncio.open_connection("127.0.0.1", server.listening_port)
    try:
        await _identify(reader, writer, product_number=b"SOMETHING-ELSE")
        assert await asyncio.wait_for(reader.read(), 1) == b""
        assert not server.connected
    finally:
        writer.close()
        await writer.wait_closed()
        await server.stop()


async def test_server_stop_closes_active_session_before_listener() -> None:
    """Unloading a final listener cannot wait forever on its own connection."""
    ready = asyncio.Event()

    async def on_ready(_identity: CollectorIdentity) -> None:
        ready.set()

    server = CollectorServer("127.0.0.1", 0, "127.0.0.1", on_ready=on_ready)
    await server.start()
    reader, writer = await asyncio.open_connection("127.0.0.1", server.listening_port)
    try:
        await _identify(reader, writer)
        await asyncio.wait_for(ready.wait(), 1)
        await asyncio.wait_for(server.stop(), 1)
        assert await asyncio.wait_for(reader.read(), 1) == b""
    finally:
        writer.close()
        await writer.wait_closed()
        await server.stop()


async def test_servers_share_listener_and_keep_exact_peer_ownership() -> None:
    """Multiple entries share one port without weakening per-IP routing."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        port = int(probe.getsockname()[1])

    first_ready = asyncio.Event()
    second_ready = asyncio.Event()

    async def first_on_ready(_identity: CollectorIdentity) -> None:
        first_ready.set()

    async def second_on_ready(_identity: CollectorIdentity) -> None:
        second_ready.set()

    first = CollectorServer("127.0.0.1", port, "127.0.0.1", on_ready=first_on_ready)
    second = CollectorServer("127.0.0.1", port, "127.0.0.2", on_ready=second_on_ready)
    await first.start()
    await second.start()
    first_reader, first_writer = await asyncio.open_connection(
        "127.0.0.1", port, local_addr=("127.0.0.1", 0)
    )
    second_reader, second_writer = await asyncio.open_connection(
        "127.0.0.1", port, local_addr=("127.0.0.2", 0)
    )
    try:
        await _identify(first_reader, first_writer, product_number=b"FIRST12345678")
        await _identify(second_reader, second_writer, product_number=b"SECOND1234567")
        await asyncio.wait_for(first_ready.wait(), 1)
        await asyncio.wait_for(second_ready.wait(), 1)

        await first.stop()
        request_task = asyncio.create_task(
            second.send_command(b"still-running", device_code=2452, device_address=1)
        )
        header, payload = await _read_frame(second_reader)
        assert payload == b"still-running"
        second_writer.write(
            encode_header(
                header.transaction_id,
                header.device_code,
                HEADER_SIZE,
                header.device_address,
                FC_FORWARD_TO_DEVICE,
            )
        )
        await second_writer.drain()
        assert await request_task == b""
    finally:
        first_writer.close()
        second_writer.close()
        await first_writer.wait_closed()
        await second_writer.wait_closed()
        await first.stop()
        await second.stop()


class _SimulatedCollectorSide:
    """The collector's end of one session, able to fall silent on command."""

    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        self.reader = reader
        self.writer = writer
        self.answering = True
        self.task = asyncio.create_task(self._run())

    async def _run(self) -> None:
        while True:
            header, _payload = await _read_frame(self.reader)
            if not self.answering:
                continue
            product_number = b"PN123456789012"
            self.writer.write(
                encode_header(
                    header.transaction_id,
                    2452,
                    HEADER_SIZE + len(product_number),
                    1,
                    FC_HEARTBEAT,
                )
                + product_number
            )
            await self.writer.drain()

    async def close(self) -> None:
        self.task.cancel()
        await asyncio.gather(self.task, return_exceptions=True)
        self.writer.close()


async def _connected_server(
    on_disconnect: CollectorDisconnectCallback | None = None,
) -> tuple[CollectorServer, _SimulatedCollectorSide]:
    """Return a server with one identified collector session."""
    ready = asyncio.Event()

    async def on_ready(_identity: CollectorIdentity) -> None:
        ready.set()

    server = CollectorServer(
        "127.0.0.1",
        0,
        "127.0.0.1",
        heartbeat_interval=30,
        request_timeout=0.2,
        on_ready=on_ready,
        on_disconnect=on_disconnect,
    )
    await server.start()
    reader, writer = await asyncio.open_connection("127.0.0.1", server.listening_port)
    collector = _SimulatedCollectorSide(reader, writer)
    await asyncio.wait_for(ready.wait(), 1)
    return server, collector


async def test_liveness_probe_separates_a_quiet_inverter_from_a_dead_session() -> None:
    """The collector's own heartbeat decides whether a reconnect is needed."""
    server, collector = await _connected_server()
    try:
        assert await server.async_probe_liveness(timeout=1) is True

        collector.answering = False
        assert await server.async_probe_liveness(timeout=0.2) is False
    finally:
        await collector.close()
        await server.stop()


async def test_a_second_connection_never_displaces_an_answering_session() -> None:
    """An unidentified newcomer must not cost a session that still answers."""
    disconnected = asyncio.Event()

    async def on_disconnect() -> None:
        disconnected.set()

    server, collector = await _connected_server(on_disconnect)
    try:
        _reader2, writer2 = await asyncio.open_connection(
            "127.0.0.1", server.listening_port
        )
        await asyncio.sleep(0.2)
        assert server.connected is True
        assert disconnected.is_set() is False
        writer2.close()
    finally:
        await collector.close()
        await server.stop()


async def test_a_second_connection_closes_a_session_that_stopped_answering() -> None:
    """A collector only calls back once it has abandoned its previous session."""
    disconnected = asyncio.Event()

    async def on_disconnect() -> None:
        disconnected.set()

    server, collector = await _connected_server(on_disconnect)
    try:
        # A half-open socket: this side still holds a session the collector
        # has already given up on.
        collector.answering = False

        _reader2, writer2 = await asyncio.open_connection(
            "127.0.0.1", server.listening_port
        )
        await asyncio.wait_for(disconnected.wait(), 5)
        assert server.connected is False
        assert await collector.reader.read() == b""
        writer2.close()
    finally:
        await collector.close()
        await server.stop()


def _forward_reply(transaction_id: int, payload: bytes) -> bytes:
    """Build the collector's reply to one forwarded inverter request."""
    return (
        encode_header(
            transaction_id,
            2452,
            HEADER_SIZE + len(payload),
            1,
            FC_FORWARD_TO_DEVICE,
        )
        + payload
    )


async def test_a_timeout_does_not_release_a_link_the_collector_still_holds() -> None:
    """Our timeout frees this side only; the next query waits for the collector."""
    ready = asyncio.Event()

    async def on_ready(_identity):
        ready.set()

    server = CollectorServer(
        "127.0.0.1",
        0,
        "127.0.0.1",
        on_ready=on_ready,
        request_timeout=0.05,
        abandoned_reply_grace=5.0,
    )
    await server.start()
    reader, writer = await asyncio.open_connection("127.0.0.1", server.listening_port)
    try:
        await _identify(reader, writer)
        await asyncio.wait_for(ready.wait(), 1)

        # One late reply is what proves this collector outlasts our timeout.
        first = asyncio.create_task(
            server.send_command(b"QUERY-1", device_code=2452, device_address=1)
        )
        first_header, _ = await _read_frame(reader)
        with pytest.raises(TimeoutError):
            await first
        writer.write(_forward_reply(first_header.transaction_id, b"LATE-1"))
        await writer.drain()
        await asyncio.sleep(0.1)

        second = asyncio.create_task(
            server.send_command(b"QUERY-2", device_code=2452, device_address=1)
        )
        second_header, _ = await _read_frame(reader)
        third = asyncio.create_task(
            server.send_command(b"QUERY-3", device_code=2452, device_address=1)
        )
        await asyncio.sleep(0.3)

        # The second query timed out long ago, but the third has not been sent.
        assert not second.done()
        assert not third.done()
        with pytest.raises(TimeoutError):
            await asyncio.wait_for(_read_frame(reader), 0.1)

        assert server.session_facts["confirmed_late"]
        assert server._connection.abandoned == {second_header.transaction_id: (2452, 1)}
        writer.write(_forward_reply(second_header.transaction_id, b"LATE-2"))
        await writer.drain()
        with pytest.raises(TimeoutError):
            await second
        third_header, _ = await _read_frame(reader)
        assert third_header.transaction_id != second_header.transaction_id
        writer.write(_forward_reply(third_header.transaction_id, b"ANSWER-3"))
        await writer.drain()
        assert await third == b"ANSWER-3"
        assert server.session_facts["confirmed_late"]
        assert not server._connection.abandoned
    finally:
        writer.close()
        await writer.wait_closed()
        await server.stop()


@pytest.mark.parametrize(
    "end",
    [
        "timeout",
        "after_grace",
        "timeout_during_drain",
        "cancel_during_drain",
        "cancel_waiting",
        "cancel_reader_first",
        "cancel_after_match",
    ],
)
async def test_abandoned_reply_requires_matching_metadata(monkeypatch, end):
    ready = asyncio.Event()

    async def on_ready(_identity):
        ready.set()

    server = CollectorServer(
        "127.0.0.1",
        0,
        "127.0.0.1",
        on_ready=on_ready,
        request_timeout=(
            0.03 if end in ("timeout", "after_grace", "timeout_during_drain") else 3
        ),
        abandoned_reply_grace=0.02,
    )
    await server.start()
    reader, writer = await asyncio.open_connection("127.0.0.1", server.listening_port)
    try:
        await _identify(reader, writer)
        await ready.wait()
        connection = server._connection
        assert connection is not None
        if end in ("cancel_during_drain", "timeout_during_drain"):
            monkeypatch.setattr(connection.writer, "drain", asyncio.Event().wait)
        task = asyncio.create_task(
            server.send_command(b"query", device_code=2452, device_address=1)
        )
        request, _ = await _read_frame(reader)
        tx = request.transaction_id
        matching = decode_header(
            encode_header(tx, 2452, HEADER_SIZE, 1, FC_FORWARD_TO_DEVICE)
        )
        if end == "after_grace":
            unknown = decode_header(
                encode_header(65535, 2452, HEADER_SIZE, 1, FC_FORWARD_TO_DEVICE)
            )
            server._handle_forward_response(connection, unknown, b"unknown")
        if end == "cancel_after_match":
            server._handle_forward_response(connection, matching, b"completed")
        timed_out = end in ("timeout", "after_grace", "timeout_during_drain")
        if not timed_out:
            task.cancel()
        if end == "cancel_reader_first":
            server._handle_forward_response(connection, matching, b"racing reply")
        with pytest.raises(TimeoutError if timed_out else asyncio.CancelledError):
            await task
        assert not connection.pending
        if end in ("cancel_reader_first", "cancel_after_match"):
            assert connection.confirmed_late is (end == "cancel_reader_first")
            assert not connection.abandoned
            return
        assert connection.abandoned == {tx: (2452, 1)}
        mismatch = decode_header(
            encode_header(tx, 2452, HEADER_SIZE, 2, FC_FORWARD_TO_DEVICE)
        )
        server._handle_forward_response(connection, mismatch, b"wrong address")
        assert connection.answers_late and not connection.confirmed_late
        assert tx in connection.abandoned
        server._handle_forward_response(connection, matching, b"late")
        server._handle_forward_response(connection, matching, b"duplicate")
        assert connection.confirmed_late
        assert not connection.abandoned
    finally:
        writer.close()
        await writer.wait_closed()
        await server.stop()


async def test_reused_heartbeat_id_and_close_discard_abandonment(monkeypatch):
    server, peer = await _connected_server()
    try:
        connection = server._connection
        assert connection is not None
        connection.abandoned.update({1: (2452, 1), 2: (2452, 1)})
        monkeypatch.setattr(server, "_transaction_id", 65535)
        assert await server.async_probe_liveness()
        assert connection.abandoned == {2: (2452, 1)}
        await server.disconnect()
        assert not connection.abandoned
        assert not connection.pending
    finally:
        await peer.close()
        await server.stop()


async def test_cancellation_without_transport_write_cannot_leave_evidence(monkeypatch):
    server, peer = await _connected_server()
    try:
        connection = server._connection
        assert connection is not None
        async with server._send_lock:
            blocked = asyncio.create_task(
                server.send_command(b"query", device_code=2452, device_address=1)
            )
            await asyncio.sleep(0)
            blocked.cancel()
            with pytest.raises(asyncio.CancelledError):
                await blocked
        assert not connection.pending and not connection.abandoned

        def cancel_before_write(_frame):
            raise asyncio.CancelledError

        monkeypatch.setattr(connection.writer, "write", cancel_before_write)
        with pytest.raises(asyncio.CancelledError):
            await server.send_command(b"query", device_code=2452, device_address=1)
        assert not connection.pending and not connection.abandoned
    finally:
        await peer.close()
        await server.stop()


async def test_abandoned_cleanup_cannot_change_replacement_connection(monkeypatch):
    ready = asyncio.Queue()

    async def on_ready(identity):
        ready.put_nowait(identity)

    server = CollectorServer(
        "127.0.0.1", 0, "127.0.0.1", on_ready=on_ready, request_timeout=0.03
    )
    cleaning = asyncio.Event()
    resume = asyncio.Event()
    draining = server._await_abandoned_reply

    async def paused_cleanup(connection, transaction):
        cleaning.set()
        await resume.wait()
        await draining(connection, transaction)

    monkeypatch.setattr(server, "_await_abandoned_reply", paused_cleanup)
    await server.start()
    reader, writer = await asyncio.open_connection("127.0.0.1", server.listening_port)
    replacement_writer = None
    task = None
    try:
        await _identify(reader, writer)
        await ready.get()
        old = server._connection
        assert old is not None
        task = asyncio.create_task(
            server.send_command(b"query", device_code=2452, device_address=1)
        )
        request, _ = await _read_frame(reader)
        await cleaning.wait()
        assert request.transaction_id in old.abandoned
        await server.disconnect()
        reader, replacement_writer = await asyncio.open_connection(
            "127.0.0.1", server.listening_port
        )
        await _identify(reader, replacement_writer)
        await ready.get()
        new = server._connection
        assert new is not None and new is not old
        resume.set()
        with pytest.raises(TimeoutError):
            await task
        assert not old.abandoned and not old.pending
        assert not new.abandoned and not new.pending
        assert not new.confirmed_late
    finally:
        resume.set()
        if task is not None:
            await asyncio.gather(task, return_exceptions=True)
        writer.close()
        await writer.wait_closed()
        if replacement_writer is not None:
            replacement_writer.close()
            await replacement_writer.wait_closed()
        await server.stop()


async def test_a_collector_that_never_answers_late_still_fails_fast() -> None:
    """Silence is not slowness: an unproven collector pays no drain."""
    ready = asyncio.Event()

    async def on_ready(_identity):
        ready.set()

    server = CollectorServer(
        "127.0.0.1",
        0,
        "127.0.0.1",
        on_ready=on_ready,
        request_timeout=0.05,
        abandoned_reply_grace=30.0,
    )
    await server.start()
    reader, writer = await asyncio.open_connection("127.0.0.1", server.listening_port)
    try:
        await _identify(reader, writer)
        await asyncio.wait_for(ready.wait(), 1)

        for _ in range(3):
            attempt = asyncio.create_task(
                server.send_command(b"QUERY", device_code=2452, device_address=1)
            )
            await asyncio.wait_for(_read_frame(reader), 1)
            with pytest.raises(TimeoutError):
                await asyncio.wait_for(attempt, 1)
    finally:
        writer.close()
        await writer.wait_closed()
        await server.stop()


def test_one_collector_hangup_is_reported_plainly(caplog) -> None:
    """A collector that held a session and then went away is ordinary."""
    import logging

    from custom_components.dessmonitor.local.server import CollectorServer

    server = CollectorServer.__new__(CollectorServer)
    server._immediate_disconnects = 0
    with caplog.at_level(
        logging.DEBUG, logger="custom_components.dessmonitor.local.server"
    ):
        server._report_collector_hangup(430.0)

    assert "waiting for it to call back" in caplog.text
    assert "claiming it" not in caplog.text
    assert server._immediate_disconnects == 0


def test_a_run_of_immediate_hangups_names_its_one_known_cause(caplog) -> None:
    """578 identical lines in six minutes named nothing to look for (#98).

    A collector takes a redirect from any host and only one local client can
    own it at a time, so a session dropped on sight, over and over, has one
    usual cause and it is not this integration. The diagnosis is said once,
    and the repeats go to debug.
    """
    import logging

    from custom_components.dessmonitor.local.server import (
        _IMMEDIATE_DISCONNECTS_BEFORE_DIAGNOSIS,
        CollectorServer,
    )

    server = CollectorServer.__new__(CollectorServer)
    server._immediate_disconnects = 0
    logger = "custom_components.dessmonitor.local.server"
    with caplog.at_level(logging.DEBUG, logger=logger):
        for _ in range(_IMMEDIATE_DISCONNECTS_BEFORE_DIAGNOSIS + 20):
            server._report_collector_hangup(0.1)

    assert caplog.text.count("claiming it") == 1
    warnings = [
        record for record in caplog.records if record.levelno >= logging.WARNING
    ]
    assert len(warnings) == _IMMEDIATE_DISCONNECTS_BEFORE_DIAGNOSIS
    assert server._immediate_disconnects == _IMMEDIATE_DISCONNECTS_BEFORE_DIAGNOSIS + 20

    # And a session that holds puts the count back, so the next run is named.
    with caplog.at_level(logging.DEBUG, logger=logger):
        server._report_collector_hangup(430.0)
    assert server._immediate_disconnects == 0


async def test_a_payload_only_length_field_keeps_the_session(caplog) -> None:
    """An empty reply framed the other way is an outcome, not a disconnect.

    The collector in #98 answers a forward request with eight header bytes
    and a length field of 0. That used to be refused as a frame shorter than
    its own header, which ended the session and stopped discovery on its
    first query; an empty inverter reply is something every driver handles.
    """
    ready = asyncio.Event()

    async def on_ready(_identity):
        ready.set()

    server = CollectorServer("127.0.0.1", 0, "127.0.0.1", on_ready=on_ready)
    await server.start()
    reader, writer = await asyncio.open_connection("127.0.0.1", server.listening_port)
    try:
        await _identify(reader, writer)
        await asyncio.wait_for(ready.wait(), 1)

        for _ in range(2):
            request = asyncio.create_task(
                server.send_command(b"read-only", device_code=2452, device_address=1)
            )
            header, _payload = await _read_frame(reader)
            writer.write(
                struct.pack(
                    ">HHHBB",
                    header.transaction_id,
                    header.device_code,
                    0,
                    header.device_address,
                    FC_FORWARD_TO_DEVICE,
                )
            )
            await writer.drain()

            assert await request == b""

        assert server.connected is True
        assert server.session_facts["length_field_counts_payload_only"] is True
    finally:
        writer.close()
        await writer.wait_closed()
        await server.stop()


async def _open_session() -> (
    tuple[CollectorServer, asyncio.StreamReader, asyncio.StreamWriter]
):
    """Return a server and the raw collector side of one identified session."""
    ready = asyncio.Event()

    async def on_ready(_identity: CollectorIdentity) -> None:
        ready.set()

    server = CollectorServer("127.0.0.1", 0, "127.0.0.1", on_ready=on_ready)
    await server.start()
    reader, writer = await asyncio.open_connection("127.0.0.1", server.listening_port)
    await _identify(reader, writer)
    await asyncio.wait_for(ready.wait(), 1)
    return server, reader, writer


def _length_zero_reply(header, trailing: bytes) -> bytes:
    """An empty reply that declares no length, and the bytes sent behind it."""
    return (
        struct.pack(
            ">HHHBB",
            header.transaction_id,
            header.device_code,
            0,
            header.device_address,
            FC_FORWARD_TO_DEVICE,
        )
        + trailing
    )


@pytest.mark.parametrize(
    "trailing",
    [
        # The size of the reply to a one-register read. #124's address probe
        # left the next header one byte short of alignment, which is this.
        pytest.param(bytes(7), id="modbus-register-reply"),
        # Nine misread frames in one burst, from the same collector's P17 probe.
        pytest.param(bytes(80), id="p17-buffer"),
        pytest.param(b"\x5e\x44\x30" + bytes(1000), id="not-all-zero"),
        pytest.param(b"", id="nothing-behind-it"),
    ],
)
@pytest.mark.parametrize("split", [False, True], ids=["one-segment", "late-bytes"])
async def test_undeclared_bytes_behind_an_empty_reply_do_not_misalign_the_stream(
    trailing: bytes, split: bool
) -> None:
    """The collector in #124 lost every session to an address it found empty."""
    server, reader, writer = await _open_session()
    try:
        for index in range(3):
            unanswered = asyncio.create_task(
                server.send_command(b"probe", device_code=1, device_address=255)
            )
            header, _payload = await _read_frame(reader)
            reply = _length_zero_reply(header, trailing)
            if split:
                writer.write(reply[:HEADER_SIZE])
                await writer.drain()
                assert await unanswered == b""
                writer.write(reply[HEADER_SIZE:])
            else:
                writer.write(reply)
                await writer.drain()
                assert await unanswered == b""

            answered = asyncio.create_task(
                server.send_command(b"poll", device_code=1, device_address=255)
            )
            header, _payload = await _read_frame(reader)
            writer.write(
                encode_header(
                    header.transaction_id,
                    1,
                    HEADER_SIZE + 73,
                    255,
                    FC_FORWARD_TO_DEVICE,
                )
                + bytes((index,)) * 73
            )
            await writer.drain()
            assert await answered == bytes((index,)) * 73

        assert server.connected is True
        facts = server.session_facts
        assert facts["undeclared_bytes_skipped"] == 3 * len(trailing)
    finally:
        writer.close()
        await writer.wait_closed()
        await server.stop()


async def test_a_heartbeat_behind_undeclared_bytes_is_still_heard() -> None:
    """Losing it would let the watchdog close a healthy session."""
    server, reader, writer = await _open_session()
    try:
        unanswered = asyncio.create_task(
            server.send_command(b"probe", device_code=1, device_address=255)
        )
        header, _payload = await _read_frame(reader)
        writer.write(_length_zero_reply(header, bytes(7)))
        await writer.drain()
        assert await unanswered == b""

        alive = asyncio.create_task(server.async_probe_liveness(timeout=1))
        await _identify(reader, writer)
        assert await alive is True
    finally:
        writer.close()
        await writer.wait_closed()
        await server.stop()


async def test_resynchronising_gives_up_on_a_stream_it_cannot_place(caplog) -> None:
    """The search is bounded, so a collector cannot feed it forever."""
    server, reader, writer = await _open_session()
    try:
        unanswered = asyncio.create_task(
            server.send_command(b"probe", device_code=1, device_address=255)
        )
        header, _payload = await _read_frame(reader)
        with caplog.at_level(logging.WARNING):
            writer.write(_length_zero_reply(header, bytes(3 * MAX_FRAME_SIZE)))
            await writer.drain()
            assert await unanswered == b""
            for _ in range(100):
                if not server.connected:
                    break
                await asyncio.sleep(0.01)
        assert server.connected is False
        assert "without a recognisable frame" in caplog.text
    finally:
        writer.close()
        await server.stop()


async def test_a_held_session_ends_the_run_of_immediate_hangups() -> None:
    """A session up for hours was still reported as 49 drops in a row (#120)."""
    ready = asyncio.Event()

    async def on_ready(_identity):
        ready.set()

    server = CollectorServer("127.0.0.1", 0, "127.0.0.1", on_ready=on_ready)
    server._immediate_disconnects = 49
    await server.start()
    reader, writer = await asyncio.open_connection("127.0.0.1", server.listening_port)
    try:
        await _identify(reader, writer)
        await asyncio.wait_for(ready.wait(), 1)
        # Too new to say anything about the run yet.
        assert server.session_facts["immediate_disconnects_in_a_row"] == 49

        connection = server._connection
        assert connection is not None
        connection.started -= 3600
        assert server.session_facts["immediate_disconnects_in_a_row"] == 0

        # Ending it from this side must not bring the old run back.
        handlers = [
            task
            for task in server._connection_tasks
            if not task.get_name().startswith("dessmonitor_local_")
        ]
        await server._close_connection(connection, notify=False)
        await asyncio.wait_for(asyncio.gather(*handlers), 1)
        assert server.session_facts["immediate_disconnects_in_a_row"] == 0
    finally:
        writer.close()
        await writer.wait_closed()
        await server.stop()


async def test_an_unhandled_function_code_keeps_the_session(caplog) -> None:
    """#98: this integration closed the session over a frame it did not know.

    A collector speaks more of its own protocol than this reads - there is a
    parameter channel it is never asked for - and the log in #98 ends every
    session with "unsupported collector function code 0" a couple of seconds
    after the address sweep, having answered every register at the address
    where the inverter actually is. That close was ours.
    """
    ready = asyncio.Event()

    async def on_ready(_identity):
        ready.set()

    server = CollectorServer("127.0.0.1", 0, "127.0.0.1", on_ready=on_ready)
    await server.start()
    reader, writer = await asyncio.open_connection("127.0.0.1", server.listening_port)
    try:
        await _identify(reader, writer)
        await asyncio.wait_for(ready.wait(), 1)

        for _ in range(4):
            writer.write(struct.pack(">HHHBB", 1, 1, 2, 1, 0))
            await writer.drain()
        await asyncio.sleep(0.05)
        assert server.connected is True

        # And the session still works afterwards.
        request = asyncio.create_task(
            server.send_command(b"read-only", device_code=2452, device_address=1)
        )
        header, _payload = await _read_frame(reader)
        writer.write(
            struct.pack(
                ">HHHBB",
                header.transaction_id,
                header.device_code,
                2,
                header.device_address,
                FC_FORWARD_TO_DEVICE,
            )
        )
        await writer.drain()
        assert await request == b""
    finally:
        writer.close()
        await writer.wait_closed()
        await server.stop()


async def test_a_stream_of_unhandled_function_codes_ends_the_session() -> None:
    """Past a handful the likelier reading is that the frames are misaligned."""
    ready = asyncio.Event()

    async def on_ready(_identity):
        ready.set()

    server = CollectorServer("127.0.0.1", 0, "127.0.0.1", on_ready=on_ready)
    await server.start()
    reader, writer = await asyncio.open_connection("127.0.0.1", server.listening_port)
    try:
        await _identify(reader, writer)
        await asyncio.wait_for(ready.wait(), 1)

        for _ in range(20):
            writer.write(struct.pack(">HHHBB", 1, 1, 2, 1, 0))
            await writer.drain()
        await asyncio.sleep(0.1)

        assert server.connected is False
    finally:
        writer.close()
        await writer.wait_closed()
        await server.stop()
