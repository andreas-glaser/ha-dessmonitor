"""The surface the control platforms need of whichever coordinator they get.

``select``, ``number``, ``button``, ``time`` and ``text`` are forwarded for a
local entry as well as a cloud one, so they are set up against two classes
that share no base: ``DessMonitorDataUpdateCoordinator`` and
``DessMonitorLocalCoordinator``. The entity code reaches for everything in
``ControlCoordinator`` by name and cannot tell which one it has, so a name
present on one and absent on the other is an ``AttributeError`` on the first
coordinator update - in local-only mode only, which is the mode no maintainer
can run and the one the suite covers least.

That is not a hypothetical. While fixing #96 a method was added to the cloud
coordinator and called from ``select`` and ``number``, both of which a local
entry publishes, and nothing in the suite said that local mode would now
crash. These tests are what says it.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

from homeassistant.core import HomeAssistant

from custom_components.dessmonitor import DessMonitorDataUpdateCoordinator
from custom_components.dessmonitor.const import (
    CONF_LOCAL_COLLECTOR_IP,
    CONF_LOCAL_CONTROL,
    CONF_LOCAL_LISTEN_IP,
    CONF_LOCAL_TCP_PORT,
    CONF_LOCAL_UDP_PORT,
    LOCAL_CONTROL_ENABLED,
)
from custom_components.dessmonitor.control_values import ControlCoordinator
from custom_components.dessmonitor.local.coordinator import DessMonitorLocalCoordinator
from custom_components.dessmonitor.local.hybrid import DessMonitorHybridCoordinator

LOCAL_CONFIG = {
    CONF_LOCAL_LISTEN_IP: "127.0.0.1",
    CONF_LOCAL_COLLECTOR_IP: "127.0.0.2",
    CONF_LOCAL_TCP_PORT: 0,
    CONF_LOCAL_UDP_PORT: 9,
    CONF_LOCAL_CONTROL: LOCAL_CONTROL_ENABLED,
}


def _api() -> MagicMock:
    return MagicMock(token="token", secret="secret", close=AsyncMock())


async def _coordinators(hass: HomeAssistant) -> list:
    """Every coordinator a control platform is ever set up against."""
    return [
        DessMonitorDataUpdateCoordinator(hass, _api(), 300, entry_id="cloud"),
        DessMonitorLocalCoordinator(hass, dict(LOCAL_CONFIG)),
        DessMonitorHybridCoordinator(
            hass, _api(), 300, dict(LOCAL_CONFIG), "hybrid"
        ),
    ]


async def test_every_coordinator_meets_the_control_contract(
    hass: HomeAssistant,
) -> None:
    """A name on one transport and not the other crashes only the other one."""
    for coordinator in await _coordinators(hass):
        try:
            missing = sorted(
                name
                for name in ControlCoordinator.__protocol_attrs__
                if not hasattr(coordinator, name)
            )
            assert not missing, (
                f"{type(coordinator).__name__} is missing {missing}, which the "
                "control platforms reach for by name. Add it there as well, or "
                "consume it through getattr with a default."
            )
            assert isinstance(coordinator, ControlCoordinator)
        finally:
            await coordinator.async_shutdown()


async def test_the_contract_covers_what_the_platforms_actually_reach_for(
    hass: HomeAssistant,
) -> None:
    """The written surface has to be the real one, or it documents nothing.

    Read off the platform modules rather than trusted: a new ``coordinator.x``
    in one of them is exactly the change that would otherwise reach local-only
    mode untested. Anything taken through ``getattr`` with a default is
    deliberately excluded, because that is the safe way to consume an
    attribute only one transport has.
    """
    import re
    from pathlib import Path

    import custom_components.dessmonitor as package

    root = Path(package.__file__).parent
    platforms = (
        "select.py",
        "number.py",
        "button.py",
        "temporal_controls.py",
        "entity_loader.py",
        "control_values.py",
    )
    guarded = set()
    reached = set()
    for name in platforms:
        source = (root / name).read_text()
        guarded.update(re.findall(r"getattr\(\s*coordinator\s*,\s*\"(\w+)\"", source))
        reached.update(re.findall(r"\bcoordinator\.(\w+)\b", source))

    undeclared = sorted(
        name
        for name in reached - guarded
        if not name.startswith("_") and name not in ControlCoordinator.__protocol_attrs__
    )
    assert not undeclared, (
        f"the control platforms reach for {undeclared} on a coordinator that "
        "may be either transport's, and ControlCoordinator does not declare "
        "it. Declare it and give both classes the member, or read it through "
        "getattr with a default."
    )
