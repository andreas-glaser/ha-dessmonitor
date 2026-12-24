"""Shared control-value handling, independent of local telemetry pushes."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

TRANSPORT_CLOUD = "cloud"
TRANSPORT_LOCAL = "local"


@dataclass(frozen=True, slots=True)
class ControlWriteResult:
    """What one accepted control write is known to have achieved.

    ``verified`` is the difference between the two transports. The cloud
    accepts a write and says nothing about whether the inverter applied it, so
    a cloud write reports ``False``. A local write is only reported at all once
    the inverter has acknowledged the command and reported the new value, so it
    reports ``True``.
    """

    value: str
    transport: str
    verified: bool


@runtime_checkable
class ControlCoordinator(Protocol):
    """What the control platforms need of whichever coordinator they are given.

    ``select``, ``number``, ``button``, ``time`` and ``text`` are forwarded
    for a local entry as well as a cloud one, so they are set up against two
    classes that share no base: ``DessMonitorDataUpdateCoordinator`` and
    ``DessMonitorLocalCoordinator``. Everything below is reached on the
    coordinator by name, from entity code that cannot tell which one it has,
    and a name present on one and absent on the other is an ``AttributeError``
    on the first coordinator update - in local-only mode only, where the test
    suite is thinnest and no maintainer runs a collector.

    So the surface is written down here and
    ``tests/test_control_coordinator_contract.py`` holds both classes to it.
    Anything a platform reaches for through ``getattr`` with a default is
    deliberately *not* here: that is how an attribute only one transport has
    is consumed safely, and ``cloud_control_snapshot`` below is the example.

    The platforms still annotate their coordinator as the cloud class and cast
    to it, so mypy does not police the call sites; the test does.
    """

    data: dict[str, Any] | None
    cloud_revision: int
    ctrl_value_cache: dict[str, dict[str, Any]]

    def async_add_listener(self, update_callback: Any, context: Any = None) -> Any:
        """Register a callback for entity discovery to retry on."""

    def record_control_write(self, sn: str, field_id: str, value: str) -> None:
        """Cache a setting Home Assistant has just written."""

    async def async_get_controls_with_values(
        self, pn: str, devcode: int, devaddr: int, sn: str
    ) -> tuple[dict[str, Any], dict[str, str]]:
        """Return a device's control definitions and their current values."""

    async def async_set_control_value(
        self, sn: str, param_id: str, value: str, *, control_name: str = ""
    ) -> ControlWriteResult:
        """Write one control and report which transport carried it."""


def inverter_value(coordinator: Any, sn: str, param_id: str) -> str | None:
    """Return what the inverter itself reports for a control, if it can say."""
    readback = getattr(coordinator, "control_readback", None)
    return None if readback is None else control_value(readback(sn, param_id))


def control_available(coordinator: Any, sn: str, param_id: str) -> bool:
    """Return whether the only transport of a control is there to use."""
    available = getattr(coordinator, "control_available", None)
    return True if available is None else available(sn, param_id)


def next_write_transport(
    coordinator: Any, sn: str, param_id: str, value: str | None
) -> str:
    """Return the transport a write of this control would try first."""
    transport = getattr(coordinator, "write_transport", None)
    return TRANSPORT_CLOUD if transport is None else transport(sn, param_id, value)


_MISSING = {
    "",
    "null",
    "none",
    "unknown",
    "unavailable",
    "n/a",
    "na",
    "-",
    "--",
    "nan",
    "inf",
    "+inf",
    "-inf",
    "infinity",
    "+infinity",
    "-infinity",
}


def control_value(raw: Any) -> str | None:
    """Accept scalar values, including zero, without caching API placeholders."""
    if not isinstance(raw, (str, int, float)) or isinstance(raw, bool):
        return None
    value = str(raw).strip()
    return None if value.casefold() in _MISSING else value


def _as_number(value: Any) -> float | None:
    """Return a value's numeric form, or None when it is not a number.

    A label such as "60Hz" or "220Vac" is not, which is what keeps the
    comparison below from matching a unit-suffixed label to a bare figure.
    """
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return None


def option_key_for(options: dict[str, Any], value: str) -> str | None:
    """Return the API key an option value corresponds to, or None for no option.

    A vendor does not always report a setting in the spelling it offers for it.
    Devcode 2376 answers 60.0 for an Output Frequency whose options are keyed
    "50.00" and "60.00", and a string comparison never matched, so the select
    read unknown and the field stayed on the list of values to read again on
    every cloud revision - each read a live request to the inverter.

    Keys and labels are compared as given first, then as numbers, and last
    with case and surrounding space ignored: devcode 2428 answers "User" for a
    Battery Type whose own third option is spelled "USER", and the entity read
    unknown beside a control holding the right setting (#99). A word is only
    accepted when exactly one option answers to it, so a list that spells two
    options the same but for their case still resolves to nothing rather than
    to whichever came first.

    The key is returned in the vendor's own spelling, because that is what a
    write has to send.
    """
    for key, label in options.items():
        if value == str(key) or value == str(label):
            return str(key)
    number = _as_number(value)
    if number is not None:
        for key, label in options.items():
            if _as_number(key) == number or _as_number(label) == number:
                return str(key)
        return None
    folded = value.strip().casefold()
    if not folded:
        return None
    matched = {
        str(key)
        for key, label in options.items()
        if folded in (str(key).strip().casefold(), str(label).strip().casefold())
    }
    if len(matched) == 1:
        return matched.pop()
    return None


def setting_value(config: dict[str, Any], raw: Any) -> str | None:
    """A select value must be an API key or one of that control's labels."""
    value = control_value(raw)
    if value is None:
        return None
    options = config.get("options", {})
    if config.get("type") == "options" and options:
        allowed = {str(item) for item in (*options.keys(), *options.values())}
        if value in allowed:
            return value
        # Same setting, different spelling: keep the API's key, not the
        # vendor's rendering of it.
        return option_key_for(options, value)
    return value


def same_setting(config: dict[str, Any], first: Any, second: Any) -> bool:
    """Whether two spellings name one setting, such as a key and its label."""
    if first == second:
        return True
    if first is None or second is None:
        return False
    options = config.get("options", {})
    if config.get("type") == "options" and options:
        key = option_key_for(options, str(first))
        return key is not None and key == option_key_for(options, str(second))
    number = _as_number(first)
    return number is not None and number == _as_number(second)


def cloud_control_snapshot(
    coordinator: Any, serial: str
) -> tuple[object, list[dict[str, Any]]]:
    """Read the original cloud snapshot, never its local-generated Timestamp."""
    cached = getattr(coordinator, "_cached_cloud_data", None)
    if isinstance(cached, dict) and serial in cached:
        points = cached[serial].get("data", [])
        for point in points:
            if point.get("title") == "Timestamp" and point.get("val"):
                return ("timestamp", point["val"]), points
    else:
        points = (coordinator.data or {}).get(serial, {}).get("data", [])
    return ("revision", coordinator.cloud_revision), points


def first_control_value(points: list[dict[str, Any]], *names: str) -> str | None:
    """Return the value of the first named reading that carries one.

    ``find_control_value`` treats its names as a set and so answers with
    whichever reading the payload lists first. Where one title is known to
    carry a control's setting and another its live measurement, that is the
    wrong one half the time, so precedence is decided by the caller's order.
    """
    for name in names:
        value = find_control_value(points, name)
        if value is not None:
            return value
    return None


def find_control_value(points: list[dict[str, Any]], *names: str) -> str | None:
    """Match the exact control name; Main and Current priorities are distinct."""
    wanted = {name.strip().casefold() for name in names}
    for point in points:
        if str(point.get("title", "")).strip().casefold() in wanted:
            value = control_value(point.get("val"))
            if value is not None:
                return value
    return None
