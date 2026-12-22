"""Small driver boundary for local inverter protocols.

The coordinator owns connection lifecycle and scheduling; drivers own only
protocol detection, validation, and value decoding. New collector/inverter
families can therefore be added without duplicating network or HA logic.

A driver may also carry a ``settings`` backend, which is what makes local
writes possible for its protocol. The two ASCII protocols have one: their
setters are named commands the inverter acknowledges and then reports back,
so a write can be verified. The Modbus driver has ``None``, because a holding
register is addressed by number and no vendor register map for this family has
been obtained; see ``modbus.py``.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from time import monotonic
from types import SimpleNamespace
from typing import Any, Protocol, runtime_checkable

from . import felicity
from .diagnostics import ProbeDiagnostics, failure_reason
from .discovery import DiscoveryError, discover_p17, query_p17
from .pi30 import PV_ENERGY_TODAY, discover_pi30, query_pi30
from .profile import CommandNotSupported
from .protocol import P17_DEFAULT_DEVCODE, ProtocolError
from .smg import (
    LEGACY_REGISTER_MAP,
    SMG_CLOUD_DEVICE_CODE,
    SMG_PROTOCOL,
    SMG_REPORTED_COLLECTOR_CODES,
    SmgRoute,
    discover_smg,
    poll_smg,
    read_setting_registers,
)
from .smg_protocol4 import PROTOCOL4_CLOUD_DEVICE_CODE
from .writer import P17SettingsBackend, Pi30SettingsBackend, SettingsBackend

SendCommand = Callable[[bytes, int, int], Awaitable[bytes]]

P17_PROTOCOL = "p17"
_LOGGER = logging.getLogger(__name__)

try:
    from homeassistant.util import dt as dt_util
except ImportError:
    # tools/cli loads this package without Home Assistant. Inside Home Assistant
    # its configured time zone decides the QED day, so it is never replaced.
    dt_util = SimpleNamespace(  # type: ignore[assignment]
        now=lambda: datetime.now().astimezone(),
        utcnow=lambda: datetime.now(timezone.utc),
    )


@dataclass(slots=True)
class LocalDevice:
    """Protocol-neutral description and runtime state for one inverter."""

    driver_key: str
    transport_device_code: int
    collector_address: int
    device_address: int
    entity_device_code: int
    serial: str
    model: str
    firmware: str
    metadata: dict[str, Any] = field(default_factory=dict)
    values: dict[str, Any] = field(default_factory=dict)
    disabled_queries: set[str] = field(default_factory=set)
    optional_query_failures: dict[str, int] = field(default_factory=dict)
    address_verified: bool = True
    pv_energy_day: date | None = None
    next_pv_energy_poll: float = 0.0


@dataclass(frozen=True)
class ReadingPolicy:
    """What a driver's readings mean when they stop arriving, and who they are.

    Every field defaults to the answer the PI30, PI18/P17 and SMG drivers
    want, so a driver states only where it differs - and the defaults are the
    conservative ones, because each is a policy rather than a detail and
    getting one wrong is visible on a dashboard. Holding a reading the
    inverter has not confirmed is what put a stale state of charge on a
    dashboard in #99; clearing one the inverter is still reporting would be
    the same mistake the other way round.
    """

    #: Whether one poll carries the device's whole reading set, so a reading
    #: missing from it is gone rather than unchanged. The default merges each
    #: poll into the last, which is what a driver asking one command per
    #: reading needs: a single failed inquiry must not retire the rest.
    whole_snapshot: bool = False

    #: Whether a reading is only true while the link is up, so a transport
    #: failure clears the entry instead of retaining its last sample. The
    #: default retains, and reports the silence after three rounds.
    clears_on_failure: bool = False

    #: Whether the driver dates each sample it returns, as
    #: ``sample_timestamp`` and ``sample_source`` on every point. Where it
    #: does, the cloud's own points are dated too, or a merge would mix dated
    #: readings with undated ones and the entity could not say which it held.
    sample_provenance: bool = False

    #: Whether a reading the driver could not determine is omitted rather
    #: than published empty, letting the cloud's value show through. Set
    #: where a register legitimately has no value - a grid status with no
    #: grid present, a charge stage while not charging.
    omits_undetermined_readings: bool = False

    #: Whether a local device is paired with its cloud twin by verified
    #: collector route rather than by serial or device address. Set where the
    #: driver synthesises the local serial, so it cannot equal the cloud's
    #: and the address need not either.
    matches_cloud_by_verified_route: bool = False


class LocalDriver(Protocol):
    """Interface implemented by every auditable local protocol driver."""

    key: str
    #: Set only where a write can be acknowledged and then read back.
    settings: SettingsBackend | None
    #: How this protocol's readings are handled; see ``ReadingPolicy``.
    policy: ReadingPolicy

    async def discover(
        self,
        send: SendCommand,
        *,
        collector_product_number: str,
        configured_device_code: int,
        reported_device_code: int,
        max_address: int,
        device_address: int = 0,
    ) -> tuple[LocalDevice, ...]:
        """Return verified devices or raise when this protocol does not match."""

    async def poll(
        self, send: SendCommand, device: LocalDevice, *, cycle: int
    ) -> dict[str, Any]:
        """Return one validated telemetry update."""


@runtime_checkable
class OptionalReadingsDriver(LocalDriver, Protocol):
    """A driver with separately polled, expiring measurements."""

    optional_titles: tuple[str, ...]

    async def poll_optional(
        self, send: SendCommand, device: LocalDevice, *, now: float, poll_interval: int
    ) -> bool: ...

    def retained_readings(
        self, device: LocalDevice
    ) -> tuple[dict[str, Any], dict[str, str]]: ...

    def next_optional_expiry(self, device: LocalDevice) -> float | None: ...

    def restore_optional(self, device: LocalDevice, previous: LocalDevice) -> None: ...


@runtime_checkable
class SettingRegistersDriver(LocalDriver, Protocol):
    """A driver that can read setting registers it does not write."""

    async def read_setting_registers(
        self, send: SendCommand, device: LocalDevice
    ) -> dict[int, int | None]: ...


class P17Driver:
    """PI18/P17 ASCII driver, with verified setting writes."""

    key = P17_PROTOCOL
    settings: SettingsBackend | None = P17SettingsBackend()
    policy = ReadingPolicy()

    async def discover(
        self,
        send: SendCommand,
        *,
        collector_product_number: str,
        configured_device_code: int,
        reported_device_code: int,
        max_address: int,
        device_address: int = 0,
    ) -> tuple[LocalDevice, ...]:
        # 2376 and tunnel code 1 are SMG hints, not P17 tunnel codes.
        p17_configured = (
            0
            if configured_device_code in (1, SMG_CLOUD_DEVICE_CODE)
            else configured_device_code
        )
        p17_reported = 0 if reported_device_code == 1 else reported_device_code
        result = await discover_p17(
            send,
            collector_product_number=collector_product_number,
            configured_device_code=p17_configured,
            reported_device_code=p17_reported,
            max_address=max_address,
            device_address=device_address,
        )
        devices: list[LocalDevice] = []
        for inverter in result.inverters:
            model = str(inverter.metadata.get("GMN", "Local inverter"))
            rated_power = inverter.metadata.get("rated_output_power")
            rated_voltage = inverter.metadata.get("rated_battery_voltage")
            ratings = "/".join(
                part
                for part in (
                    f"{rated_power}W" if rated_power else "",
                    f"{rated_voltage:g}V" if rated_voltage else "",
                )
                if part
            )
            if ratings:
                model = f"{model} ({ratings})"
            device = LocalDevice(
                driver_key=self.key,
                transport_device_code=result.device_code,
                collector_address=inverter.collector_address,
                address_verified=inverter.collector_address != 255,
                device_address=inverter.address,
                entity_device_code=result.device_code,
                serial=inverter.serial,
                model=model,
                firmware=str(inverter.metadata.get("VFW", "")),
                metadata=dict(inverter.metadata),
            )
            try:
                device.values.update(await self.poll(send, device, cycle=0))
            except TimeoutError:
                # Identification is already complete here: PI, ID, VFW and
                # PIRI all parsed as P17. A status query that times out is
                # evidence about the inverter's link, not about which protocol
                # the collector speaks, so rejecting the driver for one threw
                # away an identified inverter, spent every remaining driver's
                # timeouts, and reported "no supported read-only local
                # protocol was identified" with nine successful P17 queries in
                # the same line (#53). The coordinator polls again straight
                # away and reports a status-only failure as what it is.
                _LOGGER.debug(
                    "Local p17 status poll timed out at inverter address %d "
                    "during discovery; keeping the identified inverter",
                    device.device_address,
                )
            devices.append(device)
        return tuple(devices)

    async def poll(
        self, send: SendCommand, device: LocalDevice, *, cycle: int
    ) -> dict[str, Any]:
        values: dict[str, Any] = {}
        successful_primary = False
        protocol_id = str(device.metadata.get("PI", "17"))
        commands = ["GS", "MOD"]
        if protocol_id == "17" and cycle and cycle % 6 == 0:
            commands.append("GS2")
        if cycle and cycle % 12 == 0:
            commands.append("ET")

        for command in commands:
            if command in device.disabled_queries:
                continue
            try:
                result = await query_p17(
                    send,
                    device.transport_device_code,
                    device.device_address,
                    command,
                    collector_address=device.collector_address,
                    protocol_id=protocol_id,
                )
            except CommandNotSupported:
                device.disabled_queries.add(command)
                continue
            except (TimeoutError, ProtocolError):
                if command == "GS":
                    raise
                continue
            values.update(result)
            successful_primary |= command == "GS"
        if not successful_primary:
            raise ProtocolError("P17 primary status query did not succeed")
        return values


class SmgModbusDriver:
    """Read-only SMG Modbus RTU driver.

    No setting writes: the one published register document stops short of
    options some of these inverters offer, and a wrong register is a changed
    setting on someone's inverter. The two priority registers are read for the
    diagnostics download so that owners can confirm them (#120).
    """

    key = SMG_PROTOCOL
    settings: SettingsBackend | None = None
    policy = ReadingPolicy()

    async def discover(
        self,
        send: SendCommand,
        *,
        collector_product_number: str,
        configured_device_code: int,
        reported_device_code: int,
        max_address: int,
        device_address: int = 0,
    ) -> tuple[LocalDevice, ...]:
        discovered = await discover_smg(
            send,
            collector_product_number=collector_product_number,
            configured_device_code=configured_device_code,
            reported_device_code=reported_device_code,
            max_address=max_address,
            device_address=device_address,
        )
        for item in discovered:
            _LOGGER.info(
                "Local Modbus register layout %d read with the %s map at "
                "inverter address %d",
                item.route.protocol_number,
                item.route.selected_map,
                item.route.slave_address,
            )
        return tuple(
            LocalDevice(
                driver_key=self.key,
                transport_device_code=item.route.device_code,
                collector_address=item.route.collector_address,
                device_address=item.route.slave_address,
                entity_device_code=(
                    SMG_CLOUD_DEVICE_CODE
                    if item.route.selected_map == LEGACY_REGISTER_MAP
                    # Every layout in the 2024 document shares one reading
                    # vocabulary, which is the one devcode 6544 names.
                    else PROTOCOL4_CLOUD_DEVICE_CODE
                ),
                serial=item.serial,
                model=item.model,
                firmware=item.firmware,
                metadata=dict(item.metadata),
                values=dict(item.initial_values),
            )
            for item in discovered
        )

    async def poll(
        self, send: SendCommand, device: LocalDevice, *, cycle: int
    ) -> dict[str, Any]:
        return await poll_smg(send, self._route(device), include_status=cycle % 6 == 0)

    async def read_setting_registers(
        self, send: SendCommand, device: LocalDevice
    ) -> dict[int, int | None]:
        return await read_setting_registers(send, self._route(device))

    @staticmethod
    def _route(device: LocalDevice) -> SmgRoute:
        return SmgRoute(
            device.transport_device_code,
            device.collector_address,
            device.device_address,
            int(device.metadata.get("layout_code", 0)),
            str(device.metadata.get("register_map", "")),
        )


class Pi30Driver:
    """Standard PI30 driver; never selected from a cloud family hint."""

    key = "pi30"
    settings: SettingsBackend | None = Pi30SettingsBackend()
    policy = ReadingPolicy()

    async def discover(
        self,
        send: SendCommand,
        *,
        collector_product_number: str,
        configured_device_code: int,
        reported_device_code: int,
        max_address: int,
        device_address: int = 0,
    ) -> tuple[LocalDevice, ...]:
        result = await discover_pi30(
            send,
            collector_product_number=collector_product_number,
            configured_device_code=(
                0
                if configured_device_code in (1, SMG_CLOUD_DEVICE_CODE)
                else configured_device_code
            ),
            reported_device_code=(
                0 if reported_device_code == 1 else reported_device_code
            ),
            max_address=max_address,
            device_address=device_address,
        )
        return tuple(
            LocalDevice(
                driver_key=self.key,
                transport_device_code=result.device_code,
                collector_address=item.collector_address,
                device_address=item.address,
                entity_device_code=result.device_code,
                serial=item.serial,
                model="PI30 inverter",
                firmware=str(item.metadata.get("VFW", "")),
                metadata=dict(item.metadata),
                values=dict(item.values),
                address_verified=item.collector_address != 255,
            )
            for item in result.inverters
        )

    async def poll(
        self, send: SendCommand, device: LocalDevice, *, cycle: int
    ) -> dict[str, Any]:
        values = await query_pi30(
            send,
            device.transport_device_code,
            device.collector_address,
            device.device_address,
            "QPIGS",
        )
        # Extended 21-field QPIGS contains PV1 power on this protocol variant.
        # Only publish the separate PV powers when the PV2 inquiry succeeds;
        # otherwise leave the cloud measurements available for hybrid fallback.
        for title in (
            "PV1 Charger Power",
            "PV2 Charger Power",
            "PV2 Charger Current",
            "PV2 Voltage",
            "PV Total Charger Power",
        ):
            device.values.pop(title, None)
        qpigs2_failures = device.optional_query_failures.get("QPIGS2", 0)
        # Silence is inconclusive: after three failed attempts, probe every
        # twelfth cycle so a recovered inverter can regain live PV2 readings.
        if (
            "PV Charge Power" in values
            and "QPIGS2" not in device.disabled_queries
            and (qpigs2_failures < 3 or cycle % 12 == 0)
        ):
            try:
                pv2 = await query_pi30(
                    send,
                    device.transport_device_code,
                    device.collector_address,
                    device.device_address,
                    "QPIGS2",
                )
            except CommandNotSupported:
                device.disabled_queries.add("QPIGS2")
            except (TimeoutError, ProtocolError):
                device.optional_query_failures["QPIGS2"] = min(qpigs2_failures + 1, 3)
            else:
                device.optional_query_failures.pop("QPIGS2", None)
                # Keep the generic key for existing single-PV PI30 entities.
                pv1_power = values["PV Charge Power"]
                pv2_power = pv2["PV2 Charger Power"]
                values.update(pv2)
                values["PV1 Charger Power"] = pv1_power
                # The array's own total, in watts. Until 3.0.0 this was
                # published as "outpower", which is the cloud's figure for
                # the AC output and not the strings at all (#75).
                values["PV Total Charger Power"] = pv1_power + pv2_power
        if "QMOD" not in device.disabled_queries:
            try:
                values.update(
                    await query_pi30(
                        send,
                        device.transport_device_code,
                        device.collector_address,
                        device.device_address,
                        "QMOD",
                    )
                )
            except CommandNotSupported:
                device.disabled_queries.add("QMOD")
            except (TimeoutError, ProtocolError):
                pass
        # Probe the extended PI30 variant that implements the Axpert MAX
        # inquiries. Keep the optional energy read off the fast poll cadence.
        if "PV Charge Power" in values:
            values.update(await self._poll_pv_energy(send, device))
        else:
            device.values.pop(PV_ENERGY_TODAY, None)
        return values

    async def _poll_pv_energy(
        self, send: SendCommand, device: LocalDevice
    ) -> dict[str, Any]:
        today = dt_util.now().date()
        if device.pv_energy_day != today:
            device.values.pop(PV_ENERGY_TODAY, None)
        if "QED" in device.disabled_queries or monotonic() < device.next_pv_energy_poll:
            return {}
        try:
            values = await query_pi30(
                send,
                device.transport_device_code,
                device.collector_address,
                device.device_address,
                f"QED{today:%Y%m%d}",
            )
        except CommandNotSupported:
            device.disabled_queries.add("QED")
        except (TimeoutError, ProtocolError):
            device.next_pv_energy_poll = monotonic() + 300
        else:
            device.next_pv_energy_poll = monotonic() + 60
            if dt_util.now().date() == today:
                device.pv_energy_day = today
                return values
        device.values.pop(PV_ENERGY_TODAY, None)
        return {}


class FelicityDriver:
    """IVEM5048 on the hardware-verified Eybond route."""

    key = felicity.DRIVER_KEY
    settings: SettingsBackend | None = None
    optional_titles = ("BMS State of Charge", "Load Percent")

    # One read of the documented block is the whole sample, and the sample is
    # only true while the link is up: every figure is read live off the
    # inverter rather than carried by a collector, so there is no sense in
    # which a retained one is still the inverter's answer. Several registers
    # legitimately have no value - the grid status with no grid present, the
    # charge stage while not charging - and those are omitted so the cloud's
    # own figure shows through instead of an empty reading. The local serial
    # is synthesised from the collector's product number, so it cannot equal
    # the cloud's and the pairing is made on the verified route.
    policy = ReadingPolicy(
        whole_snapshot=True,
        clears_on_failure=True,
        sample_provenance=True,
        omits_undetermined_readings=True,
        matches_cloud_by_verified_route=True,
    )

    async def discover(
        self,
        send: SendCommand,
        *,
        collector_product_number: str,
        configured_device_code: int,
        reported_device_code: int,
        max_address: int,
        device_address: int = 0,
    ) -> tuple[LocalDevice, ...]:
        if (
            configured_device_code or reported_device_code
        ) != felicity.TUNNEL_CODE or device_address not in (0, felicity.ADDRESS):
            return ()
        if await felicity.read(send, 0xF800, 2) != felicity.IDENTITY:
            return ()
        (version,) = await felicity.read(send, 0xF80B, 1)
        major, minor = divmod(version, 1000)
        firmware = "" if version == 0xFFFF else f"{major}.{minor:03d}"
        return (
            LocalDevice(
                driver_key=self.key,
                transport_device_code=felicity.TUNNEL_CODE,
                collector_address=felicity.ADDRESS,
                device_address=felicity.ADDRESS,
                entity_device_code=2490,
                serial=f"{collector_product_number}-{felicity.ADDRESS}",
                model="Felicity Solar IVEM5048",
                firmware=firmware,
                metadata={"firmware_sample_timestamp": dt_util.utcnow().isoformat()},
            ),
        )

    async def poll(
        self,
        send: SendCommand,
        device: LocalDevice,
        *,
        cycle: int,
    ) -> dict[str, Any]:
        timestamps: dict[str, str] = {}

        def discard_soc() -> None:
            self._discard_optional(device, "BMS State of Charge")

        try:
            values = await felicity.read_telemetry(
                send,
                timestamps=timestamps,
                on_battery_disconnected=discard_soc,
            )
        except (OSError, ProtocolError, asyncio.CancelledError):
            # Withdraw core data even when the session ends mid-sample.
            device.values, device.metadata["sample_timestamps"] = (
                self.retained_readings(device)
            )
            raise
        retained, retained_timestamps = self.retained_readings(device)
        values.update(retained)
        timestamps.update(retained_timestamps)
        if device.firmware:
            values["Software version"] = device.firmware
            timestamps["Software version"] = device.metadata[
                "firmware_sample_timestamp"
            ]
        device.metadata["sample_timestamps"] = timestamps
        return values

    @staticmethod
    def _discard_optional(device: LocalDevice, title: str) -> bool:
        device.metadata.get("sample_timestamps", {}).pop(title, None)
        device.metadata.get("optional_deadlines", {}).pop(title, None)
        held = device.metadata.get("optional_history", {}).pop(title, None)
        return device.values.pop(title, None) is not None or held is not None

    def retained_readings(
        self, device: LocalDevice
    ) -> tuple[dict[str, Any], dict[str, str]]:
        """Project optional readings that are still within their receipt deadlines."""
        values: dict[str, Any] = {}
        timestamps: dict[str, str] = {}
        measured = device.metadata.get("sample_timestamps", {})
        deadlines = device.metadata.get("optional_deadlines", {})
        now = monotonic()
        for title in self.optional_titles:
            if (
                title in measured
                and title in device.values
                and deadlines.get(title, 0) > now
            ):
                values[title] = device.values[title]
                timestamps[title] = measured[title]
        return values, timestamps

    def next_optional_expiry(self, device: LocalDevice) -> float | None:
        _, timestamps = self.retained_readings(device)
        if not timestamps:
            return None
        deadlines = device.metadata["optional_deadlines"]
        return min(deadlines[title] for title in timestamps)

    @staticmethod
    def same_route(device: LocalDevice, previous: LocalDevice) -> bool:
        """Match the verified Felicity route within the same identified collector."""

        def route(value: LocalDevice) -> tuple[str, str, str, str, int, int, int, int]:
            return (
                value.serial,
                value.driver_key,
                value.model,
                value.firmware,
                value.transport_device_code,
                value.entity_device_code,
                value.collector_address,
                value.device_address,
            )

        return (
            device.address_verified
            and previous.address_verified
            and route(device) == route(previous)
        )

    def restore_optional(self, device: LocalDevice, previous: LocalDevice) -> None:
        """Carry eligible timestamps and deadlines onto the same verified route."""
        if not self.same_route(device, previous):
            return
        values, timestamps = self.retained_readings(previous)
        device.metadata["optional_history"] = previous.metadata.get(
            "optional_history", {}
        ).copy()
        if due := previous.metadata.get("optional_due"):
            device.metadata["optional_due"] = due.copy()
        device.values.update(values)
        device.metadata["sample_timestamps"] = timestamps
        device.metadata["optional_deadlines"] = {
            title: previous.metadata["optional_deadlines"][title]
            for title in timestamps
        }

    async def poll_optional(
        self, send: SendCommand, device: LocalDevice, *, now: float, poll_interval: int
    ) -> bool:
        """Read each due register once on the existing serialized core loop."""
        if device.firmware != "1.401":
            return False
        # Round to a reachable core opportunity. At slow intervals both reads
        # fit the same opportunity, in series.
        period = ((30 + poll_interval - 1) // poll_interval) * poll_interval
        if not (due := device.metadata.get("optional_due")):
            due = {
                self.optional_titles[0]: now,
                self.optional_titles[1]: now + (15 if poll_interval < 30 else 0),
            }
            device.metadata["optional_due"] = due
        changed = False
        for title, read in zip(
            self.optional_titles, (felicity.read_bms_soc, felicity.read_load_percent)
        ):
            if now < due[title]:
                continue
            if (
                title == "BMS State of Charge"
                and device.values.get("Battery Status") != "Battery connected"
            ):
                continue
            due[title] = now + period
            try:
                value = await read(send)
            except (OSError, ProtocolError):
                _LOGGER.debug("Felicity optional %s read failed", title)
                continue
            if value is None:
                changed = self._discard_optional(device, title) or changed
                continue
            stamp = dt_util.utcnow().isoformat()
            device.values[title] = value
            device.metadata["sample_timestamps"][title] = stamp
            device.metadata.setdefault("optional_deadlines", {})[title] = (
                monotonic() + 4 * period
            )
            device.metadata.setdefault("optional_history", {})[title] = (value, stamp)
            changed = True
        return changed


DRIVERS: tuple[LocalDriver, ...] = (
    P17Driver(),
    SmgModbusDriver(),
    Pi30Driver(),
    FelicityDriver(),
)


def driver_for(key: str | None) -> LocalDriver | None:
    """Return the registered driver with this key, or None.

    The coordinator stores a driver's key on each device it discovered rather
    than the driver itself, and it asks here for the policy that goes with it.
    """
    if not key:
        return None
    return next((driver for driver in DRIVERS if driver.key == key), None)


async def discover_supported_devices(
    send: SendCommand,
    *,
    collector_product_number: str,
    configured_device_code: int = 0,
    reported_device_code: int = 0,
    max_address: int = 16,
    device_address: int = 0,
    diagnostics: ProbeDiagnostics | None = None,
    preferred_driver_key: str | None = None,
) -> tuple[LocalDriver, tuple[LocalDevice, ...]]:
    """Try a bounded driver order and return the first verified protocol.

    ``preferred_driver_key`` names a driver that already worked for this
    collector. That is positive evidence about its protocol, so it is tried
    first, and if the collector then answers nothing at all the remaining
    drivers are not probed: silence says nothing about which protocol the
    collector speaks, and every further query costs another request timeout
    while local telemetry is unavailable.
    """
    drivers = list(DRIVERS)
    diagnostics = diagnostics if diagnostics is not None else ProbeDiagnostics()
    if configured_device_code in (1, SMG_CLOUD_DEVICE_CODE) or (
        configured_device_code != P17_DEFAULT_DEVCODE
        and reported_device_code in SMG_REPORTED_COLLECTOR_CODES
    ):
        drivers[0], drivers[1] = drivers[1], drivers[0]
    if preferred_driver_key is not None:
        drivers.sort(key=lambda driver: driver.key != preferred_driver_key)

    failures: list[str] = []
    _LOGGER.debug(
        "Local discovery [%s]: configured code=%d, reported code=%d, driver order=%s",
        diagnostics.probe_id,
        configured_device_code,
        reported_device_code,
        [driver.key for driver in drivers],
    )
    for driver in drivers:
        try:
            with diagnostics.capture():
                devices = await driver.discover(
                    send,
                    collector_product_number=collector_product_number,
                    configured_device_code=configured_device_code,
                    reported_device_code=reported_device_code,
                    max_address=max_address,
                    device_address=device_address,
                )
        except (TimeoutError, ProtocolError, DiscoveryError) as err:
            failures.append(
                f"{driver.key}: {_driver_failure(diagnostics, driver, err)}"
            )
            if driver.key == preferred_driver_key and diagnostics.silent:
                _LOGGER.debug(
                    "Local discovery [%s]: %s answered nothing; not probing the "
                    "remaining drivers",
                    diagnostics.probe_id,
                    driver.key,
                )
                break
            continue
        if devices:
            return driver, devices

    message, reason = _discovery_failure(diagnostics, failures)
    raise DiscoveryError(message, reason=reason)


def _driver_failure(
    diagnostics: ProbeDiagnostics, driver: LocalDriver, err: BaseException
) -> str:
    """Describe why one driver failed, preferring what the probe observed.

    ``ProtocolError`` defaults its reason to ``invalid_response``, so the
    exception alone reported a malformed frame for a driver whose queries had
    mostly timed out. What the probe recorded is reported instead, in full: a
    driver that timed out nine times and was refused once is not described by
    either outcome on its own.

    One failure is not a count of outcomes: a collector that answers and names
    a protocol variant no driver reads has identified itself, and the counts
    then say only that the queries succeeded. Reporting them alone sent the
    reporter in #76 down the devcode-support path for a collector that answered
    the layout register in 250 ms, so that message is kept and the counts
    follow it.
    """
    outcomes = diagnostics.protocol_outcomes(driver.key)
    if failure_reason(err) == "unsupported_protocol":
        if not outcomes:
            return str(err)
        counts = ", ".join(
            f"{outcome}={count}" for outcome, count in sorted(outcomes.items())
        )
        return f"{err} ({counts})"
    if not outcomes:
        return failure_reason(err)
    return ", ".join(
        f"{outcome}={count}" for outcome, count in sorted(outcomes.items())
    )


def _discovery_failure(
    diagnostics: ProbeDiagnostics, failures: list[str]
) -> tuple[str, str]:
    """Return the failure message and reason that the probe actually supports."""
    detail = (
        f"); query outcomes: {diagnostics.summary()}. Enable debug logging for "
        f"per-query diagnostics (probe {diagnostics.probe_id})"
    )
    if diagnostics.silent:
        return (
            f"the collector did not answer any of {diagnostics.attempted} probe "
            "queries, so no read-only local protocol could be identified ("
            + "; ".join(failures)
            + detail,
            "collector_silent",
        )
    return (
        "no supported read-only local protocol was identified ("
        + "; ".join(failures)
        + detail
        + f". The collector answered {diagnostics.answered} of "
        f"{diagnostics.attempted} probe queries",
        "discovery_failed",
    )
