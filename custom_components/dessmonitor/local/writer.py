"""Local setting writes, finished only when the inverter reports the new value.

A cloud write is accepted by the platform and may never reach the inverter, so
this integration has always said that an accepted write is not proof that the
setting moved. Over the local link that proof is available: the inverter
acknowledges the command, and its rating reply then carries the value. This
module is the one place that sequence lives.

    read the ratings  ->  encode the command  ->  send it  ->  require the
    acknowledgement  ->  read the ratings again  ->  compare

Nothing is cached as written until the comparison agrees, including after a
request timeout: a timed-out setter may still have been delivered, so the
ratings are re-read to find out rather than the command being sent twice.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import Any

from .diagnostics import record_query
from .modbus import build_write_register_request, parse_write_register_response
from .protocol import (
    ProtocolError,
    build_p17_poll,
    build_p17_setter,
    build_pi30_poll,
    build_pi30_setter,
    parse_p17_response,
)
from .settings import LocalSetting, SettingNotWritable, command_name, template_for

_LOGGER = logging.getLogger(__name__)

# How long to give an inverter that acknowledged a command before its rating
# reply is read for the second time. Observed acknowledgements are immediate;
# this covers a device that stores the value before it reports it.
_SETTLE_SECONDS = 1.0

# How often a silent model register is asked for again in one session, and the
# name those tries have in the diagnostics download.
_MAX_MODEL_FACT_FAILURES = 3
_MODEL_FACTS_QUERY = "model_facts"

# Write outcomes kept per device for the diagnostics download.
MAX_WRITE_HISTORY = 20


class SettingsUnavailable(ProtocolError):
    """Raised when an inverter's settings could not be read back."""


@dataclass(frozen=True, slots=True)
class SettingsSnapshot:
    """What one inverter reports about its own writable settings."""

    settings: tuple[LocalSetting, ...]
    values: dict[str, str]
    enumerations: dict[str, tuple[str, ...]]
    unreported: tuple[str, ...]
    # What the inverter sent for a setting whose value was not recognised.
    unrecognised: dict[str, str] = field(default_factory=dict)
    # The rating reply this was decoded from. It carries no identifiers.
    ratings: str = ""
    # The values this model is known to take, for a ``declared_only`` setting.
    tested: Mapping[str, tuple[str, ...]] = field(default_factory=dict)

    def setting(self, key: str) -> LocalSetting | None:
        """Return one declared setting by its control id."""
        return next((item for item in self.settings if item.key == key), None)

    def template(self) -> tuple[dict[str, Any], dict[str, str]]:
        """Return the cloud-shaped control template for this inverter."""
        return template_for(self.settings, self.values, self.enumerations, self.tested)


@dataclass(slots=True)
class WriteOutcome:
    """One attempted write, as the diagnostics download reports it."""

    key: str
    command: str
    requested: str
    acknowledged: bool = False
    verified: bool = False
    reported: str | None = None
    previous: str | None = None
    error: str | None = None
    elapsed_ms: int = 0
    # The rating replies around the write, to tell a refusal from a reply that
    # was decoded wrongly (#123).
    ratings_before: str | None = None
    ratings_after: str | None = None

    def as_dict(self) -> dict[str, Any]:
        """Return JSON-ready evidence for the diagnostics download."""
        return {
            "setting": self.key,
            # The vendor command name, without the value it carried.
            "command": self.command,
            "previous": self.previous,
            "requested": self.requested,
            "acknowledged": self.acknowledged,
            "verified": self.verified,
            "reported": self.reported,
            "error": self.error,
            "elapsed_ms": self.elapsed_ms,
            "ratings_before": self.ratings_before,
            "ratings_after": self.ratings_after,
        }


class SettingsBackend:
    """Read and write one protocol's settings, proving each write.

    Subclasses supply only the protocol's framing and tables; the sequence
    above is shared so neither protocol can drift away from verifying.
    """

    protocol: str
    rating_command: str
    separator: str = " "
    enumeration_queries: tuple[str, ...] = ()

    def supports(self, _device: Any) -> bool:
        """Return whether this device's settings can be read at all."""
        return True

    def settings_for(self, rating_fields: tuple[str, ...]) -> tuple[LocalSetting, ...]:
        """Return the declared settings for this inverter's ratings."""
        raise NotImplementedError

    def parse_enumeration(self, command: str, data: str) -> tuple[str, ...]:
        """Return the values an inverter says it accepts for one setting."""
        raise NotImplementedError

    async def _read(self, send: Any, device: Any, command: str) -> str:
        """Return one reply's data, or raise."""
        raise NotImplementedError

    async def _read_fields(self, send: Any, device: Any) -> tuple[str, ...]:
        """Return the reported values the settings' indexes point into."""
        data = await self._read(send, device, self.rating_command)
        return tuple(value.strip() for value in data.split(self.separator))

    async def _write(self, send: Any, device: Any, command_text: str) -> bool:
        """Send one setter and return whether the inverter acknowledged it."""
        raise NotImplementedError

    async def async_read(
        self,
        send: Any,
        device: Any,
        known_enumerations: Mapping[str, tuple[str, ...]] | None = None,
    ) -> SettingsSnapshot:
        """Read every setting this inverter reports a value for.

        ``known_enumerations`` are lists of accepted values already read from
        this inverter. They are a property of the model rather than of its
        current state, so re-reading them costs frames on a link that carries
        one transaction at a time and tells us nothing new. A write passes
        them, which is what keeps it to three frames rather than ten.
        """
        fields = await self._read_fields(send, device)
        settings = self.settings_for(fields)

        enumerations: dict[str, tuple[str, ...]] = dict(known_enumerations or {})
        for command in self.enumeration_queries:
            if command in enumerations:
                continue
            if not any(item.options_from == command for item in settings):
                continue
            try:
                offered = self.parse_enumeration(
                    command, await self._read(send, device, command)
                )
            except (TimeoutError, ProtocolError, ValueError) as err:
                # Without the list, nothing is offered for the settings that
                # depend on it; the rest are unaffected.
                _LOGGER.debug(
                    "Local %s did not enumerate %s: %s", self.protocol, command, err
                )
                continue
            enumerations[command] = offered

        values: dict[str, str] = {}
        unreported: list[str] = []
        unrecognised: dict[str, str] = {}
        for setting in settings:
            reported = (
                setting.decode(fields[setting.index], enumerations)
                if setting.index < len(fields)
                else None
            )
            if reported is None:
                unreported.append(setting.key)
                if setting.index < len(fields) and fields[setting.index]:
                    unrecognised[setting.key] = fields[setting.index]
                continue
            values[setting.key] = reported
        if not values:
            raise SettingsUnavailable(
                f"{self.rating_command} carried no recognisable setting value",
                reason="settings_unavailable",
            )
        return SettingsSnapshot(
            settings,
            values,
            {command: offered for command, offered in enumerations.items() if offered},
            tuple(unreported),
            unrecognised,
            self.separator.join(fields),
        )

    async def async_write(
        self,
        send: Any,
        device: Any,
        key: str,
        value: str,
        enumerations: Mapping[str, tuple[str, ...]] | None = None,
    ) -> tuple[WriteOutcome, SettingsSnapshot]:
        """Write one setting and return the proof, or raise before sending.

        The snapshot returned is a fresh read-back, so a caller publishes what
        the inverter reports rather than what it was asked for.
        """
        started = time.monotonic()
        # Read first: a composite command has to carry its partner's current
        # value, and the owner may have changed it on the inverter's panel
        # since the last poll.
        snapshot = await self.async_read(send, device, enumerations)
        setting = snapshot.setting(key)
        if setting is None:
            raise SettingNotWritable(
                f"{key} is not a setting this inverter reports over the local link"
            )
        if key not in snapshot.values:
            raise SettingNotWritable(
                f"{setting.name} is not reported by this inverter, so a write to "
                "it could not be verified"
            )
        accepted = setting.accept(value, snapshot.enumerations)
        commands = [
            setting.command_for(value, snapshot.values, snapshot.enumerations),
            setting.alternative_command_for(
                value, snapshot.values, snapshot.enumerations
            ),
        ]
        outcome = WriteOutcome(key=key, command=setting.command, requested=accepted)
        outcome.previous = snapshot.values[key]
        outcome.ratings_before = snapshot.ratings
        refused = await self._send_until_accepted(send, device, commands, outcome)

        # A list this inverter did not give a moment ago is not asked for again
        # during the read-back; an empty one is dropped from the result, so the
        # next refresh does ask.
        known = dict.fromkeys(self.enumeration_queries, ()) | snapshot.enumerations
        try:
            verified = await self._verify(
                send, device, setting, accepted, known, settle=not refused
            )
        except (TimeoutError, ProtocolError):
            if not refused:
                raise
            verified = snapshot
        else:
            outcome.ratings_after = verified.ratings
        outcome.reported = verified.values.get(key)
        outcome.verified = outcome.reported is not None and _same_value(
            outcome.reported, accepted
        )
        outcome.elapsed_ms = round((time.monotonic() - started) * 1000)
        if not outcome.verified and outcome.error is None:
            if not outcome.acknowledged:
                outcome.error = "the inverter refused the command"
            elif outcome.reported is None:
                # Acknowledged, and the setting is no longer among the ones it
                # reports a usable value for. Whatever happened, it is not the
                # change that was asked for.
                outcome.error = (
                    "the inverter acknowledged the command but no longer "
                    "reports this setting"
                )
            else:
                outcome.error = (
                    "the inverter acknowledged the command but still reports "
                    f"{outcome.reported!r}"
                )
        if refused and not outcome.verified:
            # Nothing was changed, so the values read just before the command
            # still stand. One inverter answers the read right after a refusal
            # with a figure it never reports otherwise (#123).
            return outcome, snapshot
        return outcome, verified

    async def _send_until_accepted(
        self,
        send: Any,
        device: Any,
        commands: list[str | None],
        outcome: WriteOutcome,
    ) -> bool:
        """Send a setting's command, and return whether it was refused outright.

        The second form goes out only after an explicit refusal of the first.
        After a timeout or a damaged reply the command may have been applied,
        so nothing more is sent and the read-back decides.
        """
        sent: list[str] = []
        for command_text in commands:
            if command_text is None:
                continue
            sent.append(command_name(command_text))
            outcome.command = ", ".join(sent)
            outcome.error = None
            try:
                outcome.acknowledged = await self._write(send, device, command_text)
            except TimeoutError:
                # The collector forwards one transaction at a time and answers
                # late often enough to matter (#53). The command may well have
                # been delivered, so the question is answered by reading the
                # setting, never by sending it a second time.
                outcome.error = "the inverter did not acknowledge the command in time"
                return False
            except ProtocolError as err:
                outcome.error = str(err)
                return err.reason == "write_refused"
            if outcome.acknowledged:
                return False
        return True

    async def _verify(
        self,
        send: Any,
        device: Any,
        setting: LocalSetting,
        accepted: str,
        enumerations: Mapping[str, tuple[str, ...]],
        *,
        settle: bool,
    ) -> SettingsSnapshot:
        """Re-read the settings, allowing one settling delay.

        There is nothing to wait for after a refusal, so ``settle`` is off then
        and one read is enough.

        An unreadable first reply gets the same second read as an old value:
        the command has already gone out, so giving up on one garbled frame
        loses the answer to whether it landed (#121).
        """
        try:
            snapshot = await self.async_read(send, device, enumerations)
        except (TimeoutError, ProtocolError) as err:
            if not settle:
                raise
            _LOGGER.debug(
                "Local %s read-back of %s failed, reading once more: %s",
                self.protocol,
                setting.key,
                err,
            )
        else:
            current = snapshot.values.get(setting.key)
            if not settle or (current is not None and _same_value(current, accepted)):
                return snapshot
        await asyncio.sleep(_SETTLE_SECONDS)
        return await self.async_read(send, device, enumerations)


def _same_value(reported: str, requested: str) -> bool:
    """Compare a reported setting with what was written, as numbers if both are."""
    try:
        return float(reported) == float(requested)
    except (TypeError, ValueError):
        return reported.strip().casefold() == requested.strip().casefold()


class Pi30SettingsBackend(SettingsBackend):
    """PI30 settings, read from ``QPIRI`` and written with named commands."""

    protocol = "pi30"
    rating_command = "QPIRI"
    separator = " "

    def __init__(self) -> None:
        """Bind the PI30 tables without importing them at module scope."""
        from . import pi30_settings

        self._tables = pi30_settings
        self.enumeration_queries = pi30_settings.ENUMERATION_QUERIES

    def settings_for(self, rating_fields: tuple[str, ...]) -> tuple[LocalSetting, ...]:
        """Return the PI30 settings for these ratings."""
        return self._tables.settings_for(rating_fields)

    def parse_enumeration(self, command: str, data: str) -> tuple[str, ...]:
        """Return the accepted values a PI30 inquiry enumerated."""
        return self._tables.parse_enumeration(command, data)

    async def _read(self, send: Any, device: Any, command: str) -> str:
        """Read one PI30 inquiry's data."""
        return await _exchange(
            send,
            device,
            self.protocol,
            command,
            build_pi30_poll(command),
            escape_crc=True,
        )

    async def _write(self, send: Any, device: Any, command_text: str) -> bool:
        """Send one PI30 setter and report the acknowledgement."""
        return await _acknowledged(
            send,
            device,
            self.protocol,
            command_text,
            build_pi30_setter(command_text),
            escape_crc=True,
        )


class P17SettingsBackend(SettingsBackend):
    """PI18/P17 settings, read from ``PIRI`` and written with ``^S`` commands."""

    protocol = "p17"
    rating_command = "PIRI"
    separator = ","

    def __init__(self) -> None:
        """Bind the PI18 tables without importing them at module scope."""
        from . import p17_settings

        self._tables = p17_settings
        self.enumeration_queries = p17_settings.ENUMERATION_QUERIES

    def settings_for(self, rating_fields: tuple[str, ...]) -> tuple[LocalSetting, ...]:
        """Return the PI18 settings for these ratings."""
        return self._tables.settings_for(rating_fields)

    def parse_enumeration(self, command: str, data: str) -> tuple[str, ...]:
        """Return the accepted values a PI18 inquiry enumerated."""
        return self._tables.parse_enumeration(command, data)

    @staticmethod
    def _escape_crc(device: Any) -> bool:
        """PI18 sends the CRC unescaped; P17 stuffs the three reserved bytes."""
        return str(device.metadata.get("PI", "17")) != "18"

    async def _read(self, send: Any, device: Any, command: str) -> str:
        """Read one PI18/P17 inquiry's data."""
        escape_crc = self._escape_crc(device)
        return await _exchange(
            send,
            device,
            self.protocol,
            command,
            build_p17_poll(command, escape_crc=escape_crc),
            escape_crc=escape_crc,
        )

    async def _write(self, send: Any, device: Any, command_text: str) -> bool:
        """Send one PI18/P17 setter and report the acknowledgement."""
        escape_crc = self._escape_crc(device)
        return await _acknowledged(
            send,
            device,
            self.protocol,
            command_text,
            build_p17_setter(command_text, escape_crc=escape_crc),
            escape_crc=escape_crc,
        )


class SmgSettingsBackend(SettingsBackend):
    """SMG settings, each one holding register read and written on its own."""

    protocol = "smg_modbus"

    def __init__(self) -> None:
        """Bind the SMG tables without importing them at module scope."""
        from . import smg, smg_settings

        self._smg = smg
        self._tables = smg_settings
        self.rating_command = "registers " + " and ".join(
            str(register) for register in smg_settings.REGISTERS
        )

    def supports(self, device: Any) -> bool:
        """Only the legacy register map documents these addresses."""
        route = self._smg.route_for(device)
        return bool(route.selected_map == self._smg.LEGACY_REGISTER_MAP)

    def settings_for(self, _rating_fields: tuple[str, ...]) -> tuple[LocalSetting, ...]:
        """Return the settings the legacy map documents."""
        return self._tables.SETTINGS

    async def async_read(
        self,
        send: Any,
        device: Any,
        known_enumerations: Mapping[str, tuple[str, ...]] | None = None,
    ) -> SettingsSnapshot:
        """Read both priorities, with the modes this model was tested with."""
        snapshot = await super().async_read(send, device, known_enumerations)
        await self._read_missing_model_facts(send, device)
        return replace(snapshot, tested=self._tables.confirmed_modes(device.metadata))

    async def _read_missing_model_facts(self, send: Any, device: Any) -> None:
        """Ask again for a model register that was silent during discovery.

        Without it a tested model would lose its controls until the next
        reconnect. The tries are limited, because some inverters never answer.
        """
        failures = device.optional_query_failures.get(_MODEL_FACTS_QUERY, 0)
        missing = {"model_code", "rated_power"} - device.metadata.keys()
        if not missing or failures >= _MAX_MODEL_FACT_FAILURES:
            return
        device.metadata |= await self._smg.read_model_facts(
            send, self._smg.route_for(device), device.metadata, attempts=1
        )
        if missing <= device.metadata.keys():
            device.optional_query_failures.pop(_MODEL_FACTS_QUERY, None)
        else:
            device.optional_query_failures[_MODEL_FACTS_QUERY] = failures + 1

    async def _read_fields(self, send: Any, device: Any) -> tuple[str, ...]:
        """Read every setting register, or raise at the first silent one."""
        route = self._smg.route_for(device)
        values: list[str] = []
        for register in self._tables.REGISTERS:
            (value,) = await self._smg.read_holding_registers(
                send, route, register, 1, attempts=1
            )
            values.append(str(value))
        return tuple(values)

    async def _write(self, send: Any, device: Any, command_text: str) -> bool:
        """Write one register and require the inverter's acknowledgement."""
        register, value = (int(part) for part in command_text.split("="))
        if register not in self._tables.REGISTERS:
            raise ProtocolError(f"register {register} is not a declared setting")
        with record_query(
            self.protocol,
            "write_register",
            device.transport_device_code,
            device.collector_address,
            device.device_address,
        ) as attempt:
            attempt.details = {"start_register": register, "register_count": 1}
            raw = await send(
                build_write_register_request(device.device_address, register, value),
                device.transport_device_code,
                device.collector_address,
            )
            attempt.response_bytes = len(raw)
            if not raw:
                raise ProtocolError(
                    "collector returned an empty inverter response",
                    reason="empty_response",
                )
            parse_write_register_response(
                raw, slave_address=device.device_address, register=register
            )
        return True


async def _exchange(
    send: Any,
    device: Any,
    protocol: str,
    command: str,
    payload: bytes,
    *,
    escape_crc: bool,
) -> str:
    """Send one framed inquiry and return its validated data."""
    with record_query(
        protocol,
        command,
        device.transport_device_code,
        device.collector_address,
        device.device_address,
    ) as attempt:
        raw = await send(
            payload, device.transport_device_code, device.collector_address
        )
        attempt.response_bytes = len(raw)
        if not raw:
            raise ProtocolError(
                "collector returned an empty inverter response", reason="empty_response"
            )
        response = parse_p17_response(raw, escape_crc=escape_crc)
        if response.response_type != "D":
            raise ProtocolError(
                f"{command} returned an acknowledgement instead of data",
                reason="unexpected_acknowledgement",
            )
        return response.data


async def _acknowledged(
    send: Any,
    device: Any,
    protocol: str,
    command_text: str,
    payload: bytes,
    *,
    escape_crc: bool,
) -> bool:
    """Send one framed setter and return whether it was acknowledged.

    Only the command name is recorded as evidence; the value it carried is
    reported by the write outcome, which the owner downloads themselves.
    """
    name = command_name(command_text)
    with record_query(
        protocol,
        f"set {name}",
        device.transport_device_code,
        device.collector_address,
        device.device_address,
    ) as attempt:
        raw = await send(
            payload, device.transport_device_code, device.collector_address
        )
        attempt.response_bytes = len(raw)
        if not raw:
            raise ProtocolError(
                "collector returned an empty inverter response", reason="empty_response"
            )
        response = parse_p17_response(raw, escape_crc=escape_crc)
        if response.response_type == "N":
            return False
        if response.response_type != "A":
            raise ProtocolError(
                "inverter answered a setter with data instead of an acknowledgement",
                reason="unexpected_data",
            )
        return True


@dataclass(slots=True)
class WriteHistory:
    """A bounded record of local writes, for the diagnostics download."""

    outcomes: list[dict[str, Any]] = field(default_factory=list)

    def record(self, outcome: WriteOutcome) -> None:
        """Keep the most recent outcomes and drop the oldest."""
        self.outcomes.append(outcome.as_dict())
        del self.outcomes[:-MAX_WRITE_HISTORY]
