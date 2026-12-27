"""SMG-family Modbus discovery and telemetry over the Eybond tunnel.

The register blocks and scaling follow the published ``Modbus_RTU RS232
communication protocol, Version 1.0 (Nov 2021)``. This module only reads; the
writable registers are in ``smg_settings.py``.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any

from .diagnostics import record_query
from .discovery import inverter_addresses
from .modbus import (
    ModbusError,
    build_read_holding_request,
    parse_read_holding_response,
    to_signed_16,
)
from .protocol import ProtocolError
from .smg_protocol4 import (
    PROTOCOL3_BLOCKS,
    PROTOCOL4_BLOCKS,
    decode_protocol3,
    decode_protocol4,
)

SendCommand = Callable[[bytes, int, int], Awaitable[bytes]]

SMG_PROTOCOL = "smg_modbus"
SMG_CLOUD_DEVICE_CODE = 2376
SMG_TUNNEL_DEVICE_CODE = 1
SMG_TUNNEL_COLLECTOR_ADDRESS = 0xFF
# Observed Eybond heartbeat codes for collectors tunnelling the standard SMG
# Modbus protocol. They are routing hints only; strict function-03 response
# validation is still required before the driver is selected.
SMG_REPORTED_COLLECTOR_CODES = (1, 258)

_SERIAL_START = 186
_SERIAL_COUNT = 12
_LIVE_START = 201
_LIVE_COUNT = 34

_OPERATING_MODES = {
    0: "Power On",
    1: "Standby",
    2: "Mains",
    3: "Off-Grid Mode",
    4: "Bypass",
    5: "Charging",
    6: "Fault",
}


LEGACY_REGISTER_MAP = "legacy"
PROTOCOL3_REGISTER_MAP = "protocol3"
PROTOCOL4_REGISTER_MAP = "protocol4"

# Layout codes register 184 reports that this driver has a register map for.
# Anything else is read with both maps, in the order that layout code makes
# likely, and the route is kept only if one of them decodes on the hardware;
# see ``_read_discovery_snapshot``.
_KNOWN_LAYOUTS = {
    0: LEGACY_REGISTER_MAP,
    1: LEGACY_REGISTER_MAP,
    3: PROTOCOL3_REGISTER_MAP,
    4: PROTOCOL4_REGISTER_MAP,
}

# The vendor's November 2024 document covers protocol numbers 3, 4, 5 and 6.
# Protocols 5 and 6 carry protocol 4's totalled output block, so a collector
# reporting one of those two reads the protocol-4 map first; it is still kept
# only if it decodes, because no 5 or 6 hardware has been measured here.
_PROTOCOL4_FAMILY_LAYOUTS = (5, 6)


@dataclass(frozen=True, slots=True)
class SmgRoute:
    """Exact Eybond tunnel and Modbus slave route."""

    device_code: int
    collector_address: int
    slave_address: int
    protocol_number: int = 0
    # Which register map reads this hardware. Empty means "the one this
    # layout code implies", which is what every caller that knows only the
    # code can say.
    register_map: str = ""

    @property
    def selected_map(self) -> str:
        """Return the register map to read, named rather than inferred twice."""
        if self.register_map:
            return self.register_map
        return _KNOWN_LAYOUTS.get(self.protocol_number, LEGACY_REGISTER_MAP)


def route_for(device: Any) -> SmgRoute:
    """Rebuild the route a discovered local device answers on."""
    return SmgRoute(
        device.transport_device_code,
        device.collector_address,
        device.device_address,
        int(device.metadata.get("layout_code", 0)),
        str(device.metadata.get("register_map", "")),
    )


@dataclass(frozen=True, slots=True)
class SmgDevice:
    """Read-only SMG device discovered behind a collector."""

    route: SmgRoute
    serial: str
    model: str
    firmware: str
    metadata: dict[str, Any]
    initial_values: dict[str, Any]


@dataclass(frozen=True, slots=True)
class _Field:
    register: int
    title: str
    divisor: int = 1
    signed: bool = False
    minimum: float | None = None
    maximum: float | None = None


# Canonical titles intentionally reuse this integration's existing entity keys,
# preserving entity unique IDs and recorder history in hybrid mode.
_LIVE_FIELDS = (
    _Field(202, "Grid Voltage", 10, minimum=0, maximum=300),
    _Field(203, "Grid Frequency", 100, minimum=0, maximum=70),
    _Field(204, "Grid Power", signed=True, minimum=-100_000, maximum=100_000),
    _Field(205, "Inverter Voltage", 10, minimum=0, maximum=300),
    _Field(206, "Inverter Current", 10, signed=True, minimum=-1000, maximum=1000),
    _Field(207, "Inverter frequency", 100, minimum=0, maximum=70),
    _Field(209, "AC charging power", signed=True, minimum=-100_000, maximum=100_000),
    _Field(210, "Output Voltage", 10, minimum=0, maximum=300),
    _Field(211, "Output Current", 10, signed=True, minimum=-1000, maximum=1000),
    _Field(212, "Output Frequency", 100, minimum=0, maximum=70),
    _Field(213, "Output Active Power", signed=True, minimum=-100_000, maximum=100_000),
    _Field(214, "Output Apparent Power", minimum=0, maximum=150_000),
    _Field(215, "Battery Voltage", 10, minimum=0, maximum=1000),
    _Field(217, "Battery Power", signed=True, minimum=-100_000, maximum=100_000),
    _Field(219, "PV Voltage", 10, minimum=0, maximum=1500),
    _Field(220, "PV Current", 10, signed=True, minimum=-1000, maximum=1000),
    _Field(223, "PV Power", signed=True, minimum=-100_000, maximum=100_000),
    _Field(224, "PV Charge Power", signed=True, minimum=-100_000, maximum=100_000),
    _Field(225, "Load Percent", minimum=0, maximum=300),
    _Field(226, "DC Module Termperature", signed=True, minimum=-60, maximum=250),
    _Field(227, "INV Module Termperature", signed=True, minimum=-60, maximum=250),
    _Field(229, "State of Charge", minimum=0, maximum=100),
    _Field(232, "Battery Current", 10, signed=True, minimum=-1000, maximum=1000),
    _Field(
        233, "Battery Charging Current", 10, signed=True, minimum=-1000, maximum=1000
    ),
    _Field(234, "PV charging current", 10, signed=True, minimum=-1000, maximum=1000),
)


async def read_holding_registers(
    send: SendCommand,
    route: SmgRoute,
    start_register: int,
    register_count: int,
    *,
    attempts: int = 2,
) -> tuple[int, ...]:
    """Read and strictly validate one complete SMG register block.

    ``attempts`` is 1 where a silence is an answer rather than a fault: see
    ``_sweep_slave_addresses``.
    """
    request = build_read_holding_request(
        route.slave_address, start_register, register_count
    )
    last_error: Exception | None = None
    for attempt in range(attempts):
        try:
            with record_query(
                SMG_PROTOCOL,
                "read_holding_registers",
                route.device_code,
                route.collector_address,
                route.slave_address,
            ) as query:
                query.details = {
                    "start_register": start_register,
                    "register_count": register_count,
                }
                response = await send(
                    request, route.device_code, route.collector_address
                )
                query.response_bytes = len(response)
                if not response:
                    raise ModbusError(
                        "collector returned an empty Modbus response",
                        reason="empty_response",
                    )
                return parse_read_holding_response(
                    response,
                    slave_address=route.slave_address,
                    register_count=register_count,
                )
        except (TimeoutError, ModbusError) as err:
            last_error = err
            if attempt + 1 < attempts:
                await asyncio.sleep(0.15)
    raise ModbusError(str(last_error or "SMG register read failed"))


def decode_live_registers(registers: tuple[int, ...]) -> dict[str, Any]:
    """Decode a complete, plausible SMG live register block."""
    if len(registers) != _LIVE_COUNT:
        raise ModbusError(
            f"SMG live block has {len(registers)} registers (expected {_LIVE_COUNT})"
        )
    if all(value in (0, 0xFFFF) for value in registers):
        raise ModbusError("SMG live block contains no usable data")

    mode_raw = registers[201 - _LIVE_START]
    if mode_raw not in _OPERATING_MODES:
        raise ModbusError(f"SMG operating mode {mode_raw} is not plausible")
    values: dict[str, Any] = {"Operating mode": _OPERATING_MODES[mode_raw]}

    for field in _LIVE_FIELDS:
        raw = registers[field.register - _LIVE_START]
        if not field.signed and raw == 0xFFFF:
            continue
        numeric = to_signed_16(raw) if field.signed else raw
        value: float | int
        if field.divisor == 1:
            value = numeric
        else:
            value = round(numeric / field.divisor, len(str(field.divisor)) - 1)
        if field.minimum is not None and value < field.minimum:
            continue
        if field.maximum is not None and value > field.maximum:
            continue
        if field.title == "Output Active Power":
            value = max(0, value)
        values[field.title] = value

    if not any(
        values.get(title, 0) > 0
        for title in ("Output Voltage", "Battery Voltage", "PV Voltage", "Grid Voltage")
    ):
        raise ModbusError("SMG live block failed voltage plausibility checks")
    return values


async def discover_smg(
    send: SendCommand,
    *,
    collector_product_number: str,
    configured_device_code: int = 0,
    reported_device_code: int = 0,
    max_address: int = 16,
    device_address: int = 0,
) -> tuple[SmgDevice, ...]:
    """Discover one or more SMG Modbus slaves using read-only requests."""
    if not 1 <= max_address <= 247:
        raise ModbusError("maximum SMG slave address must be between 1 and 247")
    addresses = inverter_addresses(device_address, max_address)
    first_address = addresses.start

    tunnel_codes = _tunnel_device_codes(configured_device_code, reported_device_code)
    selected: tuple[int, int] | None = None
    first_snapshot: tuple[SmgRoute, dict[str, Any], bool] | None = None
    # A layout register this driver cannot read is an answer, not a silence,
    # and the routes tried after it cannot produce a better one. Losing it to
    # the fall-through below left discovery reporting that no local protocol
    # could be identified, which sends a reporter to the devcode-support path
    # for a collector that answered in 250 ms (#76).
    unsupported_layout: int | None = None
    for device_code in tunnel_codes:
        for collector_address in (SMG_TUNNEL_COLLECTOR_ADDRESS, first_address):
            route = SmgRoute(device_code, collector_address, first_address)
            try:
                candidate = await _read_discovery_snapshot(send, route)
            except ModbusError as err:
                if err.reason == "unsupported_protocol" and unsupported_layout is None:
                    unsupported_layout = err.details.get("layout_code")
                continue
            except (TimeoutError, ProtocolError):
                continue
            selected = (device_code, collector_address)
            first_snapshot = candidate
            break
        if selected is not None:
            break
    if selected is None or first_snapshot is None:
        if unsupported_layout is not None:
            raise ModbusError(
                "the collector answered on SMG/Modbus and reported register "
                f"layout {unsupported_layout}; neither the legacy register map "
                "nor the documented one reads this hardware, and only layouts "
                "0, 1, 3 and 4 have been confirmed on hardware",
                reason="unsupported_protocol",
                details={"layout_code": unsupported_layout},
            )
        raise ModbusError("no SMG/Modbus inverter responded")

    devices: list[SmgDevice] = []
    seen_serials: set[str] = set()
    # A lost session during the address sweep must not discard an inverter
    # already verified on this route. The collector in #98 answered register
    # 184, the whole 201..234 live block, the serial block and both identity
    # registers at address 1, and then dropped the session while address 2
    # was being probed; the OSError that raised carried the finished device
    # out with it, so discovery reported that no local protocol could be
    # identified on hardware that had just decoded one. Keeping it is also
    # what lets the next reconnect try this driver first, which on a
    # collector that holds a session for four seconds is the difference
    # between local telemetry and none. With nothing verified yet the
    # connection failure is the finding and is raised unchanged: reporting
    # it as a protocol failure is what sends a reporter down the
    # devcode-support path.
    try:
        await _sweep_slave_addresses(
            send,
            devices,
            addresses,
            selected,
            first_address,
            first_snapshot,
            seen_serials,
            collector_product_number,
        )
    except OSError:
        if not devices:
            raise
    if not devices:
        raise ModbusError("SMG tunnel responded but no plausible inverter was found")
    return tuple(devices)


async def _sweep_slave_addresses(
    send: SendCommand,
    devices: list[SmgDevice],
    addresses: range,
    selected: tuple[int, int],
    first_address: int,
    first_snapshot: tuple[SmgRoute, dict[str, Any], bool],
    seen_serials: set[str],
    collector_product_number: str,
) -> None:
    """Read every plausible slave address on a route that already answered.

    Appends into the caller's list rather than returning one, so a session
    lost part-way through leaves the inverters already verified with the
    caller; see ``discover_smg``.
    """
    layout_register_answers = first_snapshot[2]
    for slave_address in addresses:
        route = SmgRoute(selected[0], selected[1], slave_address)
        try:
            snapshot_route, live_values, _layout = (
                first_snapshot
                if slave_address == first_address
                # An address past a verified inverter is asked once. The
                # retry exists for a transient fault on a device that is
                # there; here an empty reply is the collector saying nothing
                # answers, and asking again spends a second query of the
                # session's life on a device that does not exist. The
                # collector in #98 closed the connection two seconds after
                # that second query, in five sessions out of five, having
                # answered every question put to address 1 - so the sweep
                # cost the telemetry of the inverter discovery had just
                # found.
                else await _read_discovery_snapshot(
                    send,
                    route,
                    attempts=1 if devices else 2,
                    require_layout=bool(devices) and layout_register_answers,
                )
            )
        except (TimeoutError, ProtocolError):
            if devices:
                break
            continue

        route = SmgRoute(
            *selected,
            slave_address,
            snapshot_route.protocol_number,
            snapshot_route.selected_map,
        )
        serial = await _read_serial(send, route)
        if serial and serial in seen_serials:
            break
        if serial:
            seen_serials.add(serial)
        metadata = await _read_identity_metadata(send, route)
        rated_power = metadata.get("rated_power")
        model_code = metadata.get("model_code")
        model_parts = [_model_prefix(route)]
        if model_code not in (None, 0, 0xFFFF):
            model_parts.append(f"model {model_code}")
        if isinstance(rated_power, int) and 100 <= rated_power <= 100_000:
            model_parts.append(f"{rated_power}W")
        devices.append(
            SmgDevice(
                route=route,
                serial=serial or f"{collector_product_number}-{slave_address}",
                model=(
                    " (".join((model_parts[0], ", ".join(model_parts[1:]) + ")"))
                    if len(model_parts) > 1
                    else model_parts[0]
                ),
                firmware="",
                metadata=metadata,
                initial_values=live_values,
            )
        )
        # Do not create phantom devices if firmware ignores the Modbus slave
        # field and does not expose a serial that can prove uniqueness.
        if not serial:
            break


async def poll_smg(
    send: SendCommand,
    route: SmgRoute,
    *,
    include_status: bool = False,
    attempts: int = 2,
) -> dict[str, Any]:
    """Poll the live block and, less often, the two read-only status blocks."""
    if route.selected_map == PROTOCOL4_REGISTER_MAP:
        return await _poll_blocks(
            send, route, PROTOCOL4_BLOCKS, decode_protocol4, attempts=attempts
        )
    if route.selected_map == PROTOCOL3_REGISTER_MAP:
        return await _poll_blocks(
            send, route, PROTOCOL3_BLOCKS, decode_protocol3, attempts=attempts
        )
    # Every other route reads the legacy live map, including a layout code
    # this driver does not know. Such a route exists only because discovery
    # decoded that map on this hardware and it passed the plausibility checks
    # in ``decode_live_registers``; refusing it here would find the inverter
    # and then publish nothing for it.
    live = await read_holding_registers(
        send, route, _LIVE_START, _LIVE_COUNT, attempts=attempts
    )
    values = decode_live_registers(live)
    if not include_status:
        return values

    for start, title in ((100, "Fault Code"), (108, "Warning Code")):
        try:
            words = await read_holding_registers(send, route, start, 2)
        except (TimeoutError, ProtocolError):
            continue
        values[title] = (words[0] << 16) | words[1]
    return values


async def _read_discovery_snapshot(
    send: SendCommand,
    route: SmgRoute,
    *,
    attempts: int = 2,
    require_layout: bool = False,
) -> tuple[SmgRoute, dict[str, Any], bool]:
    """Select the register map before interpreting live values.

    Returns whether the layout register answered along with the snapshot, so
    the address sweep can tell a firmware that has no layout register from an
    address where nothing is listening; see ``_sweep_slave_addresses``.
    """
    # Some legacy firmware has no layout register. Preserve that route only
    # if the standard live map also passes its non-zero voltage checks.
    try:
        (protocol_number,) = await read_holding_registers(
            send, route, 184, 1, attempts=attempts
        )
        layout_reported = True
    except (TimeoutError, ProtocolError) as err:
        if require_layout:
            # This collector answered the layout register for an inverter
            # already verified, so an address that does not answer it has
            # nothing listening. Reading two live maps against that silence
            # buys nothing and spends the session.
            raise
        protocol_number = 0
        layout_reported = False
        del err
    last_error: Exception | None = None
    for register_map in _candidate_register_maps(protocol_number):
        selected = SmgRoute(
            route.device_code,
            route.collector_address,
            route.slave_address,
            protocol_number,
            register_map,
        )
        try:
            return (
                selected,
                await poll_smg(send, selected, attempts=attempts),
                layout_reported,
            )
        except (TimeoutError, ProtocolError) as err:
            last_error = err
    # A collector that never answered register 184 has reported no layout, so
    # its failure is the one the read raised and nothing here can improve on
    # it. Naming a layout it did answer with is the point: reporting that as
    # "no local protocol was identified" sent the reporter in #76 to the
    # devcode-support path for a collector that replied in 250 ms.
    if not layout_reported and last_error is not None:
        raise last_error  # noqa: TRY201 - the transport failure, unembellished
    tried = (
        "its documented register map does not read"
        if protocol_number in _KNOWN_LAYOUTS
        else "neither register map reads"
    )
    raise ModbusError(
        f"unsupported SMG register layout {protocol_number}: {tried} this "
        f"hardware ({last_error})",
        reason="unsupported_protocol",
        details={"layout_code": protocol_number},
    ) from last_error


def _candidate_register_maps(protocol_number: int) -> tuple[str, ...]:
    """Return the maps to try for a layout code, most likely first.

    A code this driver has a map for names that map and nothing else. A code
    it does not know says nothing on its own about which map reads the
    hardware - refusing on the code alone took local mode away from a
    collector that had polled correctly for releases (#64) - so both are
    tried and the route is kept only if one decodes: a complete block, a
    known operating mode, fields inside their ranges and a plausible voltage.
    The vendor documents the protocol-4 map for layouts 3 to 10 and a layout-3
    collector was measured answering it (#76), so within that range it is
    tried first and the legacy map second.
    """
    known = _KNOWN_LAYOUTS.get(protocol_number)
    if known is not None:
        return (known,)
    if protocol_number in _PROTOCOL4_FAMILY_LAYOUTS:
        return (PROTOCOL4_REGISTER_MAP, LEGACY_REGISTER_MAP)
    return (LEGACY_REGISTER_MAP, PROTOCOL4_REGISTER_MAP)


_MAP_NAMES = {
    PROTOCOL3_REGISTER_MAP: "protocol-3 register map",
    PROTOCOL4_REGISTER_MAP: "protocol-4 register map",
}


def _model_prefix(route: SmgRoute) -> str:
    """Name the protocol and, where they differ, the map that reads it."""
    if route.selected_map == LEGACY_REGISTER_MAP:
        return "SMG / Modbus"
    if _KNOWN_LAYOUTS.get(route.protocol_number) == route.selected_map:
        return f"SMG / Modbus protocol {route.protocol_number}"
    return (
        f"SMG / Modbus protocol {route.protocol_number} "
        f"({_MAP_NAMES[route.selected_map]})"
    )


async def _poll_blocks(
    send: SendCommand,
    route: SmgRoute,
    blocks: tuple[tuple[int, int], ...],
    decode: Callable[[dict[int, int]], dict[str, Any]],
    *,
    attempts: int = 2,
) -> dict[str, Any]:
    """Read whole documented blocks without applying legacy status fields.

    The vendor document requires a read to span a complete block: a partial
    one is answered with zeros rather than an error, which no checksum would
    catch. Each layout therefore names its own blocks.
    """
    registers: dict[int, int] = {}
    for start, count in blocks:
        words = await read_holding_registers(
            send, route, start, count, attempts=attempts
        )
        registers.update((start + offset, word) for offset, word in enumerate(words))
    return decode(registers)


def _tunnel_device_codes(configured: int, reported: int) -> tuple[int, ...]:
    """Return bounded SMG tunnel candidates without treating cloud code as wire code."""
    values: list[int] = []
    if configured:
        values.append(
            SMG_TUNNEL_DEVICE_CODE
            if configured == SMG_CLOUD_DEVICE_CODE
            else configured
        )
    if reported in SMG_REPORTED_COLLECTOR_CODES:
        values.append(SMG_TUNNEL_DEVICE_CODE)
    if reported:
        values.append(reported)
    values.append(SMG_TUNNEL_DEVICE_CODE)
    return tuple(dict.fromkeys(value for value in values if 0 < value <= 0xFFFF))


async def _read_serial(send: SendCommand, route: SmgRoute) -> str:
    """Read a printable inverter serial number without making it identity-critical."""
    try:
        words = await read_holding_registers(send, route, _SERIAL_START, _SERIAL_COUNT)
    except (TimeoutError, ProtocolError):
        return ""
    chars: list[str] = []
    for word in words:
        for byte in (word >> 8, word & 0xFF):
            if byte in (0, 0xFF):
                continue
            char = chr(byte)
            if char.isalnum() or char in " -_/.":
                chars.append(char)
    serial = "".join(chars).strip()
    return serial if any(char.isalnum() and char != "0" for char in serial) else ""


async def _read_identity_metadata(send: SendCommand, route: SmgRoute) -> dict[str, Any]:
    """Collect optional, read-only model anchors; failures never block telemetry."""
    result: dict[str, Any] = {
        "protocol": SMG_PROTOCOL,
        "layout_code": route.protocol_number,
        # Which map decoded it, which a layout code outside the three this
        # driver knows does not say on its own. A later poll rebuilds the
        # route from this rather than probing again.
        "register_map": route.selected_map,
    }
    result |= await read_model_facts(send, route)
    return result


async def read_model_facts(
    send: SendCommand,
    route: SmgRoute,
    known: Mapping[str, Any] | None = None,
    *,
    attempts: int = 2,
) -> dict[str, int]:
    """Read the registers that name the model, except those already ``known``."""
    result: dict[str, int] = {}
    fields = [(171, "model_code")]
    # In the 2024 document's layouts, 643 is a battery setting, NOT a power
    # rating.
    if route.selected_map == LEGACY_REGISTER_MAP:
        fields.append((643, "rated_power"))
    for register, key in fields:
        if key in (known or {}):
            continue
        try:
            words = await read_holding_registers(
                send, route, register, 1, attempts=attempts
            )
        except (TimeoutError, ProtocolError):
            continue
        result[key] = words[0]
    return result
