"""Read-only local collector probe used to onboard protocol profiles safely."""

from __future__ import annotations

import asyncio
import hashlib
import importlib
import importlib.util
import json
import logging
import os
import re
import stat
import sys
from contextlib import AsyncExitStack
from pathlib import Path
from types import ModuleType
from typing import Any

_PACKAGE_NAME = "_dessmonitor_local_probe"
_LOGGER = logging.getLogger(__name__)
_LOCAL_SOURCE = (
    Path(__file__).resolve().parents[2] / "custom_components" / "dessmonitor" / "local"
)


def _load_local_module(name: str) -> ModuleType:
    """Load the integration's pure protocol package without importing HA."""
    if _PACKAGE_NAME not in sys.modules:
        spec = importlib.util.spec_from_file_location(
            _PACKAGE_NAME,
            _LOCAL_SOURCE / "__init__.py",
            submodule_search_locations=[str(_LOCAL_SOURCE)],
        )
        if spec is None or spec.loader is None:
            raise RuntimeError("Unable to load local protocol tools")
        package = importlib.util.module_from_spec(spec)
        sys.modules[_PACKAGE_NAME] = package
        spec.loader.exec_module(package)
    return importlib.import_module(f"{_PACKAGE_NAME}.{name}")


def _identifier(value: str, include_identifiers: bool) -> str:
    """Redact stable identifiers by default while preserving correlation."""
    if include_identifiers:
        return value
    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()[:12]
    return f"sha256:{digest}"


# An inquiry asks and a setter changes. Only the first belongs in a probe, and
# the vendor protocols make the difference readable: a PI30 inquiry begins with
# Q, a P17/PI18 one with Q or P followed by an upper-case name, and every
# setter this integration knows is in PI30_SETTER_COMMANDS or
# P17_SETTER_COMMANDS. Both tests are applied, because a command nobody here
# has seen must not reach an inverter on the strength of its spelling alone.
_MAX_TRY_COMMANDS = 12
_PI30_INQUIRY = re.compile(r"^Q[A-Z0-9]{1,31}$")
_P17_INQUIRY = re.compile(r"^(?:Q|P)?[A-Z]{1,8}[A-Z0-9]{0,23}$")


def _vet_try_commands(commands: list[str], protocol: str) -> list[str]:
    """Return the inquiries this probe is willing to send, or refuse.

    A reporter runs this against their own live inverter and the link carries
    one transaction at a time, so an accidental setter here is not a typo, it
    is a setting changed on working hardware. The refusal is loud and names
    the command.
    """
    protocol_module = _load_local_module("protocol")
    setters = (
        protocol_module.PI30_SETTER_COMMANDS
        if protocol == "pi30"
        else protocol_module.P17_SETTER_COMMANDS
    )
    if len(commands) > _MAX_TRY_COMMANDS:
        raise ValueError(
            f"--try-command accepts at most {_MAX_TRY_COMMANDS} commands; "
            f"{len(commands)} were given"
        )
    vetted: list[str] = []
    for raw in commands:
        command = raw.strip()
        pattern = _PI30_INQUIRY if protocol == "pi30" else _P17_INQUIRY
        if pattern.fullmatch(command) is None:
            raise ValueError(
                f"refusing {command!r}: it does not read as a {protocol} inquiry"
            )
        if any(command.startswith(setter) for setter in setters):
            raise ValueError(
                f"refusing {command!r}: it begins with the setter command "
                f"{next(s for s in setters if command.startswith(s))!r}, and this "
                "probe only asks questions"
            )
        vetted.append(command)
    return vetted


async def _try_commands(
    send: Any,
    args: Any,
    protocol: str,
    device_code: int,
    collector_address: int,
    device_address: int,
) -> list[dict[str, Any]]:
    """Send each requested inquiry once and report what came back.

    The raw reply is reported as hex, because the point of this is a command
    whose layout nobody here knows yet and a decoded value would be a guess.
    Anything the existing parser *can* read is reported beside it.
    """
    protocol_module = _load_local_module("protocol")
    commands = _vet_try_commands(args.try_commands, protocol)
    if not commands:
        return []

    results: list[dict[str, Any]] = []
    for command in commands:
        entry: dict[str, Any] = {
            "command": command,
            "protocol": protocol,
            "device_code": device_code,
            "collector_address": collector_address,
            "device_address": device_address,
        }
        try:
            if protocol == "pi30":
                payload = protocol_module.build_pi30_probe(command)
            else:
                payload = protocol_module.build_p17_poll(
                    command, escape_crc=protocol != "pi18"
                )
            raw = await send(payload, device_code, collector_address)
        except Exception as err:  # pylint: disable=broad-except
            diagnostics_module = _load_local_module("diagnostics")
            entry["outcome"] = diagnostics_module.failure_reason(err)
            entry["error"] = str(err)
            results.append(entry)
            continue

        entry["response_bytes"] = len(raw)
        if not raw:
            entry["outcome"] = "empty_response"
            results.append(entry)
            continue
        entry["outcome"] = "answered"
        entry["response_hex"] = raw.hex(" ")
        entry["response_ascii"] = "".join(
            chr(byte) if 32 <= byte < 127 else "." for byte in raw
        )
        try:
            if protocol == "pi30":
                parsed = _load_local_module("pi30").parse_pi30_response(command, raw)
            else:
                parsed = _load_local_module("profile").parse_command_response(
                    command, raw, protocol_id="18" if protocol == "pi18" else "17"
                )
        except Exception as err:  # pylint: disable=broad-except
            entry["parsed"] = None
            entry["parse_error"] = str(err)
        else:
            entry["parsed"] = parsed
        results.append(entry)
    return results


async def run_local_probe(args: Any) -> dict[str, Any]:
    """Redirect one collector temporarily and generate a read-only report."""
    if not args.confirm_callback:
        raise ValueError(
            "refusing to request a collector callback without --confirm-callback"
        )
    device_address = getattr(args, "device_address", 0)
    _load_local_module("discovery").inverter_addresses(device_address, args.max_address)
    announcer_module = _load_local_module("announcer")
    diagnostics_module = _load_local_module("diagnostics")
    drivers_module = _load_local_module("drivers")
    server_module = _load_local_module("server")

    loop = asyncio.get_running_loop()
    ready: asyncio.Future[Any] = loop.create_future()

    async def on_ready(identity: Any) -> None:
        if not ready.done():
            ready.set_result(identity)

    server = server_module.CollectorServer(
        host=args.listen_ip,
        port=args.tcp_port,
        allowed_peer_ip=args.collector_ip,
        expected_product_number=args.expected_product_number or "",
        on_ready=on_ready,
    )
    diagnostics = diagnostics_module.ProbeDiagnostics()
    report: dict[str, Any] = {
        "report_version": 1,
        "safety": "read_only",
        "status": "failed",
        "stage": "listener_start",
        "collector": {"ip": _identifier(args.collector_ip, args.include_identifiers)},
        "probe": {
            "configured_device_code": args.device_code,
            "device_address": device_address,
            "request_timeout_seconds": server.request_timeout,
            "probe_timeout_seconds": args.probe_timeout,
            "max_address": args.max_address,
        },
        "inverters": [],
    }
    if getattr(args, "try_commands", None):
        report["tried_commands"] = []
    try:
        async with AsyncExitStack() as cleanup:
            cleanup.push_async_callback(server.stop)
            await server.start()
            report["stage"] = "collector_callback"
            announcer = announcer_module.CollectorAnnouncer(
                server_ip=args.listen_ip,
                server_port=server.listening_port,
                collector_ip=args.collector_ip,
                collector_udp_port=args.udp_port,
            )
            cleanup.push_async_callback(announcer.stop)
            await announcer.start()
            try:
                identity = await asyncio.wait_for(ready, timeout=args.timeout)
            except TimeoutError as err:
                raise TimeoutError(
                    f"collector did not connect within {args.timeout:g} seconds"
                ) from err
            _LOGGER.debug("Collector callback accepted; stopping callback requests")
            await announcer.stop()
            _LOGGER.debug("Starting bounded read-only inverter detection")
            report["collector"] = {
                "product_number": _identifier(
                    identity.product_number, args.include_identifiers
                ),
                "ip": _identifier(identity.peer_ip, args.include_identifiers),
                "reported_device_code": identity.reported_device_code,
            }
            report["stage"] = "discovery"

            async def send(payload: bytes, device_code: int, address: int) -> bytes:
                return await server.send_command(
                    payload,
                    device_code=device_code,
                    device_address=address,
                )

            try:
                async with asyncio.timeout(args.probe_timeout):
                    driver, devices = await drivers_module.discover_supported_devices(
                        send,
                        collector_product_number=identity.product_number,
                        configured_device_code=args.device_code,
                        reported_device_code=identity.reported_device_code,
                        max_address=args.max_address,
                        device_address=device_address,
                        diagnostics=diagnostics,
                    )
                    _LOGGER.debug(
                        "Detected local driver %s with %d inverter(s)",
                        driver.key,
                        len(devices),
                    )

                    report["detected"] = {
                        "profile": driver.key,
                        "tunnel_device_code": devices[0].transport_device_code,
                        "collector_address": devices[0].collector_address,
                        "inverter_count": len(devices),
                    }
                    report["stage"] = "polling"
                    for device in devices:
                        with diagnostics.capture():
                            values = await driver.poll(send, device, cycle=12)
                        device.values.update(values)
                        report["inverters"].append(
                            {
                                "address": device.device_address,
                                "address_verified": device.address_verified,
                                "serial": _identifier(
                                    device.serial, args.include_identifiers
                                ),
                                "model": device.model,
                                "firmware": device.firmware,
                                "sensor_count": len(device.values),
                                "sensors": dict(sorted(device.values.items())),
                            }
                        )
                    if getattr(args, "try_commands", None):
                        report["stage"] = "try_commands"
                        report["tried_commands"] = await _try_commands(
                            send,
                            args,
                            getattr(args, "try_protocol", None) or driver.key,
                            devices[0].transport_device_code,
                            devices[0].collector_address,
                            devices[0].device_address,
                        )
            except TimeoutError as err:
                raise TimeoutError(
                    f"read-only inverter detection exceeded {args.probe_timeout:g} seconds"
                ) from err
            except Exception:
                # Detection failing is exactly when trying a command by hand is
                # worth something: the collector answered, nothing recognised
                # the inverter, and the question is what it does speak. The
                # session is still up here, so ask before unwinding it (#102).
                if getattr(args, "try_commands", None) and getattr(
                    args, "try_protocol", None
                ):
                    report["stage"] = "try_commands_after_failed_discovery"
                    report["tried_commands"] = await _try_commands(
                        send,
                        args,
                        args.try_protocol,
                        args.device_code or identity.reported_device_code or 0,
                        device_address or 1,
                        device_address or 1,
                    )
                raise

        report["status"] = "success"
        report["stage"] = "complete"
        return report
    except (Exception, asyncio.CancelledError) as err:
        report["error"] = {"reason": diagnostics_module.failure_reason(err)}
        raise
    finally:
        report["diagnostics"] = diagnostics.as_dict()
        if args.output:
            _write_private_report(Path(args.output).expanduser(), report)
            _LOGGER.info("Local probe report written (status=%s)", report["status"])


async def run_local_scan(args: Any) -> dict[str, Any]:
    """Run one bounded LAN scan and return validated collector reply sources."""
    if not args.confirm_callback:
        raise ValueError(
            "refusing to request collector callbacks without --confirm-callback"
        )
    scanner_module = _load_local_module("scanner")
    candidates = await scanner_module.scan_collectors(
        bind_ip=args.listen_ip,
        advertised_server_ip=args.listen_ip,
        advertised_server_port=args.tcp_port,
        udp_port=args.udp_port,
        network=args.network or None,
        timeout=args.timeout,
    )
    return {
        "report_version": 1,
        "safety": "bounded_callback_discovery",
        "network": str(
            scanner_module.scan_network_for_host(args.listen_ip, args.network or None)
        ),
        "candidate_count": len(candidates),
        "candidates": [
            {"ip": candidate.ip, "reply_code": candidate.reply_code}
            for candidate in candidates
        ],
    }


def _write_private_report(path: Path, report: dict[str, Any]) -> None:
    """Write a private report without following a pre-existing symlink."""
    if path.is_symlink():
        raise ValueError("local probe output must not be a symbolic link")
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    flags |= getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(path, flags, 0o600)
    try:
        metadata = os.fstat(descriptor)
        if not stat.S_ISREG(metadata.st_mode):
            raise ValueError("local probe output must be a regular file")
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8", closefd=False) as output:
            json.dump(report, output, indent=2)
            output.write("\n")
            output.flush()
            os.fsync(output.fileno())
    finally:
        os.close(descriptor)
