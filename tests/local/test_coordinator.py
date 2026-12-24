"""End-to-end local coordinator tests with a simulated physical collector."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from binascii import crc_hqx
from unittest.mock import AsyncMock, MagicMock, PropertyMock, call, patch

import pytest
from homeassistant.core import HomeAssistant

from custom_components.dessmonitor.const import (
    CONF_LOCAL_COLLECTOR_IP,
    CONF_LOCAL_DEVICE_ADDRESS,
    CONF_LOCAL_DEVICE_CODE,
    CONF_LOCAL_LISTEN_IP,
    CONF_LOCAL_POLL_INTERVAL,
    CONF_LOCAL_TCP_PORT,
    CONF_LOCAL_UDP_PORT,
)
from custom_components.dessmonitor.local.coordinator import (
    DessMonitorLocalCoordinator,
    InverterSilent,
)
from custom_components.dessmonitor.local.drivers import LocalDevice, P17Driver
from custom_components.dessmonitor.local.hybrid import merge_cloud_and_local
from custom_components.dessmonitor.local.modbus import (
    build_read_holding_response,
    crc16_modbus,
)
from custom_components.dessmonitor.local.protocol import (
    FC_FORWARD_TO_DEVICE,
    FC_HEARTBEAT,
    HEADER_SIZE,
    build_p17_response,
    decode_header,
    encode_header,
)
from custom_components.dessmonitor.local.server import CollectorIdentity
from tests.local.test_pi30 import STATUS, wire

pytestmark = pytest.mark.usefixtures("socket_enabled")

# One inverter's complete PI18/P17 rating reply, in the published field order.
# Indices 6 and 7 carry the rated power and battery voltage the discovery
# tests assert on, and are unchanged from when this fixture was shorter.
FULL_PIRI = (
    "2300,100,2300,500,100,5000,4500,480,440,520,460,560,540,2,010,060,0,1,2,"
    "1,0,0,0,1,2"
)


class SimulatedCollector:
    """Minimal Eybond collector exposing one PI17, PI18 or PI30 inverter."""

    def __init__(
        self,
        port: int,
        protocol_id: str = "17",
        address: int = 1,
        *,
        allow_writes: bool = False,
    ) -> None:
        self.port = port
        self.protocol_id = protocol_id
        self.address = address
        # Writes are refused unless a test asks for them, so every test of the
        # read-only path proves local mode sent no setter.
        self.allow_writes = allow_writes
        self.ack_writes = True
        self.apply_writes = True
        # Inquiries this inverter answers with a refusal, as firmware without
        # a command does.
        self.refuse_commands: set[str] = set()
        # The ratings this inverter reports, which a setter changes.
        self.ratings = list(FULL_PIRI.split(","))
        self.commands: list[str] = []
        self.writer: asyncio.StreamWriter | None = None
        self.task: asyncio.Task[None] | None = None
        # A collector whose own TCP session stays healthy while the inverter
        # behind it stops answering, and the reverse.
        self.mute_inverter = False
        self.mute_heartbeat = False
        self.sessions = 0

    async def start(self) -> None:
        """Connect to the integration and begin responding."""
        reader, self.writer = await asyncio.open_connection("127.0.0.1", self.port)
        self.sessions += 1
        self.task = asyncio.create_task(self._run(reader, self.writer))

    async def stop(self) -> None:
        """Disconnect and stop the response loop."""
        if self.writer is not None:
            self.writer.close()
            with contextlib.suppress(ConnectionError):
                await self.writer.wait_closed()
            self.writer = None
        if self.task is not None:
            self.task.cancel()
            with contextlib.suppress(
                asyncio.CancelledError, asyncio.IncompleteReadError
            ):
                await self.task
            self.task = None

    async def _run(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        while True:
            header = decode_header(await reader.readexactly(HEADER_SIZE))
            payload = await reader.readexactly(header.payload_length)
            if header.function_code == FC_HEARTBEAT:
                if self.mute_heartbeat:
                    continue
                response = b"PN123456789012"
                writer.write(
                    encode_header(
                        header.transaction_id,
                        2452,
                        HEADER_SIZE + len(response),
                        1,
                        FC_HEARTBEAT,
                    )
                    + response
                )
            elif header.function_code == FC_FORWARD_TO_DEVICE:
                if self.mute_inverter:
                    continue
                if self.protocol_id == "30":
                    response = b""
                    if (
                        payload.startswith(b"Q")
                        and header.device_address == self.address
                    ):
                        assert payload == wire(payload[:-3])
                        command = payload[:-3].decode("ascii")
                        self.commands.append(command)
                        data = {
                            "QPI": "PI30",
                            "QID": "12345678901234",
                            "QPIGS": STATUS,
                            "QMOD": "B",
                        }.get(command, "NAK")
                        response = wire(b"(" + data.encode())
                elif payload.startswith(b"^S"):
                    assert self.allow_writes, "local mode sent a setter command"
                    command = payload[5:-3].decode("ascii")
                    self.commands.append(command)
                    response = self._acknowledge(command)
                else:
                    assert payload.startswith(
                        b"^P"
                    ), "local mode sent a non-poll command"
                    command = payload[5:-3].decode("ascii")
                    self.commands.append(command)
                    response = self._response(header.device_address, command)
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

    def _response(self, address: int, command: str) -> bytes:
        if address != self.address or command in self.refuse_commands:
            return build_p17_response("N")
        responses = {
            "PI": "17",
            "ID": "08ABCD12340000",
            "GMN": "04TEST0000",
            "VFW": "031.0000",
            "PIRI": ",".join(self.ratings),
            "MCHGCR": "010,020,030,040,050,060,070,080",
            "MUCHGCR": "002,010,020,030",
            "GS": "2300,500,2295,499,1200,987,42,544,0,12,3,0,88,31,0,0,650,0,3210,0",
            "MOD": "03",
            "GS2": "0,0,0",
            "ET": "12345",
        }
        if self.protocol_id == "18":
            assert command not in {"GMN", "GS2"}
            responses.update(
                {
                    "PI": "18",
                    "ID": "080123450000000000000000",
                    "VFW": "12345,67890,00000",
                    "GS": "2300,500,2295,499,1200,987,42,544,543,542,3,12,88,31,32,33,650,450,3210,3100,0,2,2,1,1,2,1,0",
                }
            )
            data = responses[command]
            content = f"^D{len(data) + 3:03d}{data}".encode("ascii")
            return content + crc_hqx(content, 0).to_bytes(2, "big") + b"\r"
        return build_p17_response("D", responses[command])


    def _acknowledge(self, command: str) -> bytes:
        """Apply one setter to the reported ratings and acknowledge it.

        The field positions are taken from the published PI18 command table,
        not from the integration's own setting table, so a wrong index on
        either side surfaces as a failed verification rather than passing.
        """
        if self.ack_writes and self.apply_writes:
            if command.startswith("MCHGV"):
                self.ratings[11], self.ratings[12] = command[5:].split(",")
            elif command.startswith("BUCD"):
                self.ratings[8], self.ratings[9] = command[4:].split(",")
            elif command.startswith("PSDV"):
                self.ratings[10] = command[4:]
            elif command.startswith("MUCHGC"):
                self.ratings[14] = command.split(",")[1]
            elif command.startswith("MCHGC"):
                self.ratings[15] = command.split(",")[1]
            elif command.startswith("PCP"):
                self.ratings[18] = command.split(",")[1]
            elif command.startswith("POP"):
                self.ratings[17] = command[3:]
            elif command.startswith("PSP"):
                self.ratings[23] = command[3:]
            elif command.startswith("PBT"):
                self.ratings[13] = command[3:]
            else:
                raise AssertionError(f"unexpected setter {command}")
        marker = "1" if self.ack_writes else "0"
        if self.protocol_id == "18":
            content = f"^{marker}".encode("ascii")
            return content + crc_hqx(content, 0).to_bytes(2, "big") + b"\r"
        return build_p17_response("A" if self.ack_writes else "N")


class SimulatedSmgCollector:
    """Eybond collector exposing one SMG/Modbus inverter."""

    def __init__(self, port: int) -> None:
        self.port = port
        self.requests: list[tuple[int, int, int, int, int]] = []
        self.writer: asyncio.StreamWriter | None = None
        self.task: asyncio.Task[None] | None = None

    async def start(self) -> None:
        """Connect to the integration and begin responding."""
        reader, self.writer = await asyncio.open_connection("127.0.0.1", self.port)
        self.task = asyncio.create_task(self._run(reader, self.writer))

    async def stop(self) -> None:
        """Disconnect and stop the response loop."""
        if self.writer is not None:
            self.writer.close()
            with contextlib.suppress(ConnectionError):
                await self.writer.wait_closed()
            self.writer = None
        if self.task is not None:
            self.task.cancel()
            with contextlib.suppress(
                asyncio.CancelledError, asyncio.IncompleteReadError
            ):
                await self.task
            self.task = None

    async def _run(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        while True:
            header = decode_header(await reader.readexactly(HEADER_SIZE))
            payload = await reader.readexactly(header.payload_length)
            if header.function_code == FC_HEARTBEAT:
                response = b"PN123456789012"
                writer.write(
                    encode_header(
                        header.transaction_id,
                        1,
                        HEADER_SIZE + len(response),
                        1,
                        FC_HEARTBEAT,
                    )
                    + response
                )
                await writer.drain()
                continue

            assert header.function_code == FC_FORWARD_TO_DEVICE
            assert header.device_code == 1
            assert header.device_address == 0xFF
            assert int.from_bytes(payload[-2:], "little") == crc16_modbus(payload[:-2])
            slave = payload[0]
            function = payload[1]
            register = int.from_bytes(payload[2:4], "big")
            count = int.from_bytes(payload[4:6], "big")
            self.requests.append((slave, function, register, count, header.device_code))
            if function == 0x10:
                response = self._write_response(payload)
            else:
                assert len(payload) == 8
                response = self._response(slave, function, register, count)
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

    def _write_response(self, payload: bytes) -> bytes:
        raise AssertionError("local SMG mode sent a write nobody asked for")

    @staticmethod
    def _response(slave: int, function: int, register: int, count: int) -> bytes:
        assert function == 3, "local SMG mode sent a non-read command"
        if slave != 1:
            return b""
        if register == 201:
            values = [0] * 34
            for address, value in {
                201: 3,
                202: 2301,
                203: 5000,
                210: 2298,
                213: 1180,
                215: 523,
                219: 3205,
                223: 1380,
                225: 19,
                226: 36,
                227: 41,
                229: 82,
                232: 0xFFB4,
            }.items():
                values[address - 201] = value
        elif register == 186:
            raw = b"SMG123456789".ljust(count * 2, b"\x00")
            values = [
                int.from_bytes(raw[index : index + 2], "big")
                for index in range(0, count * 2, 2)
            ]
        elif register == 171:
            values = [0x1E00]
        elif register == 184:
            values = [1]
        elif register == 643:
            values = [6200]
        elif register in (100, 108):
            values = [0, 0]
        else:
            return b""
        assert len(values) == count
        return build_read_holding_response(slave, values)


async def _wait_until(predicate, timeout: float = 3.0) -> None:
    """Wait for an asynchronous state transition without fixed sleeps."""
    async with asyncio.timeout(timeout):
        while not predicate():
            await asyncio.sleep(0.01)


@pytest.mark.parametrize(
    ("protocol_id", "serial"),
    [("17", "ABCD1234"), ("18", "01234500"), ("30", "12345678901234")],
)
@pytest.mark.parametrize(("address", "collector_address"), [(0, 1), (5, 5), (0, 255)])
async def test_local_coordinator_discovers_polls_and_recovers(
    hass: HomeAssistant,
    protocol_id: str,
    serial: str,
    address: int,
    collector_address: int,
) -> None:
    """One code path handles startup, fast data, outage, and reconnection."""
    coordinator = DessMonitorLocalCoordinator(
        hass,
        {
            CONF_LOCAL_LISTEN_IP: "127.0.0.1",
            CONF_LOCAL_COLLECTOR_IP: "127.0.0.1",
            CONF_LOCAL_TCP_PORT: 0,
            CONF_LOCAL_UDP_PORT: 9,
            CONF_LOCAL_DEVICE_CODE: 0,
            CONF_LOCAL_DEVICE_ADDRESS: address,
            CONF_LOCAL_POLL_INTERVAL: 2,
        },
    )
    await coordinator.async_setup()
    first = SimulatedCollector(
        coordinator._server.listening_port, protocol_id, collector_address
    )
    second = SimulatedCollector(
        coordinator._server.listening_port, protocol_id, collector_address
    )
    try:
        await first.start()
        await _wait_until(lambda: bool(coordinator.data))
        device = coordinator.data[serial]["device"]
        assert device["devaddr"] == (address or 1)
        assert device["local_collector_address"] == collector_address
        assert device["local_address_verified"] is (collector_address != 255)

        assert coordinator.device_code == 2452
        assert set(coordinator.data) == {serial}
        values = {
            point["title"]: point["val"] for point in coordinator.data[serial]["data"]
        }
        assert values["Grid Voltage"] == 230.0
        assert values["Output Active Power"] == 987
        assert values["Battery Charging Current"] == 12
        if protocol_id == "18":
            assert values["PV2 Charger Power"] == 450
            assert values["PV2 Voltage"] == 310.0
        assert values["Data Source"] == "Local"
        assert all(command.isupper() for command in first.commands)

        await first.stop()
        await _wait_until(lambda: not coordinator.last_update_success)

        await second.start()
        await _wait_until(
            lambda: coordinator.last_update_success
            and ("QPIGS" if protocol_id == "30" else "GS") in second.commands
        )
        assert set(coordinator.data) == {serial}
        assert coordinator.data[serial]["data"]
    finally:
        await first.stop()
        await second.stop()
        await coordinator.async_shutdown()


async def test_local_coordinator_auto_detects_read_only_smg(
    hass: HomeAssistant,
) -> None:
    """Cloud devcode 2376 resolves to the distinct SMG tunnel route safely."""
    coordinator = DessMonitorLocalCoordinator(
        hass,
        {
            CONF_LOCAL_LISTEN_IP: "127.0.0.1",
            CONF_LOCAL_COLLECTOR_IP: "127.0.0.1",
            CONF_LOCAL_TCP_PORT: 0,
            CONF_LOCAL_UDP_PORT: 9,
            CONF_LOCAL_DEVICE_CODE: 2376,
            CONF_LOCAL_POLL_INTERVAL: 2,
        },
    )
    await coordinator.async_setup()
    collector = SimulatedSmgCollector(coordinator._server.listening_port)
    try:
        await collector.start()
        await _wait_until(lambda: bool(coordinator.data))

        assert coordinator.device_code == 1
        assert set(coordinator.data) == {"SMG123456789"}
        payload = coordinator.data["SMG123456789"]
        assert payload["device"]["devcode"] == 2376
        assert payload["device"]["local_protocol"] == "smg_modbus"
        assert payload["device"]["local_tunnel_device_code"] == 1
        values = {point["title"]: point["val"] for point in payload["data"]}
        assert values["Grid Voltage"] == 230.1
        assert values["Output Active Power"] == 1180
        assert values["State of Charge"] == 82
        assert values["Battery Current"] == -7.6
        assert {request[1] for request in collector.requests} == {3}
    finally:
        await collector.stop()
        await coordinator.async_shutdown()


async def test_partial_inverter_outage_does_not_publish_stale_local_values(
    hass,
) -> None:
    """A healthy neighbour must not keep stale readings above fresh cloud data."""
    coordinator = DessMonitorLocalCoordinator(
        hass,
        {
            CONF_LOCAL_LISTEN_IP: "127.0.0.1",
            CONF_LOCAL_COLLECTOR_IP: "127.0.0.1",
        },
    )
    coordinator._identity = CollectorIdentity("TEST-COLLECTOR", "127.0.0.1", 2452)
    coordinator._device_code = 2452
    coordinator._driver = P17Driver()
    coordinator._devices = {
        serial: LocalDevice(
            driver_key="p17",
            transport_device_code=2452,
            collector_address=address,
            device_address=address,
            entity_device_code=2452,
            serial=serial,
            model="TEST",
            firmware="",
            metadata={"PI": "17"},
        )
        for address, serial in [(1, "FIRST"), (2, "SECOND")]
    }
    failed_addresses = set()

    async def send(payload, *, device_code, device_address):
        assert payload.startswith(b"^P")
        if device_address in failed_addresses:
            raise TimeoutError
        command = payload[5:-3].decode("ascii")
        raw = "2300,500,2295,499,1200,987,42,544,0,12,3,0,88,31,0,0,650,0,3210,0"
        return build_p17_response("D", raw if command == "GS" else "03")

    cloud = {
        serial: {
            "collector": {"pn": "TEST-COLLECTOR"},
            "device": {"sn": serial, "devcode": 2452, "devaddr": address},
            "data": [{"title": "Grid Voltage", "val": 220, "unit": "V"}],
        }
        for address, serial in [(1, "FIRST"), (2, "SECOND")]
    }
    with patch.object(coordinator._server, "send_command", side_effect=send):
        assert await coordinator._poll_once(cycle=1)
        assert set(coordinator._coordinator_data()) == {"FIRST", "SECOND"}
        failed_addresses.add(2)
        assert await coordinator._poll_once(cycle=2)
        partial = coordinator._coordinator_data()
        assert set(partial) == {"FIRST"}
        assert set(coordinator._devices) == {"FIRST", "SECOND"}
        merged = merge_cloud_and_local(cloud, partial, local_available=True)
        first = {point["title"]: point["val"] for point in merged["FIRST"]["data"]}
        second = {point["title"]: point["val"] for point in merged["SECOND"]["data"]}
        assert first["Data Source"] == "Local"
        assert first["Grid Voltage"] == 230
        assert second["Data Source"] == "Cloud"
        assert second["Grid Voltage"] == 220

        failed_addresses.clear()
        assert await coordinator._poll_once(cycle=3)
        recovered = coordinator._coordinator_data()
        assert set(recovered) == {"FIRST", "SECOND"}
        assert recovered["SECOND"]["device"]["sn"] == "SECOND"


async def test_failed_poll_cycles_report_a_silent_inverter(
    hass: HomeAssistant,
) -> None:
    """Three failed poll cycles report the inverter, not the connection.

    Whether the collector is also gone is decided by its own heartbeat in
    ``_handle_silent_tunnel``; this loop only observes that the inverter
    stopped answering.
    """
    coordinator = DessMonitorLocalCoordinator(
        hass,
        {
            CONF_LOCAL_LISTEN_IP: "127.0.0.1",
            CONF_LOCAL_COLLECTOR_IP: "127.0.0.2",
            CONF_LOCAL_TCP_PORT: 0,
            CONF_LOCAL_UDP_PORT: 9,
            CONF_LOCAL_POLL_INTERVAL: 2,
        },
    )
    coordinator._poll_interval = 0.01
    assert coordinator._announcer.interval == 5.0

    with (
        patch.object(
            type(coordinator._server),
            "connected",
            new_callable=PropertyMock,
            return_value=True,
        ),
        patch.object(
            coordinator, "_poll_once", new=AsyncMock(return_value=False)
        ) as poll_once,
    ):
        with pytest.raises(InverterSilent, match="stopped answering status requests"):
            await coordinator._poll_loop()

    assert poll_once.await_count == 3


async def test_poll_loop_uses_configured_telemetry_interval(
    hass: HomeAssistant,
) -> None:
    """Callback retries never replace the saved telemetry poll interval."""
    coordinator = DessMonitorLocalCoordinator(
        hass,
        {
            CONF_LOCAL_LISTEN_IP: "127.0.0.1",
            CONF_LOCAL_COLLECTOR_IP: "127.0.0.2",
            CONF_LOCAL_TCP_PORT: 0,
            CONF_LOCAL_UDP_PORT: 9,
            CONF_LOCAL_POLL_INTERVAL: 30,
        },
    )
    loop = MagicMock()
    loop.time.side_effect = [0.0, 1.0, 30.0, 31.0]

    with (
        patch.object(
            type(coordinator._server),
            "connected",
            new_callable=PropertyMock,
            side_effect=[True, True, False],
        ),
        patch.object(
            coordinator, "_poll_once", new=AsyncMock(return_value=True)
        ) as poll_once,
        patch(
            "custom_components.dessmonitor.local.coordinator.asyncio.get_running_loop",
            return_value=loop,
        ),
        patch(
            "custom_components.dessmonitor.local.coordinator.asyncio.sleep",
            new=AsyncMock(),
        ) as sleep,
    ):
        await coordinator._poll_loop()

    assert coordinator._poll_interval == 30
    assert coordinator._announcer.interval == 5.0
    assert poll_once.await_count == 2
    assert sleep.await_args_list == [call(29.0), call(29.0)]


def _silent_tunnel_coordinator(hass: HomeAssistant) -> DessMonitorLocalCoordinator:
    """Return a coordinator polling fast enough for a bounded test."""
    coordinator = DessMonitorLocalCoordinator(
        hass,
        {
            CONF_LOCAL_LISTEN_IP: "127.0.0.1",
            CONF_LOCAL_COLLECTOR_IP: "127.0.0.1",
            CONF_LOCAL_TCP_PORT: 0,
            CONF_LOCAL_UDP_PORT: 9,
            CONF_LOCAL_DEVICE_CODE: 0,
            CONF_LOCAL_DEVICE_ADDRESS: 1,
            CONF_LOCAL_POLL_INTERVAL: 1,
        },
    )
    coordinator._poll_interval = 0.05
    coordinator._server.request_timeout = 0.2
    return coordinator


async def test_silent_inverter_keeps_a_live_collector_connected(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    """An inverter that goes quiet must not cost the collector connection.

    The collector answers its own heartbeat throughout, so the tunnel is the
    only thing that stopped. Reconnecting for that leaves hybrid mode on cloud
    data for a full callback and rediscovery (#53).
    """
    caplog.set_level(logging.WARNING, "custom_components.dessmonitor")
    coordinator = _silent_tunnel_coordinator(hass)
    await coordinator.async_setup()
    collector = SimulatedCollector(coordinator._server.listening_port)
    try:
        await collector.start()
        await _wait_until(lambda: bool(coordinator.data))

        collector.mute_inverter = True
        await _wait_until(lambda: not coordinator.last_update_success, timeout=10)
        assert coordinator._server.connected
        assert collector.sessions == 1

        collector.mute_inverter = False
        await _wait_until(lambda: coordinator.last_update_success, timeout=10)
        assert collector.sessions == 1
        assert coordinator.data["ABCD1234"]["data"]
    finally:
        await collector.stop()
        await coordinator.async_shutdown()

    messages = [record.getMessage() for record in caplog.records]
    assert any("while the collector itself still answers" in m for m in messages)
    # Our own hang-up used to be reported as a transport failure, which is what
    # sent the reporter of #53 looking at the network.
    assert not any("connection closed" in m for m in messages)


async def test_a_collector_that_stops_answering_is_reconnected(
    hass: HomeAssistant,
) -> None:
    """A tunnel silence with no heartbeat is a dead session, so it is closed."""
    coordinator = _silent_tunnel_coordinator(hass)
    await coordinator.async_setup()
    collector = SimulatedCollector(coordinator._server.listening_port)
    try:
        await collector.start()
        await _wait_until(lambda: bool(coordinator.data))

        collector.mute_inverter = True
        collector.mute_heartbeat = True
        await _wait_until(lambda: not coordinator._server.connected, timeout=10)
        # Closing the connection clears it before scheduling the disconnect
        # callback, so the failed update lands an iteration later than the
        # closure; asserting it in the same one raced about one run in four.
        await _wait_until(lambda: coordinator.last_update_success is False, timeout=10)
    finally:
        await collector.stop()
        await coordinator.async_shutdown()


async def test_a_silence_outliving_its_grace_forces_a_fresh_discovery(
    hass: HomeAssistant,
) -> None:
    """A silence the retries cannot outlast still ends in a reconnect.

    The session that follows starts its own silence window, so a later
    silence is measured against its own grace rather than this one.
    """
    coordinator = _silent_tunnel_coordinator(hass)
    await coordinator.async_setup()
    first = SimulatedCollector(coordinator._server.listening_port)
    second = SimulatedCollector(coordinator._server.listening_port)
    try:
        await first.start()
        await _wait_until(lambda: bool(coordinator.data))

        first.mute_inverter = True
        with patch(
            "custom_components.dessmonitor.local.coordinator._SILENT_TUNNEL_GRACE",
            0.3,
        ):
            await _wait_until(lambda: not coordinator._server.connected, timeout=10)
        assert coordinator._silence_started is not None

        await first.stop()
        await second.start()
        await _wait_until(lambda: coordinator.last_update_success, timeout=10)
        assert coordinator._silence_started is None
    finally:
        await first.stop()
        await second.stop()
        await coordinator.async_shutdown()


async def test_a_collector_taken_away_is_asked_again_on_a_growing_delay(
    hass: HomeAssistant,
) -> None:
    """A run of sessions that read nothing stops costing one restart a second.

    The log in #98 carried 154 sessions in four minutes: a collector that
    something else on the network keeps claiming reconnects inside a second,
    discovery spends its first frame on a link that is already gone, and the
    session ends again. Its reporter read that as the integration flooding the
    collector, and he was right about the traffic even though the cause was
    not ours.

    The first few restarts stay immediate, because one dropped session is
    ordinary and recovering inside a second is worth more than politeness.
    """
    coordinator = DessMonitorLocalCoordinator(
        hass,
        {
            CONF_LOCAL_LISTEN_IP: "127.0.0.1",
            CONF_LOCAL_COLLECTOR_IP: "127.0.0.1",
            CONF_LOCAL_TCP_PORT: 0,
            CONF_LOCAL_UDP_PORT: 9,
            CONF_LOCAL_DEVICE_CODE: 0,
            CONF_LOCAL_DEVICE_ADDRESS: 0,
            CONF_LOCAL_POLL_INTERVAL: 5,
        },
    )
    identity = CollectorIdentity(
        product_number="PN", peer_ip="127.0.0.1", reported_device_code=0
    )
    slept: list[float] = []

    async def _fake_sleep(delay: float) -> None:
        slept.append(delay)

    with (
        patch.object(
            coordinator,
            "_serve_collector",
            AsyncMock(side_effect=ConnectionError("collector disconnected")),
        ),
        patch.object(coordinator._server, "disconnect", AsyncMock()),
        patch(
            "custom_components.dessmonitor.local.coordinator.asyncio.sleep",
            _fake_sleep,
        ),
    ):
        for _ in range(8):
            await coordinator._run_session(identity)

    # Three immediate restarts, then 1, 2, 4, 8 and 16 seconds. Nothing is
    # slept for the first three, so they are absent rather than zero.
    assert slept == [1.0, 2.0, 4.0, 8.0, 16.0]
    assert coordinator._failed_sessions == 8


async def test_one_local_reading_clears_the_restart_delay(
    hass: HomeAssistant,
) -> None:
    """The run is sessions that read nothing, not sessions that ended quickly.

    That distinction only matters once there is a delay: a session held open
    while we wait outlives the server's immediate-disconnect window without
    ever having been used, so counting those would clear the run and start the
    flap again at full speed.
    """
    coordinator = DessMonitorLocalCoordinator(
        hass,
        {
            CONF_LOCAL_LISTEN_IP: "127.0.0.1",
            CONF_LOCAL_COLLECTOR_IP: "127.0.0.1",
            CONF_LOCAL_TCP_PORT: 0,
            CONF_LOCAL_UDP_PORT: 9,
            CONF_LOCAL_DEVICE_CODE: 0,
            CONF_LOCAL_DEVICE_ADDRESS: 0,
            CONF_LOCAL_POLL_INTERVAL: 5,
        },
    )

    coordinator._failed_sessions = 9
    assert coordinator._session_restart_delay() == 60.0

    coordinator._note_inverter_answered()

    assert coordinator._failed_sessions == 0
    assert coordinator._session_restart_delay() == 0.0


async def test_a_session_cancelled_while_it_waits_still_counts(
    hass: HomeAssistant,
) -> None:
    """The delay has to grow in the case it exists for.

    #98's collector dropped every session while it was still waiting out its
    own delay, and the disconnect callback cancels the session task. The
    ConnectionError that used to do the counting therefore never arrived: that
    log carries 173 restarts, every one of them announcing a one-second wait
    after "3 in a row", while the server's own counter climbed past 190.
    """
    coordinator = DessMonitorLocalCoordinator(
        hass,
        {
            CONF_LOCAL_LISTEN_IP: "127.0.0.1",
            CONF_LOCAL_COLLECTOR_IP: "127.0.0.1",
            CONF_LOCAL_TCP_PORT: 0,
            CONF_LOCAL_UDP_PORT: 9,
            CONF_LOCAL_DEVICE_CODE: 0,
            CONF_LOCAL_DEVICE_ADDRESS: 0,
            CONF_LOCAL_POLL_INTERVAL: 5,
        },
    )
    identity = CollectorIdentity(
        product_number="PN", peer_ip="127.0.0.1", reported_device_code=0
    )
    waited: list[float] = []

    async def _dropped_while_waiting(delay: float) -> None:
        waited.append(delay)
        raise asyncio.CancelledError

    with (
        patch.object(
            coordinator,
            "_serve_collector",
            AsyncMock(side_effect=asyncio.CancelledError),
        ),
        patch.object(coordinator._server, "disconnect", AsyncMock()),
        patch(
            "custom_components.dessmonitor.local.coordinator.asyncio.sleep",
            _dropped_while_waiting,
        ),
    ):
        for _ in range(8):
            with pytest.raises(asyncio.CancelledError):
                await coordinator._run_session(identity)

    assert waited == [1.0, 2.0, 4.0, 8.0, 16.0]
    assert coordinator._failed_sessions == 8

    # And one reading still clears the run, cancellation or not.
    coordinator._note_inverter_answered()
    assert coordinator._session_restart_delay() == 0.0

    # A run nothing clears is bounded by the cap and not by the arithmetic:
    # 2.0 ** 1024 raises rather than returning a figure the cap can clamp, and
    # a collector nothing else gives up on flaps for days.
    coordinator._failed_sessions = 100_000
    assert coordinator._session_restart_delay() == 60.0
