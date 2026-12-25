"""The write sequence, against an inverter simulated from its own protocol.

The simulator here holds a rating reply and applies setters to it, framing
every answer with independently computed CRCs. That makes these tests evidence
about the sequence the backend performs - read, encode, send, require the
acknowledgement, re-read, compare - rather than about the production framing
helpers agreeing with themselves.
"""

from __future__ import annotations

from binascii import crc_hqx

import pytest

from custom_components.dessmonitor.local.drivers import LocalDevice
from custom_components.dessmonitor.local.protocol import ProtocolError
from custom_components.dessmonitor.local.settings import SettingNotWritable
from custom_components.dessmonitor.local.writer import (
    P17SettingsBackend,
    Pi30SettingsBackend,
    SettingsUnavailable,
    WriteHistory,
)

PI30_RATINGS = (
    "230.0 21.7 230.0 50.0 21.7 5000 4000 48.0 46.0 42.0 56.4 54.0 0 10 010 "
    "1 0 0 6 01 0 0 54.0 0 1"
).split(" ")
PI18_RATINGS = (
    "2300,217,2300,500,217,5000,5000,480,500,540,450,552,545,2,10,060,1,1,1,"
    "9,1,0,0,0,1,00"
).split(",")

_STUFFED = (0x28, 0x0A, 0x0D)


def _crc(content: bytes, *, escape: bool = True) -> bytes:
    raw = crc_hqx(content, 0).to_bytes(2, "big")
    if not escape:
        return raw
    return bytes(byte + 1 if byte in _STUFFED else byte for byte in raw)


def _device(protocol_id: str = "17") -> LocalDevice:
    return LocalDevice(
        driver_key="test",
        transport_device_code=2452,
        collector_address=1,
        device_address=1,
        entity_device_code=2452,
        serial="SN-TEST",
        model="Test inverter",
        firmware="1.0",
        metadata={"PI": protocol_id},
    )


class Pi30Inverter:
    """A PI30 inverter that answers its own ratings and applies setters.

    The setter decoding below is written from the published command table
    rather than from the integration's own setting table, so a wrong field
    index on either side shows up as a failed verification.
    """

    protocol_id = "30"
    escape_crc = True
    separator = " "
    voltages = {"PBCV": 8, "PSDV": 9, "PCVV": 10, "PBFT": 11, "PBDV": 22}
    codes = {"PBT": 12, "PGR": 15, "POP": 16, "PCP": 17}

    def __init__(self, *, ack: bool = True, apply: bool = True) -> None:
        self.fields = list(PI30_RATINGS)
        self.ack = ack
        self.apply = apply
        self.commands: list[str] = []
        self.timeout_commands: set[str] = set()
        # Command names this firmware answers NAK to, and what its next rating
        # reply says in field 13 after one.
        self.refused: tuple[str, ...] = ()
        self.after_refusal: str | None = None
        self._glitch: str | None = None
        self.offered = "002 010 020 030"
        self.offered_total = "010 080 100 110"

    async def send(self, payload: bytes, _code: int, _address: int) -> bytes:
        text = payload[:-3].decode("ascii")
        self.commands.append(text)
        if text in self.timeout_commands:
            raise TimeoutError(text)
        if text == "QPIRI":
            fields = list(self.fields)
            if self._glitch is not None:
                fields[13], self._glitch = self._glitch, None
            return self._data(" ".join(fields))
        if text == "QMUCHGCR":
            return self._data(self.offered)
        if text == "QMCHGCR":
            return self._data(self.offered_total)
        return self._setter(text)

    def _data(self, data: str) -> bytes:
        content = f"({data}".encode("ascii")
        return content + _crc(content) + b"\r"

    def _setter(self, text: str) -> bytes:
        ack = self.ack and not text.startswith(self.refused or ("-",))
        if ack and self.apply:
            self._apply(text)
        if not ack:
            self._glitch = self.after_refusal
        content = b"(ACK" if ack else b"(NAK"
        return content + _crc(content) + b"\r"

    def _apply(self, text: str) -> None:
        for command, index in self.voltages.items():
            if text.startswith(command):
                self.fields[index] = f"{float(text[len(command):]):04.1f}"
                return
        for command, index in self.codes.items():
            if text.startswith(command):
                self.fields[index] = str(int(text[len(command):]))
                return
        if text.startswith("MUCHGC"):
            self.fields[13] = str(int(text[6:], 10))
            return
        if text.startswith("MCHGC"):
            self.fields[14] = text[5:]
            return
        if text.startswith("MNCHGC"):
            self.fields[14] = text[7:]
            return
        if text.startswith("F"):
            self.fields[3] = f"{int(text[1:]):d}.0"
            return
        raise AssertionError(f"unexpected setter {text}")


class Pi18Inverter(Pi30Inverter):
    """A PI18 inverter, with the caret framing and tenths-of-a-volt fields."""

    protocol_id = "18"
    escape_crc = False
    separator = ","

    def __init__(self, *, ack: bool = True, apply: bool = True) -> None:
        super().__init__(ack=ack, apply=apply)
        self.fields = list(PI18_RATINGS)
        self.offered = "010,020,030,040,050,060,070,080"
        self.accepted_ac = "002,010,020,030"

    async def send(self, payload: bytes, _code: int, _address: int) -> bytes:
        assert payload[:2] in (b"^P", b"^S")
        text = payload[5:-3].decode("ascii")
        declared = int(payload[2:5])
        assert declared == len(text) + 3
        self.commands.append(text)
        if text in self.timeout_commands:
            raise TimeoutError(text)
        if payload[:2] == b"^P":
            replies = {
                "PIRI": ",".join(self.fields),
                "MCHGCR": self.offered,
                "MUCHGCR": self.accepted_ac,
            }
            if text not in replies:
                raise AssertionError(f"unexpected inquiry {text}")
            return self._data(replies[text])
        return self._setter(text)

    def _data(self, data: str) -> bytes:
        content = f"^D{len(data) + 3:03d}{data}".encode("ascii")
        return content + _crc(content, escape=False) + b"\r"

    def _setter(self, text: str) -> bytes:
        if self.ack and self.apply:
            self._apply(text)
        marker = b"^1" if self.ack else b"^0"
        return marker + _crc(marker, escape=False) + b"\r"

    def _apply(self, text: str) -> None:
        if text.startswith("MCHGV"):
            bulk, float_voltage = text[5:].split(",")
            self.fields[11], self.fields[12] = bulk, float_voltage
            return
        if text.startswith("BUCD"):
            recharge, redischarge = text[4:].split(",")
            self.fields[8], self.fields[9] = recharge, redischarge
            return
        if text.startswith("PSDV"):
            self.fields[10] = text[4:]
            return
        if text.startswith("MUCHGC"):
            self.fields[14] = text.split(",")[1]
            return
        if text.startswith("MCHGC"):
            self.fields[15] = text.split(",")[1]
            return
        for command, index in (("POP", 17), ("PSP", 23), ("PBT", 13)):
            if text.startswith(command):
                self.fields[index] = text[len(command):]
                return
        if text.startswith("PCP"):
            self.fields[18] = text[4:]
            return
        raise AssertionError(f"unexpected setter {text}")


def _backend(inverter):
    return Pi30SettingsBackend() if inverter.protocol_id == "30" else P17SettingsBackend()


def _fixture(inverter):
    return _backend(inverter), _device(inverter.protocol_id)


PROTOCOLS = [pytest.param(Pi30Inverter, id="pi30"), pytest.param(Pi18Inverter, id="pi18")]


@pytest.fixture(autouse=True)
def _no_settling_delay(monkeypatch) -> None:
    """Keep the settling wait out of the test clock, not out of the sequence."""
    monkeypatch.setattr(
        "custom_components.dessmonitor.local.writer._SETTLE_SECONDS", 0
    )


@pytest.mark.parametrize("inverter_class", PROTOCOLS)
async def test_a_read_reports_the_settings_the_inverter_answered_for(
    inverter_class,
) -> None:
    """Only fields the rating reply carried become settings."""
    inverter = inverter_class()
    backend, device = _fixture(inverter)

    snapshot = await backend.async_read(inverter.send, device)

    assert snapshot.values["output_source_priority"]
    assert snapshot.values["battery_bulk_voltage"]
    assert snapshot.setting("battery_bulk_voltage").unit == "V"
    controls, values = snapshot.template()
    # The template is the shape the cloud control API returns, so the entity
    # platforms consume a local device through the path they already use.
    assert controls["Battery Bulk Voltage"]["type"] == "value"
    assert controls["Battery Bulk Voltage"]["id"] == "battery_bulk_voltage"
    assert controls["Output Source Priority"]["type"] == "options"
    assert set(values) == set(snapshot.values)
    assert all(key not in values for key in snapshot.unreported)


@pytest.mark.parametrize("inverter_class", PROTOCOLS)
async def test_a_verified_write_is_sent_once_and_reports_the_new_value(
    inverter_class,
) -> None:
    """The write is finished only when the inverter reports the value itself."""
    inverter = inverter_class()
    backend, device = _fixture(inverter)

    outcome, snapshot = await backend.async_write(
        inverter.send, device, "battery_bulk_voltage", "57.0"
    )

    assert outcome.acknowledged is True
    assert outcome.verified is True
    assert outcome.reported == "57.0"
    assert outcome.error is None
    assert snapshot.values["battery_bulk_voltage"] == "57.0"
    setters = [command for command in inverter.commands if not command.startswith(("Q", "PIRI", "MCHGCR", "MUCHGCR"))]
    assert len(setters) == 1
    # The command name only, never the value, is what the probe evidence keeps.
    assert outcome.command in ("PCVV", "MCHGV")


@pytest.mark.parametrize("inverter_class", PROTOCOLS)
async def test_a_refused_write_is_reported_as_refused(inverter_class) -> None:
    """A NAK is not a success, and nothing about the setting is claimed."""
    inverter = inverter_class(ack=False)
    backend, device = _fixture(inverter)

    outcome, snapshot = await backend.async_write(
        inverter.send, device, "battery_bulk_voltage", "57.0"
    )

    assert outcome.acknowledged is False
    assert outcome.verified is False
    assert outcome.error == "the inverter refused the command"
    assert snapshot.values["battery_bulk_voltage"] != "57.0"


@pytest.mark.parametrize("inverter_class", PROTOCOLS)
async def test_an_acknowledged_write_the_readback_denies_is_not_a_success(
    inverter_class,
) -> None:
    """This is the case a cloud write can never tell an owner about.

    The command was accepted and the setting did not move. Reporting that as
    done is exactly the failure local control exists to remove, so the outcome
    names what the inverter still reports.
    """
    inverter = inverter_class(apply=False)
    backend, device = _fixture(inverter)

    outcome, _ = await backend.async_write(
        inverter.send, device, "battery_bulk_voltage", "57.0"
    )

    assert outcome.acknowledged is True
    assert outcome.verified is False
    assert "still reports" in outcome.error
    assert outcome.reported == ("56.4" if inverter.protocol_id == "30" else "55.2")


@pytest.mark.parametrize("inverter_class", PROTOCOLS)
async def test_a_setter_that_times_out_is_never_sent_twice(inverter_class) -> None:
    """A timeout frees this side only; the collector may still deliver it.

    Sending the command again could apply it twice, and on a link that carries
    one transaction at a time it also collides with the reply still coming
    back (#53). The question is answered by reading the setting instead.
    """
    inverter = inverter_class()
    backend, device = _fixture(inverter)
    setter = "PCVV57.0" if inverter.protocol_id == "30" else "MCHGV570,545"
    inverter.timeout_commands.add(setter)

    outcome, _ = await backend.async_write(
        inverter.send, device, "battery_bulk_voltage", "57.0"
    )

    assert inverter.commands.count(setter) == 1
    assert outcome.acknowledged is False
    assert outcome.verified is False
    assert "did not acknowledge" in outcome.error


@pytest.mark.parametrize("inverter_class", PROTOCOLS)
async def test_a_setter_that_timed_out_but_landed_is_still_verified(
    inverter_class,
) -> None:
    """What matters is the setting, not the acknowledgement."""
    inverter = inverter_class()
    backend, device = _fixture(inverter)
    setter = "PCVV57.0" if inverter.protocol_id == "30" else "MCHGV570,545"

    async def send(payload, code, address):
        text = (payload[:-3] if inverter.protocol_id == "30" else payload[5:-3]).decode(
            "ascii"
        )
        if text == setter:
            inverter.commands.append(text)
            inverter._apply(text)
            raise TimeoutError(text)
        return await inverter.send(payload, code, address)

    outcome, snapshot = await backend.async_write(
        send, device, "battery_bulk_voltage", "57.0"
    )

    assert inverter.commands.count(setter) == 1
    assert outcome.acknowledged is False
    assert outcome.verified is True
    assert snapshot.values["battery_bulk_voltage"] == "57.0"


@pytest.mark.parametrize("failure", ["fragment", "timeout"])
@pytest.mark.parametrize("inverter_class", PROTOCOLS)
async def test_one_unreadable_read_back_does_not_lose_a_write_that_landed(
    inverter_class, failure
) -> None:
    """The inverter in #121 answered the first read-back with five stray bytes.

    The setting had been sent and was never read again, so the write went out
    a second time through the cloud and no outcome was recorded.
    """
    inverter = inverter_class()
    backend, device = _fixture(inverter)
    replies = 0

    async def send(payload: bytes, code: int, address: int) -> bytes:
        nonlocal replies
        reply = await inverter.send(payload, code, address)
        if inverter.commands[-1] == backend.rating_command:
            replies += 1
            if replies == 2:
                if failure == "timeout":
                    raise TimeoutError
                return reply[:5]
        return reply

    outcome, snapshot = await backend.async_write(
        send, device, "battery_bulk_voltage", "57.0"
    )

    assert outcome.verified is True
    assert snapshot.values["battery_bulk_voltage"] == "57.0"
    setters = [c for c in inverter.commands if c.startswith(("PCVV", "MCHGV"))]
    assert len(setters) == 1


@pytest.mark.parametrize("inverter_class", PROTOCOLS)
async def test_a_read_back_that_stays_unreadable_is_not_a_success(
    inverter_class,
) -> None:
    """The second read is the last one, and its failure is the caller's."""
    inverter = inverter_class()
    backend, device = _fixture(inverter)
    replies = 0

    async def send(payload: bytes, code: int, address: int) -> bytes:
        nonlocal replies
        reply = await inverter.send(payload, code, address)
        if inverter.commands[-1] == backend.rating_command:
            replies += 1
            if replies > 1:
                return reply[:5]
        return reply

    with pytest.raises(ProtocolError):
        await backend.async_write(send, device, "battery_bulk_voltage", "57.0")
    assert replies == 3


async def test_a_composite_write_carries_the_value_the_inverter_reports_now() -> None:
    """The partner's value comes from a read taken during the write.

    ``MCHGV`` writes the bulk and float voltages together. If the float
    voltage were taken from the cached template, a change made on the
    inverter's own panel since the last poll would be written back to what it
    used to be. Here the panel change happens before the write, and the
    command has to carry the new value.
    """
    inverter = Pi18Inverter()
    backend, device = _fixture(inverter)
    stale = await backend.async_read(inverter.send, device)
    assert stale.values["battery_float_voltage"] == "54.5"

    # The owner changes the float voltage on the inverter's panel.
    inverter.fields[12] = "530"
    inverter.commands.clear()

    outcome, snapshot = await backend.async_write(
        inverter.send, device, "battery_bulk_voltage", "57.0", stale.enumerations
    )

    assert "MCHGV570,530" in inverter.commands
    assert outcome.verified is True
    assert snapshot.values["battery_float_voltage"] == "53.0"


@pytest.mark.parametrize("inverter_class", PROTOCOLS)
async def test_a_known_enumeration_is_not_read_again(inverter_class) -> None:
    """The list of accepted limits is a property of the model, not its state.

    Re-reading it on every write costs frames on a link that carries one
    transaction at a time, which is time the telemetry poll is not getting.
    """
    inverter = inverter_class()
    backend, device = _fixture(inverter)
    first = await backend.async_read(inverter.send, device)
    assert first.enumerations
    inverter.commands.clear()

    await backend.async_read(inverter.send, device, first.enumerations)

    assert [command for command in inverter.commands if "CHGCR" in command] == []


@pytest.mark.parametrize("inverter_class", PROTOCOLS)
async def test_an_unreported_setting_is_refused_before_anything_is_sent(
    inverter_class,
) -> None:
    """A write that could not be verified is not attempted."""
    inverter = inverter_class()
    backend, device = _fixture(inverter)
    inverter.commands.clear()

    with pytest.raises(SettingNotWritable, match="not a setting"):
        await backend.async_write(inverter.send, device, "not_a_setting", "1")

    assert not [
        command
        for command in inverter.commands
        if command not in ("QPIRI", "QMCHGCR", "QMUCHGCR", "PIRI", "MCHGCR", "MUCHGCR")
    ]


@pytest.mark.parametrize("inverter_class", PROTOCOLS)
async def test_a_rating_reply_with_nothing_recognisable_is_an_error(
    inverter_class,
) -> None:
    """A reply in an unknown layout is reported, not published field by field.

    Every field is read positionally, so a layout this integration does not
    know would otherwise be published as settings and written back to
    whatever those positions really hold.
    """
    inverter = inverter_class()
    backend, device = _fixture(inverter)
    inverter.fields = ["0"] * 3

    with pytest.raises(SettingsUnavailable):
        await backend.async_read(inverter.send, device)


@pytest.mark.parametrize("inverter_class", PROTOCOLS)
async def test_an_enumerated_limit_writes_the_inverters_own_spelling(
    inverter_class,
) -> None:
    """``QPIRI`` answers 10 where the list offers 010; the list wins."""
    inverter = inverter_class()
    backend, device = _fixture(inverter)
    key = (
        "max_ac_charging_current"
        if inverter.protocol_id == "30"
        else "max_charging_current"
    )

    snapshot = await backend.async_read(inverter.send, device)
    assert snapshot.values[key] in ("010", "060")

    outcome, _ = await backend.async_write(inverter.send, device, key, "020")

    assert outcome.verified is True
    assert outcome.requested == "020"


@pytest.mark.parametrize("amps", ["080", "110"])
async def test_the_total_charging_limit_leaves_the_utility_limit_alone(amps) -> None:
    """Both forms of the command move field 14 and nothing else (#123)."""
    inverter = Pi30Inverter()
    backend, device = _fixture(inverter)
    before = list(inverter.fields)

    outcome, _ = await backend.async_write(
        inverter.send, device, "max_charging_current", amps
    )

    assert outcome.verified is True
    assert outcome.previous == "010"
    assert [i for i, value in enumerate(inverter.fields) if value != before[i]] == [14]


def _setters(inverter) -> list[str]:
    return [command for command in inverter.commands if not command.startswith("Q")]


async def test_a_refused_total_limit_is_tried_in_its_other_form() -> None:
    """A devcode 2428 inverter lists 070 and refuses MCHGC070 (#123)."""
    inverter = Pi30Inverter()
    inverter.refused = ("MCHGC",)
    backend, device = _fixture(inverter)
    before = list(inverter.fields)

    outcome, snapshot = await backend.async_write(
        inverter.send, device, "max_charging_current", "080"
    )

    assert _setters(inverter) == ["MCHGC080", "MNCHGC0080"]
    assert outcome.verified is True
    assert outcome.error is None
    assert outcome.command == "MCHGC, MNCHGC"
    assert snapshot.values["max_charging_current"] == "080"
    assert [i for i, value in enumerate(inverter.fields) if value != before[i]] == [14]


@pytest.mark.parametrize("amps", ["080", "110"])
async def test_an_accepted_total_limit_is_sent_once(amps) -> None:
    inverter = Pi30Inverter()
    backend, device = _fixture(inverter)

    await backend.async_write(inverter.send, device, "max_charging_current", amps)

    assert len(_setters(inverter)) == 1


async def test_an_unanswered_total_limit_is_not_followed_by_another_command() -> None:
    """Only a refusal says the first command did nothing."""
    inverter = Pi30Inverter()
    inverter.timeout_commands.add("MCHGC080")
    backend, device = _fixture(inverter)

    outcome, _ = await backend.async_write(
        inverter.send, device, "max_charging_current", "080"
    )

    assert _setters(inverter) == ["MCHGC080"]
    assert outcome.verified is False


async def test_a_refused_write_keeps_the_values_read_before_it() -> None:
    """The first reply after a refusal had 188 A in the utility limit (#123)."""
    inverter = Pi30Inverter()
    inverter.refused = ("MUCHGC",)
    inverter.after_refusal = "188"
    backend, device = _fixture(inverter)

    outcome, snapshot = await backend.async_write(
        inverter.send, device, "max_ac_charging_current", "030"
    )

    assert outcome.verified is False
    assert outcome.error == "the inverter refused the command"
    assert snapshot.values["max_ac_charging_current"] == "010"
    assert outcome.ratings_before.split()[13] == "10"
    assert outcome.ratings_after.split()[13] == "188"
    # One read before the command and one after: nothing has to settle.
    assert inverter.commands.count("QPIRI") == 2


async def test_a_refusal_stands_when_the_read_after_it_fails() -> None:
    inverter = Pi30Inverter(ack=False)
    backend, device = _fixture(inverter)

    async def send(payload: bytes, code: int, address: int) -> bytes:
        if _setters(inverter):
            raise TimeoutError("no reply")
        return await inverter.send(payload, code, address)

    outcome, snapshot = await backend.async_write(
        send, device, "output_source_priority", "2"
    )

    assert outcome.error == "the inverter refused the command"
    assert outcome.ratings_after is None
    assert snapshot.values["output_source_priority"] == "0"


async def test_a_value_that_is_not_recognised_is_kept_for_the_download() -> None:
    """A refused write needs what the inverter sent, not only its absence (#123)."""
    inverter = Pi30Inverter()
    inverter.fields[13] = "33"
    backend, device = _fixture(inverter)

    snapshot = await backend.async_read(inverter.send, device)

    assert "max_ac_charging_current" in snapshot.unreported
    assert snapshot.unrecognised["max_ac_charging_current"] == "33"


async def test_a_list_the_inverter_does_not_give_costs_a_write_one_request() -> None:
    """The next refresh still asks for it again."""
    inverter = Pi30Inverter()
    inverter.timeout_commands.add("QMCHGCR")
    backend, device = _fixture(inverter)

    outcome, snapshot = await backend.async_write(
        inverter.send, device, "output_source_priority", "2"
    )

    assert outcome.verified is True
    assert inverter.commands.count("QMCHGCR") == 1
    inverter.timeout_commands.clear()
    again = await backend.async_read(inverter.send, device, snapshot.enumerations)
    assert again.values["max_charging_current"] == "010"


def test_the_write_history_keeps_the_most_recent_outcomes() -> None:
    """The diagnostics download carries a bounded record, newest last."""
    from custom_components.dessmonitor.local.writer import (
        MAX_WRITE_HISTORY,
        WriteOutcome,
    )

    history = WriteHistory()
    for index in range(MAX_WRITE_HISTORY + 5):
        history.record(
            WriteOutcome(key="battery_bulk_voltage", command="PCVV", requested=str(index))
        )

    assert len(history.outcomes) == MAX_WRITE_HISTORY
    assert history.outcomes[-1]["requested"] == str(MAX_WRITE_HISTORY + 4)
    assert "value" not in history.outcomes[-1]["command"]
