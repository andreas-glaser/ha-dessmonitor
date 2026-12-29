"""Tests for targeted collector callback requests."""

from __future__ import annotations

import asyncio
import logging
import socket
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.dessmonitor.local.announcer import CollectorAnnouncer


async def test_announcer_warns_once_when_callback_never_arrives(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A blocked callback produces one actionable firewall warning."""
    announcer = CollectorAnnouncer(
        server_ip="192.168.2.9",
        server_port=8899,
        collector_ip="192.168.10.100",
        collector_udp_port=58899,
        warning_after=60,
    )
    loop = MagicMock()
    loop.time.side_effect = [0.0, 30.0, 61.0]

    with (
        caplog.at_level(logging.WARNING),
        patch(
            "custom_components.dessmonitor.local.announcer.asyncio.get_running_loop",
            return_value=loop,
        ),
        patch.object(
            announcer,
            "_send_once",
            new=AsyncMock(side_effect=[None, None, asyncio.CancelledError()]),
        ),
        patch(
            "custom_components.dessmonitor.local.announcer.asyncio.sleep",
            new=AsyncMock(),
        ),
    ):
        with pytest.raises(asyncio.CancelledError):
            await announcer._run()

    messages = [record.getMessage() for record in caplog.records]
    assert len(messages) == 1
    assert "No callback from local collector 192.168.10.100" in messages[0]
    assert "outbound UDP port 58899" in messages[0]
    assert "inbound TCP access" in messages[0]
    assert "192.168.2.9:8899" in messages[0]


async def test_the_first_redirect_can_be_held_back() -> None:
    """A collector only reconnects because it was asked to.

    The restart delay in #98 was applied to the session and not to the
    redirect, so the collector was invited back half a second after every
    dropped session and the flap kept its pace: 195 connections in two
    minutes. The delay is zero on every ordinary disconnect.
    """
    announcer = CollectorAnnouncer(
        server_ip="192.168.2.9",
        server_port=8899,
        collector_ip="192.168.10.100",
        collector_udp_port=58899,
    )
    slept: list[float] = []

    async def _fake_sleep(delay: float) -> None:
        slept.append(delay)

    with (
        patch(
            "custom_components.dessmonitor.local.announcer.asyncio.sleep",
            _fake_sleep,
        ),
        patch.object(
            announcer,
            "_send_once",
            new=AsyncMock(side_effect=[None, asyncio.CancelledError()]),
        ),
    ):
        with pytest.raises(asyncio.CancelledError):
            await announcer._run(16.0)

    # The hold comes before the first datagram, not between the repeats.
    assert slept == [16.0, announcer.interval]


@pytest.fixture
def collector_socket(socket_enabled):
    """Listen where the collector would, for the datagrams it would receive."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("127.0.0.1", 0))
        sock.setblocking(False)
        yield sock


def _announcer_for(collector: socket.socket, interval: float) -> CollectorAnnouncer:
    return CollectorAnnouncer(
        server_ip="127.0.0.1",
        server_port=8899,
        collector_ip="127.0.0.1",
        collector_udp_port=collector.getsockname()[1],
        interval=interval,
    )


async def _received(collector: socket.socket) -> bytes:
    loop = asyncio.get_running_loop()
    return await asyncio.wait_for(loop.sock_recv(collector, 512), timeout=2)


async def test_one_request_is_sent_per_interval(collector_socket) -> None:
    """A collector reconnects for every request, so a second one drops it (#127)."""
    announcer = _announcer_for(collector_socket, interval=60)

    await announcer.start()
    try:
        assert await _received(collector_socket) == b"set>server=127.0.0.1:8899;"
        await asyncio.sleep(0.05)
        with pytest.raises(BlockingIOError):
            collector_socket.recv(512)
    finally:
        await announcer.stop()


async def test_unanswered_requests_go_through_every_firmware_variant(
    collector_socket,
) -> None:
    """Older firmware needs a line ending, so each form still gets its turn."""
    announcer = _announcer_for(collector_socket, interval=0.01)

    await announcer.start()
    try:
        received = [await _received(collector_socket) for _ in range(4)]
    finally:
        await announcer.stop()

    base = b"set>server=127.0.0.1:8899;"
    assert received == [base, base + b"\r\n", base + b"\n", base]


async def test_the_variant_that_was_answered_is_sent_first_next_time(
    collector_socket,
) -> None:
    """The coordinator stops the announcer when the collector calls back."""
    announcer = _announcer_for(collector_socket, interval=0.2)

    await announcer.start()
    await _received(collector_socket)
    answered = await _received(collector_socket)
    await announcer.stop()

    await announcer.start()
    try:
        assert await _received(collector_socket) == answered
    finally:
        await announcer.stop()
