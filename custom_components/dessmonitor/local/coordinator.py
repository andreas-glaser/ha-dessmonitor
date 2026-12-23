"""Home Assistant coordinator for local Eybond collector communication."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections import deque
from datetime import datetime, timezone
from time import monotonic
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from ..const import (
    CONF_LOCAL_COLLECTOR_IP,
    CONF_LOCAL_CONTROL,
    CONF_LOCAL_DEVICE_ADDRESS,
    CONF_LOCAL_DEVICE_CODE,
    CONF_LOCAL_EXPECTED_PN,
    CONF_LOCAL_LISTEN_IP,
    CONF_LOCAL_POLL_INTERVAL,
    CONF_LOCAL_TCP_PORT,
    CONF_LOCAL_UDP_PORT,
    DEFAULT_LOCAL_CONTROL,
    DEFAULT_LOCAL_DEVICE_ADDRESS,
    DEFAULT_LOCAL_DEVICE_CODE,
    DEFAULT_LOCAL_POLL_INTERVAL,
    DEFAULT_LOCAL_TCP_PORT,
    DEFAULT_LOCAL_UDP_PORT,
    DOMAIN,
    LOCAL_CONTROL_ENABLED,
    LOCAL_SETTINGS_REFRESH_CYCLES,
)
from ..control_values import TRANSPORT_LOCAL, ControlWriteResult
from ..device_support.device_registry import note_local_transport_devcode
from ..sensor_titles import resolve_sensor_key, sensor_unit
from .announcer import CollectorAnnouncer
from .diagnostics import ProbeDiagnostics
from .discovery import inverter_addresses
from .drivers import (
    LocalDevice,
    LocalDriver,
    OptionalReadingsDriver,
    ReadingPolicy,
    SettingRegistersDriver,
    discover_supported_devices,
    driver_for,
)
from .pi30 import PV_ENERGY_TODAY
from .protocol import ProtocolError
from .server import CollectorIdentity, CollectorServer
from .settings import SettingNotWritable
from .writer import SettingsSnapshot, WriteHistory

_LOGGER = logging.getLogger(__name__)

_MAX_DEVICE_ADDRESS = 16
# How long a collector that still answers for itself may keep a silent inverter
# tunnel before the session is restarted. Observed silences last tens of
# seconds (#53, #55), so a reconnect inside that window costs local telemetry
# for no gain; one that outlives it may need a fresh discovery.
_SILENT_TUNNEL_GRACE = 180.0
_MAX_RETRY_INTERVAL = 30.0
# Consecutive failed settings reads before an inverter that has never answered
# one drops back to the slow refresh cycle. The first few retries are worth a
# frame each: a collector that has just connected may still be settling. After
# that, asking every poll cycle for the life of the entry would spend one
# transaction in every cycle on a link that carries one at a time, and the
# answer has already been the same three times.
_MAX_SETTINGS_READ_FAILURES = 3
_MAX_REGISTER_CHANGES = 20
# How many sessions may end without a single reading before the next one is
# opened on a delay, and how far that delay grows. A collector that is being
# taken away from us reconnects within a second, discovery spends its first
# frame on a link that is already gone, and the session ends again: the log in
# #98 carried 154 of those in four minutes, each one a redirect, a connection,
# a probe and a teardown, which is what its reporter read as the integration
# flooding the collector. Waiting changes nothing about the cause - only one
# local client can own a collector at a time - but it stops us spending the
# network on a question that has been answered 154 times, and it leaves the
# collector alone long enough for whatever else wants it to be done with it.
#
# The first few restarts stay immediate: a collector that drops one session is
# ordinary and recovering inside a second is worth far more than politeness.
#
# The run counted here is sessions that produced no local reading, not
# sessions that ended quickly, and the difference matters once there is a
# delay: a session held open while we wait outlives the server's
# immediate-disconnect window without ever having been used, which would
# clear that counter and start the flap again at full speed.
_FAILED_SESSIONS_BEFORE_SLOWING = 3
_MAX_SESSION_RESTART_DELAY = 60.0
# Enough doublings to pass _MAX_SESSION_RESTART_DELAY several times over, and
# far short of the exponent that overflows a float.
_MAX_RESTART_DELAY_DOUBLINGS = 16


class InverterSilent(Exception):
    """The collector connection is healthy but the inverter answered nothing."""


def _driver_policy(device: LocalDevice) -> ReadingPolicy:
    """Return the reading policy declared by the driver that found a device.

    An unresolvable key falls back to the defaults, which are the retaining
    answers: that is what every driver but one wants, and the alternative
    would clear an entry on the strength of a lookup miss. Nothing reaches it
    today, since a device cannot outlive the driver that discovered it.
    """
    driver = driver_for(device.driver_key)
    return driver.policy if driver is not None else ReadingPolicy()


class DessMonitorLocalCoordinator(DataUpdateCoordinator):
    """Coordinate local discovery and read-only inverter polling."""

    is_local = True

    def __init__(self, hass: HomeAssistant, entry_data: dict[str, Any]) -> None:
        """Initialize local services without opening sockets."""
        super().__init__(hass, _LOGGER, name=f"{DOMAIN}_local", always_update=False)
        self._entry_data = entry_data
        self._device_address = entry_data.get(
            CONF_LOCAL_DEVICE_ADDRESS, DEFAULT_LOCAL_DEVICE_ADDRESS
        )
        inverter_addresses(self._device_address, _MAX_DEVICE_ADDRESS)
        self._poll_interval = int(
            entry_data.get(CONF_LOCAL_POLL_INTERVAL, DEFAULT_LOCAL_POLL_INTERVAL)
        )
        self._server = CollectorServer(
            host=entry_data[CONF_LOCAL_LISTEN_IP],
            port=int(entry_data.get(CONF_LOCAL_TCP_PORT, DEFAULT_LOCAL_TCP_PORT)),
            allowed_peer_ip=entry_data[CONF_LOCAL_COLLECTOR_IP],
            expected_product_number=entry_data.get(CONF_LOCAL_EXPECTED_PN, ""),
            on_ready=self._async_collector_ready,
            on_disconnect=self._async_collector_disconnected,
        )
        self._announcer = CollectorAnnouncer(
            server_ip=entry_data[CONF_LOCAL_LISTEN_IP],
            server_port=int(
                entry_data.get(CONF_LOCAL_TCP_PORT, DEFAULT_LOCAL_TCP_PORT)
            ),
            collector_ip=entry_data[CONF_LOCAL_COLLECTOR_IP],
            collector_udp_port=int(
                entry_data.get(CONF_LOCAL_UDP_PORT, DEFAULT_LOCAL_UDP_PORT)
            ),
        )
        self._session_task: asyncio.Task[None] | None = None
        # Sessions in a row that ended without one local reading. See
        # _session_restart_delay: a collector something else on the network
        # keeps claiming is asked again on a growing delay rather than once a
        # second (#98).
        self._failed_sessions = 0
        # Whether the session now running has produced one local reading.
        # _run_session counts a session that produced none, and the collector
        # in #98 dropped every one of them while it was still waiting out its
        # own delay, so the ConnectionError that used to do the counting never
        # arrived and the delay stayed at one second for 173 restarts.
        self._session_read_something = False
        # The discovery evidence from the last probe, and from the last one
        # that failed. ``ProbeDiagnostics.as_dict()`` used to reach the debug
        # log and nothing else, which is the difference between a local-mode
        # report costing one attached file and costing two weeks of logs
        # (#63). Both are kept because they answer different questions: a
        # collector that failed twice and then worked leaves the diagnosis in
        # the failure, and a collector that works leaves the timings in the
        # success. Each is bounded to MAX_PROBE_ATTEMPTS queries and carries
        # command names and numbers only.
        self._probe: ProbeDiagnostics | None = None
        self._failed_probe: ProbeDiagnostics | None = None
        self._last_poll_at: float | None = None
        self._identity: CollectorIdentity | None = None
        self._device_code: int | None = None
        self._driver: LocalDriver | None = None
        self._devices: dict[str, LocalDevice] = {}
        self._polled_serials: set[str] = set()
        self._optional_expiry_handle: asyncio.TimerHandle | None = None
        self._silence_started: float | None = None
        self._control_enabled = (
            entry_data.get(CONF_LOCAL_CONTROL, DEFAULT_LOCAL_CONTROL)
            == LOCAL_CONTROL_ENABLED
        )
        self._settings: dict[str, SettingsSnapshot] = {}
        self._settings_errors: dict[str, str] = {}
        self._settings_failures: dict[str, int] = {}
        self._write_history: dict[str, WriteHistory] = {}
        self._setting_registers: dict[str, dict[int, int | None]] = {}
        self._register_changes: dict[str, deque[dict[str, Any]]] = {}
        self._silent_register_reads: dict[str, int] = {}
        self._control_revision = 0
        self._control_ids: frozenset[str] = frozenset()
        # Serializes a write against the settings read-backs it depends on, so
        # two simultaneous writes cannot each send a composite command built
        # from the state before the other one.
        self._write_lock = asyncio.Lock()
        # Controls are published and written per device, not per field, so one
        # cache keyed the way the cloud coordinator keys its own lets the
        # number and select platforms consume a local device unchanged.
        self.ctrl_value_cache: dict[str, dict[str, Any]] = {}

    @property
    def connected(self) -> bool:
        """Return whether the configured collector is identified."""
        return self._server.connected

    @property
    def cloud_revision(self) -> int:
        """Return the counter entity discovery retries on.

        There is no cloud on a local entry, and the shared loader in
        ``entity_loader.py`` reloads controls only when this advances. A new
        settings read-back that offers a different set of controls is the local
        equivalent of the cloud revision that would have carried them, so that
        is what advances it. Telemetry does not: a push every few seconds would
        otherwise rebuild the control entities for the life of the entry.
        """
        return self._control_revision

    @property
    def driver_key(self) -> str | None:
        """Return the local protocol in use, once one has been identified."""
        return self._driver.key if self._driver is not None else None

    @property
    def _clears_on_failure(self) -> bool:
        """Whether this transport's readings die with the link.

        False until a driver is identified, so a transport that has never
        succeeded is not reported as one whose readings have just been lost.
        """
        return bool(self._driver is not None and self._driver.policy.clears_on_failure)

    @property
    def control_enabled(self) -> bool:
        """Return whether this entry may write settings over the local link."""
        return self._control_enabled

    def settings_snapshot(self, serial: str) -> SettingsSnapshot | None:
        """Return the last settings read-back for one inverter."""
        return self._settings.get(serial)

    def write_history(self, serial: str) -> list[dict[str, Any]]:
        """Return the recorded outcomes of this inverter's local writes."""
        history = self._write_history.get(serial)
        return list(history.outcomes) if history else []

    def settings_error(self, serial: str) -> str | None:
        """Return why this inverter's settings could not be read, if they were not."""
        return self._settings_errors.get(serial)

    @property
    def device_code(self) -> int | None:
        """Return the discovered transport device code."""
        return self._device_code

    async def async_setup(self) -> None:
        """Start listening before asking the collector to call back."""
        await self._server.start()
        # Port zero is supported by the test/probe boundary; advertise the
        # actual ephemeral listener rather than the pre-bind placeholder.
        self._announcer.server_port = self._server.listening_port
        _LOGGER.info(
            "Local telemetry route configured for %s with a %d-second polling "
            "interval; requesting callbacks on UDP port %d and accepting the "
            "collector on TCP port %d",
            self._entry_data[CONF_LOCAL_COLLECTOR_IP],
            self._poll_interval,
            self._announcer.collector_udp_port,
            self._server.listening_port,
        )
        await self._announcer.start()
        self.async_set_updated_data({})

    async def async_shutdown(self) -> None:
        """Stop all local tasks and sockets."""
        await super().async_shutdown()
        self._cancel_optional_expiry()
        await self._cancel_session()
        await self._announcer.stop()
        await self._server.stop()

    async def async_get_controls_with_values(
        self, _pn: str, _devcode: int, _devaddr: int, sn: str
    ) -> tuple[dict[str, Any], dict[str, str]]:
        """Return the settings this inverter reports, in the cloud's own shape.

        Nothing is offered unless the owner enabled local control, and then
        only settings the inverter reported a value for: a control whose write
        could not be verified is not published at all.
        """
        if not self._control_enabled:
            return {}, {}
        snapshot = self._settings.get(sn)
        if snapshot is None:
            return {}, self.ctrl_value_cache.get(sn, {})
        controls, values = snapshot.template()
        self.ctrl_value_cache.setdefault(sn, {}).update(values)
        return controls, values

    def write_transport(self, _sn: str, _param_id: str, _value: str | None) -> str:
        """Every write on a local entry goes to the inverter."""
        return TRANSPORT_LOCAL

    def record_control_write(self, sn: str, field_id: str, value: str) -> None:
        """Cache a verified setting so the entity shows it immediately."""
        if not sn or not field_id:
            return
        self.ctrl_value_cache.setdefault(sn, {})[field_id] = value

    async def async_set_control_value(
        self, sn: str, param_id: str, value: str, *, control_name: str = ""
    ) -> ControlWriteResult:
        """Write one setting over the local link and prove that it moved."""
        if not self._control_enabled:
            raise SettingNotWritable(
                "writing settings over the local link is turned off for this entry"
            )
        driver = self._driver
        device = self._devices.get(sn)
        if driver is None or device is None:
            raise SettingNotWritable(f"{sn} is not a discovered local inverter")
        backend = driver.settings
        if backend is None:
            raise SettingNotWritable(
                f"the {driver.key} protocol has no verifiable setting commands"
            )

        async with self._write_lock:
            known = self._settings[sn].enumerations if sn in self._settings else None
            outcome, snapshot = await backend.async_write(
                self._send_command, device, param_id, value, known
            )
            self._store_settings(sn, snapshot)
            self._write_history.setdefault(sn, WriteHistory()).record(outcome)

        if not outcome.verified:
            _LOGGER.warning(
                "Local write of %s on %s did not take effect: %s",
                control_name or param_id,
                sn,
                outcome.error,
            )
            raise SettingNotWritable(
                f"{control_name or param_id} was not changed: {outcome.error}"
            )
        _LOGGER.info(
            "Local write of %s on %s verified as %s",
            control_name or param_id,
            sn,
            outcome.reported,
        )
        self.record_control_write(sn, param_id, outcome.reported or value)
        self.async_set_updated_data(self._coordinator_data())
        return ControlWriteResult(
            value=outcome.reported or value,
            transport=TRANSPORT_LOCAL,
            verified=True,
        )

    def _store_settings(self, serial: str, snapshot: SettingsSnapshot) -> None:
        """Keep a read-back and advance the control revision when it differs."""
        self._settings[serial] = snapshot
        self._settings_errors.pop(serial, None)
        self._settings_failures.pop(serial, None)
        controls, values = snapshot.template()
        self.ctrl_value_cache.setdefault(serial, {}).update(values)
        offered = frozenset(
            f"{serial}:{config['id']}" for config in controls.values()
        ) | frozenset(
            identifier
            for identifier in self._control_ids
            if not identifier.startswith(f"{serial}:")
        )
        if offered != self._control_ids:
            self._control_ids = offered
            self._control_revision += 1

    async def _refresh_settings(self, *, cycle: int) -> None:
        """Read the settings block on discovery and on its own slow cycle."""
        driver = self._driver
        if not self._control_enabled or driver is None:
            return
        backend = driver.settings
        if backend is None:
            return
        slow_cycle = cycle % LOCAL_SETTINGS_REFRESH_CYCLES == 0
        for serial, device in self._devices.items():
            if serial not in self._polled_serials:
                continue
            if cycle and not slow_cycle:
                # A device whose settings are known is only re-read on the slow
                # cycle. One that has never answered gets a bounded run of
                # immediate retries and then waits for that cycle too.
                if (
                    serial in self._settings
                    or self._settings_failures.get(serial, 0)
                    >= _MAX_SETTINGS_READ_FAILURES
                ):
                    continue
            try:
                known = (
                    self._settings[serial].enumerations
                    if serial in self._settings
                    else None
                )
                snapshot = await backend.async_read(self._send_command, device, known)
            except (TimeoutError, ProtocolError) as err:
                # Telemetry is unaffected: this only means the settings this
                # inverter reports are not known yet, so none are published.
                self._settings_errors[serial] = str(err)
                failures = self._settings_failures.get(serial, 0) + 1
                self._settings_failures[serial] = failures
                if failures == _MAX_SETTINGS_READ_FAILURES:
                    _LOGGER.warning(
                        "Local %s inverter at address %d has not answered %s "
                        "%d times, so it publishes no settings; it is asked "
                        "again every %d polls",
                        driver.key,
                        device.device_address,
                        backend.rating_command,
                        failures,
                        LOCAL_SETTINGS_REFRESH_CYCLES,
                    )
                else:
                    _LOGGER.debug(
                        "Local %s settings read failed at address %d: %s",
                        driver.key,
                        device.device_address,
                        err,
                    )
                continue
            self._store_settings(serial, snapshot)

    async def _observe_setting_registers(self, *, cycle: int) -> None:
        """Record setting registers this integration reads but never writes.

        A device that has answered none of them is asked a bounded number of
        times, because each silent read holds up the poll loop.
        """
        driver = self._driver
        if (
            not self._control_enabled
            or not isinstance(driver, SettingRegistersDriver)
            or cycle % LOCAL_SETTINGS_REFRESH_CYCLES
        ):
            return
        for serial, device in self._devices.items():
            if (
                serial not in self._polled_serials
                or self._silent_register_reads.get(serial, 0)
                >= _MAX_SETTINGS_READ_FAILURES
            ):
                continue
            registers = await driver.read_setting_registers(self._send_command, device)
            if not registers:
                continue
            known = self._setting_registers.setdefault(serial, dict.fromkeys(registers))
            for register, value in registers.items():
                previous = known[register]
                if value is None or value == previous:
                    continue
                known[register] = value
                if previous is not None:
                    self._register_changes.setdefault(
                        serial, deque(maxlen=_MAX_REGISTER_CHANGES)
                    ).append(
                        {
                            "at": datetime.now(timezone.utc).isoformat(
                                timespec="seconds"
                            ),
                            "register": register,
                            "from": previous,
                            "to": value,
                        }
                    )
            if all(value is None for value in known.values()):
                self._silent_register_reads[serial] = (
                    self._silent_register_reads.get(serial, 0) + 1
                )

    async def _async_update_data(self) -> dict[str, Any]:
        """Return pushed local data when Home Assistant requests a refresh."""
        if self._clears_on_failure and (
            not self.last_update_success or not self.connected
        ):
            raise UpdateFailed("Local telemetry is unavailable")
        if isinstance(self._driver, OptionalReadingsDriver):
            return self._coordinator_data()
        return self.data or {}

    async def _async_collector_ready(self, identity: CollectorIdentity) -> None:
        """Start a fresh discovery and poll session after identification."""
        await self._cancel_session()
        if (
            isinstance(self._driver, OptionalReadingsDriver)
            and self._identity is not None
        ):
            if self._identity != identity:
                self._devices.clear()
            self._polled_serials.clear()
            if self.last_update_success:
                self.async_set_update_error(
                    UpdateFailed("Local collector rediscovering")
                )
        self._identity = identity
        await self._announcer.stop()
        self._session_task = asyncio.create_task(
            self._run_session(identity), name="dessmonitor_local_session"
        )

    async def _async_collector_disconnected(self) -> None:
        """Mark data unavailable and resume targeted callback requests.

        The redirect waits as long as the session would. Inviting the
        collector back half a second after it dropped us is what sets the pace
        of a flap: #98's log has 195 connections in two minutes, each one a
        redirect sent the moment the last session died (#98).
        """
        current = asyncio.current_task()
        if isinstance(self._driver, OptionalReadingsDriver):
            self._polled_serials.clear()
        if self._session_task is not current:
            await self._cancel_session()
        self.async_set_update_error(UpdateFailed("Local collector disconnected"))
        await self._announcer.start(delay=self._session_restart_delay())

    async def _cancel_session(self) -> None:
        """Cancel and await the active discovery/poll task."""
        task = self._session_task
        self._session_task = None
        if task is None or task is asyncio.current_task():
            return
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task

    def _session_restart_delay(self) -> float:
        """Return how long to wait before opening a session, in seconds.

        Nothing, which is every ordinary case, until a run of sessions has
        ended without one reading. Then it doubles with the run and stops at
        ``_MAX_SESSION_RESTART_DELAY``, so a collector something else owns is
        asked about once a minute instead of once a second (#98). One reading
        clears the run, so a collector that comes back pays nothing for having
        flapped.
        """
        if self._failed_sessions < _FAILED_SESSIONS_BEFORE_SLOWING:
            return 0.0
        over = self._failed_sessions - _FAILED_SESSIONS_BEFORE_SLOWING
        # The exponent is bounded because the run is not. A collector nothing
        # else will give up on flaps for days, and ``2.0 ** 1024`` raises
        # OverflowError rather than returning something the cap could clamp:
        # the session would then fail on arithmetic instead of opening.
        return min(
            2.0 ** min(over, _MAX_RESTART_DELAY_DOUBLINGS), _MAX_SESSION_RESTART_DELAY
        )

    async def _run_session(self, identity: CollectorIdentity) -> None:
        """Discover a supported read-only driver and poll until disconnected.

        A session that reads nothing counts towards the restart delay however
        it ends, cancellation included. Counting only the ConnectionError left
        the delay unable to grow in the one case it exists for: the collector
        drops us while the session is still waiting out its delay, which
        cancels it from the disconnect callback before it has raised anything
        of its own (#98).
        """
        self._session_read_something = False
        try:
            delay = self._session_restart_delay()
            if delay:
                _LOGGER.debug(
                    "Waiting %.0f seconds before opening another local session; "
                    "%d in a row have ended without a reading",
                    delay,
                    self._failed_sessions,
                )
                await asyncio.sleep(delay)
            await self._serve_collector(identity)
        except asyncio.CancelledError:
            raise
        except ConnectionError as err:
            # The server has already reported why the session ended, and a
            # collector that is being taken away ends one every fraction of a
            # second: #98 carried 578 of each line in six minutes. Saying this
            # one at debug costs nothing - the restart is the only outcome a
            # ConnectionError has here.
            _LOGGER.debug("Restarting the local collector session: %s", err)
            await self._server.disconnect()
        except Exception as err:  # pylint: disable=broad-except
            _LOGGER.error("Local inverter session failed: %s", err)
            self.async_set_update_error(UpdateFailed(str(err)))
            await self._server.disconnect()
        finally:
            if not self._session_read_something:
                self._failed_sessions += 1

    async def _serve_collector(self, identity: CollectorIdentity) -> None:
        """Discover once, then poll, retrying while the collector answers.

        An inverter that stops answering is not a collector that has gone
        away. Dropping the tunnel for a silence the collector can prove it is
        not responsible for costs a full UDP callback, reconnection and
        rediscovery, and local telemetry is unavailable for all of it (#53).
        """
        self._silence_started = None
        discovered = False
        while True:
            try:
                if not discovered:
                    await self._discover(identity)
                    discovered = True
                await self._poll_loop()
                return
            except InverterSilent as err:
                retry_in = await self._handle_silent_tunnel(err)
                await asyncio.sleep(retry_in)

    async def _handle_silent_tunnel(self, err: Exception) -> float:
        """Keep a proven-alive collector, and return how long to wait.

        Raises ``ConnectionError`` when the collector cannot answer for itself
        or the silence outlives its grace, which restarts the session the way
        every earlier release did.
        """
        if not await self._server.async_probe_liveness():
            raise ConnectionError(
                "the local collector stopped answering its own heartbeat"
            ) from err
        now = asyncio.get_running_loop().time()
        if self._silence_started is None:
            self._silence_started = now
            _LOGGER.warning(
                "%s, while the collector itself still answers. Retrying over the "
                "existing connection for up to %.0f seconds before reconnecting",
                err,
                _SILENT_TUNNEL_GRACE,
            )
        silent_for = now - self._silence_started
        if silent_for >= _SILENT_TUNNEL_GRACE:
            raise ConnectionError(
                f"the inverter answered nothing for {silent_for:.0f} seconds; "
                "reconnecting for a fresh discovery"
            ) from err
        self.async_set_update_error(UpdateFailed(str(err)))
        # Back off with the length of this silence rather than from a counter,
        # so each new silence starts at the configured interval again.
        return min(
            max(1.0, float(self._poll_interval), silent_for), _MAX_RETRY_INTERVAL
        )

    def _note_inverter_answered(self) -> None:
        """Close an open silence window, so the next one starts its own grace."""
        self._last_poll_at = monotonic()
        # This session has produced a reading, so it is not one of the empty
        # ones the restart delay counts (#98).
        self._failed_sessions = 0
        self._session_read_something = True
        if self._silence_started is None:
            return
        _LOGGER.info(
            "Local inverter resumed answering after %.0f seconds",
            asyncio.get_running_loop().time() - self._silence_started,
        )
        self._silence_started = None

    async def _discover(self, identity: CollectorIdentity) -> None:
        """Probe registered read-only drivers and discover unique devices.

        A collector that drops its tunnel reconnects and rediscovers. Naming
        the driver that last worked keeps a flapping collector from paying for
        a full blind probe on every reconnect, which is time spent with no
        local telemetry at all.
        """
        probe = ProbeDiagnostics()
        self._probe = probe
        try:
            driver, devices = await discover_supported_devices(
                self._send_command,
                diagnostics=probe,
                collector_product_number=identity.product_number,
                configured_device_code=int(
                    self._entry_data.get(
                        CONF_LOCAL_DEVICE_CODE, DEFAULT_LOCAL_DEVICE_CODE
                    )
                ),
                reported_device_code=identity.reported_device_code,
                max_address=_MAX_DEVICE_ADDRESS,
                device_address=self._device_address,
                preferred_driver_key=self._driver.key if self._driver else None,
            )
        except (TimeoutError, ProtocolError) as err:
            self._failed_probe = probe
            raise InverterSilent(str(err)) from err
        if isinstance(driver, OptionalReadingsDriver) and identity == self._identity:
            for device in devices:
                previous = self._devices.get(device.serial)
                if previous is not None:
                    driver.restore_optional(device, previous)
        self._driver = driver
        self._devices = {device.serial: device for device in devices}
        self._polled_serials.clear()
        self._device_code = devices[0].transport_device_code
        for device in devices:
            # A driver that maps its inverters onto a cloud devcode profile
            # reports that code; PI30 and P17 have none, so they report the
            # collector's tunnel code and the devcode table has nothing to
            # say about it (#86).
            if device.entity_device_code == device.transport_device_code:
                note_local_transport_devcode(device.entity_device_code)
        _LOGGER.info(
            "Local mode discovered %d inverter(s) using %s (tunnel code %d)",
            len(self._devices),
            driver.key,
            self._device_code,
        )

        successful = await self._poll_once(cycle=0)
        if not successful:
            raise InverterSilent(
                "Inverter discovery succeeded but status polling failed"
            )
        self._note_inverter_answered()
        await self._refresh_settings(cycle=0)
        self.async_set_updated_data(self._coordinator_data())
        await self._observe_setting_registers(cycle=0)

    async def _poll_loop(self) -> None:
        """Poll fast data continuously and slower data on deterministic cycles."""
        cycle = 1
        failures = 0
        while self._server.connected:
            started = asyncio.get_running_loop().time()
            successful = await self._poll_once(cycle=cycle)

            if successful:
                failures = 0
                self._note_inverter_answered()
                await self._refresh_settings(cycle=cycle)
                self.async_set_updated_data(self._coordinator_data())
                await self._observe_setting_registers(cycle=cycle)
                await self._poll_optional(now=started)
            else:
                failures += 1
                if isinstance(self._driver, OptionalReadingsDriver):
                    retained = self._coordinator_data(retained_only=True)
                    changed = self.data != retained
                    self.data = retained
                    if self.last_update_success:
                        self.async_set_update_error(UpdateFailed("Local poll failed"))
                    elif changed:
                        self.async_update_listeners()
                elif failures == 1 and self._clears_on_failure:
                    self.async_set_updated_data({})
                if failures >= 3:
                    # Whether the collector is also gone is decided by its own
                    # heartbeat, not by this silence.
                    raise InverterSilent(
                        "Local inverter stopped answering status requests"
                    )

            cycle += 1
            elapsed = asyncio.get_running_loop().time() - started
            await asyncio.sleep(max(0.1, self._poll_interval - elapsed))

    async def _poll_optional(self, *, now: float) -> None:
        """Poll slower readings after publishing the core sample."""
        driver = self._driver
        if not isinstance(driver, OptionalReadingsDriver):
            return
        task = self._session_task
        for serial in tuple(self._polled_serials):
            device = self._devices.get(serial)
            if device is None:
                continue
            session = self._server.session_facts
            if (
                not session["connected"]
                or session.get("confirmed_late")
                or session.get("requests_in_flight")
            ):
                break

            def current() -> bool:
                return all(
                    (
                        self.connected,
                        not self._shutdown_requested,
                        self._session_task is task,
                        self._driver is driver,
                        self._devices.get(serial) is device,
                        serial in self._polled_serials,
                    )
                )

            async def send(request: bytes, code: int, address: int) -> bytes:
                if not current():
                    raise ConnectionError("Optional poll session ended")
                response = await self._send_command(request, code, address)
                if not current():
                    raise ConnectionError("Optional poll session ended")
                return response

            changed = await driver.poll_optional(
                send, device, now=now, poll_interval=self._poll_interval
            )
            if not current():
                break
            if changed:
                self.async_set_updated_data(self._coordinator_data())
                self._schedule_optional_expiry()

    async def _poll_once(self, *, cycle: int) -> bool:
        """Poll all devices through their selected read-only driver."""
        driver = self._driver
        if driver is None:
            raise ConnectionError("local inverter driver has not been discovered")
        polled_serials: set[str] = set()
        for device in self._devices.values():
            try:
                values = await driver.poll(self._send_command, device, cycle=cycle)
            except (TimeoutError, ProtocolError) as err:
                _LOGGER.debug(
                    "Local %s poll failed at address %d: %s",
                    driver.key,
                    device.device_address,
                    err,
                )
                continue
            if _driver_policy(device).whole_snapshot:
                device.values = values
            else:
                device.values.update(values)
            polled_serials.add(device.serial)
        self._polled_serials = polled_serials
        return bool(polled_serials)

    async def _send_command(
        self, payload: bytes, device_code: int, device_address: int
    ) -> bytes:
        """Adapt the collector server to the shared discovery interface."""
        return await self._server.send_command(
            payload,
            device_code=device_code,
            device_address=device_address,
        )

    def diagnostics(self) -> dict[str, Any]:
        """Return payload-free evidence about this local transport.

        Everything here was already in memory and reached nothing but the
        debug log, which is what #63 names as the highest-value gap in the
        download: the local-mode threads are the expensive ones, and they are
        expensive because this had to be reconstructed from a reporter's logs.
        """
        now = monotonic()
        facts: dict[str, Any] = {
            "poll_interval_seconds": self._poll_interval,
            "driver": self.driver_key,
            "tunnel_device_code": self._device_code,
            "control_enabled": self._control_enabled,
            "configured_device_address": self._device_address,
            "seconds_since_a_successful_poll": (
                None if self._last_poll_at is None else round(now - self._last_poll_at)
            ),
            # Set while the collector answers for itself and the inverter
            # behind it does not, which is a different fault from a dropped
            # session and was reported as one before #53.
            "inverter_silent": self._silence_started is not None,
            "session": self._server.session_facts,
            "devices": {
                serial: {
                    # Queries this driver has stopped sending for this
                    # inverter, and the optional ones it has seen fail. "My
                    # PV2 sensors stopped" is answered by these two and by
                    # nothing else in the file (#63).
                    "disabled_queries": sorted(device.disabled_queries),
                    "optional_query_failures": dict(device.optional_query_failures),
                    "protocol": device.driver_key,
                    "collector_address": device.collector_address,
                    "device_address": device.device_address,
                    "address_verified": device.address_verified,
                    "settings_error": self._settings_errors.get(serial),
                    "polled": serial in self._polled_serials,
                }
                for serial, device in sorted(self._devices.items())
            },
        }
        for serial, registers in self._setting_registers.items():
            if serial in facts["devices"]:
                facts["devices"][serial]["setting_registers"] = {
                    "values": {str(key): value for key, value in registers.items()},
                    "changes": list(self._register_changes.get(serial, ())),
                }
        if self._probe is not None:
            facts["discovery"] = self._probe.as_dict()
        if self._failed_probe is not None and self._failed_probe is not self._probe:
            facts["last_failed_discovery"] = self._failed_probe.as_dict()
        return facts

    def hybrid_data(self) -> dict[str, Any]:
        """Overlay verified optional readings independently of transport health."""
        if isinstance(self._driver, OptionalReadingsDriver):
            return self._coordinator_data(
                retained_only=not self.last_update_success, include_held=True
            )
        return (
            self.data
            if self.last_update_success and isinstance(self.data, dict)
            else {}
        )

    def _cancel_optional_expiry(self) -> None:
        if self._optional_expiry_handle is not None:
            self._optional_expiry_handle.cancel()
            self._optional_expiry_handle = None

    def _schedule_optional_expiry(self) -> None:
        self._cancel_optional_expiry()
        if self._shutdown_requested or not isinstance(
            self._driver, OptionalReadingsDriver
        ):
            return
        deadlines = [
            deadline
            for device in self._devices.values()
            if (deadline := self._driver.next_optional_expiry(device)) is not None
        ]
        if deadlines:
            self._optional_expiry_handle = asyncio.get_running_loop().call_later(
                max(0, min(deadlines) - monotonic()), self._expire_optional_readings
            )

    def _expire_optional_readings(self) -> None:
        if self._shutdown_requested:
            return
        self._schedule_optional_expiry()
        if self.last_update_success:
            self.data = self._coordinator_data()
        # Wake hybrid even during an outage, without clearing the transport error.
        self.async_update_listeners()

    def _coordinator_data(
        self, *, retained_only: bool = False, include_held: bool = False
    ) -> dict[str, Any]:
        """Convert local state to the integration's stable coordinator schema."""
        if self._identity is None or self._device_code is None:
            return {}
        result: dict[str, Any] = {}
        timestamp = datetime.now(timezone.utc).isoformat()
        for device in self._devices.values():
            timestamps = device.metadata.get("sample_timestamps", {})
            values = device.values
            optional_only = False
            held = {}
            driver = driver_for(device.driver_key)
            if isinstance(driver, OptionalReadingsDriver):
                retained, retained_timestamps = driver.retained_readings(device)
                if include_held:
                    held = {
                        title: sample
                        for title, sample in device.metadata.get(
                            "optional_history", {}
                        ).items()
                        if title in driver.optional_titles and title not in retained
                    }
                optional_only = (
                    retained_only or device.serial not in self._polled_serials
                )
                if optional_only:
                    values, timestamps = retained, retained_timestamps
                    if not values and not held:
                        continue
                else:
                    values = {
                        title: value
                        for title, value in values.items()
                        if title not in driver.optional_titles
                    }
                    values.update(retained)
            elif device.serial not in self._polled_serials:
                continue
            points = [
                {
                    "title": title,
                    "val": value,
                    "unit": sensor_unit(title),
                    **(
                        {
                            "sample_source": "Local",
                            "sample_timestamp": timestamps.get(
                                title,
                                (
                                    device.metadata.get(
                                        "firmware_sample_timestamp", timestamp
                                    )
                                    if title == "Software version"
                                    else timestamp
                                ),
                            ),
                        }
                        if _driver_policy(device).sample_provenance
                        else {}
                    ),
                    **(
                        {"qed_day": device.pv_energy_day.isoformat()}
                        if title == PV_ENERGY_TODAY and device.pv_energy_day
                        else {}
                    ),
                }
                for title, value in sorted(values.items())
                if resolve_sensor_key(title) is not None
            ]
            points.append(
                {
                    "title": "Timestamp",
                    "val": timestamps.get("PV Power")
                    or max(timestamps.values(), default=timestamp),
                    "unit": "",
                }
            )
            points.append({"title": "Data Source", "val": "Local", "unit": ""})
            result[device.serial] = {
                "collector": {
                    "pn": self._identity.product_number,
                    "ip": self._identity.peer_ip,
                    "fireware": "Local",
                },
                "device": {
                    "sn": device.serial,
                    "alias": f"Local Inverter {device.device_address}",
                    "devcode": device.entity_device_code,
                    "devaddr": device.device_address,
                    "model": device.model,
                    "firmware": device.firmware,
                    "connection_type": "local",
                    "local_protocol": device.driver_key,
                    "local_tunnel_device_code": device.transport_device_code,
                    "local_collector_address": device.collector_address,
                    "local_address_verified": device.address_verified,
                },
                "data": points,
                **({"held_optional": held} if held else {}),
                **(
                    {"retained_only": True, "skip_reading_freshness": True}
                    if optional_only
                    else {}
                ),
            }
        return result
