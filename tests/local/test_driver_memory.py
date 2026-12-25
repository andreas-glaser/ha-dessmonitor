"""The local protocol remembered across a restart, and what is left on removal."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.dessmonitor.const import (
    CONF_LOCAL_COLLECTOR_IP,
    CONF_LOCAL_LISTEN_IP,
    CONF_LOCAL_POLL_INTERVAL,
    CONF_LOCAL_TCP_PORT,
    CONF_LOCAL_UDP_PORT,
    DOMAIN,
)
from custom_components.dessmonitor.local.coordinator import DessMonitorLocalCoordinator
from custom_components.dessmonitor.local.driver_memory import DriverMemory
from custom_components.dessmonitor.storage import (
    async_remove_entry_stores,
    entry_store,
)
from tests.local.test_coordinator import SimulatedCollector, _wait_until
from tests.local.test_hybrid import _hybrid_coordinator

pytestmark = pytest.mark.usefixtures("socket_enabled")

COLLECTOR_IP = "127.0.0.1"
STORE = f"{DOMAIN}_entry-1_local_driver"


async def _first_protocol_asked(hass: HomeAssistant, protocol_id: str) -> str:
    """Start as Home Assistant does, read the inverter once, and stop."""
    memory = DriverMemory(hass, "entry-1")
    await memory.async_load()
    coordinator = DessMonitorLocalCoordinator(
        hass,
        {
            CONF_LOCAL_LISTEN_IP: "127.0.0.1",
            CONF_LOCAL_COLLECTOR_IP: COLLECTOR_IP,
            CONF_LOCAL_TCP_PORT: 0,
            CONF_LOCAL_UDP_PORT: 9,
            CONF_LOCAL_POLL_INTERVAL: 2,
        },
        driver_memory=memory,
    )
    await coordinator.async_setup()
    collector = SimulatedCollector(coordinator._server.listening_port, protocol_id)
    try:
        await collector.start()
        await _wait_until(lambda: bool(coordinator.data))
    finally:
        await collector.stop()
        await coordinator.async_shutdown()
    return coordinator._probe.attempts[0].protocol


async def test_the_next_start_asks_the_protocol_that_worked(
    hass: HomeAssistant, hass_storage: dict[str, Any]
) -> None:
    assert await _first_protocol_asked(hass, "30") == "p17"
    assert hass_storage[STORE]["data"] == {COLLECTOR_IP: "pi30"}

    assert await _first_protocol_asked(hass, "30") == "pi30"


async def test_a_replaced_inverter_is_found_and_remembered(
    hass: HomeAssistant, hass_storage: dict[str, Any]
) -> None:
    await _first_protocol_asked(hass, "18")
    assert hass_storage[STORE]["data"] == {COLLECTOR_IP: "p17"}

    await _first_protocol_asked(hass, "30")
    assert hass_storage[STORE]["data"] == {COLLECTOR_IP: "pi30"}


@pytest.mark.parametrize("stored", [["pi30"], {COLLECTOR_IP: 7}, "pi30"])
async def test_a_damaged_store_is_ignored(
    hass: HomeAssistant, hass_storage: dict[str, Any], stored: Any
) -> None:
    hass_storage[STORE] = {"version": 1, "key": STORE, "data": stored}
    memory = DriverMemory(hass, "entry-1")

    await memory.async_load()

    assert memory.recall(COLLECTOR_IP) is None


async def test_removing_an_entry_deletes_what_it_stored(
    hass: HomeAssistant, hass_storage: dict[str, Any]
) -> None:
    """The login token stayed on disk for an account the owner had removed."""
    entry = MockConfigEntry(domain=DOMAIN, entry_id="entry-1")
    entry.add_to_hass(hass)
    # Spelled out: a renamed file would lose every installation's data.
    names = [
        f"{DOMAIN}_entry-1_{kind}"
        for kind in ("auth", "cloud_snapshot", "qed", "local_driver")
    ]
    for name in (*names, f"{DOMAIN}_entry-2_auth"):
        hass_storage[name] = {"version": 1, "key": name, "data": {}}

    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()

    assert not set(names) & set(hass_storage)
    assert f"{DOMAIN}_entry-2_auth" in hass_storage


def test_only_a_listed_store_can_be_opened(hass: HomeAssistant) -> None:
    """A store missing from the list would outlive its entry."""
    with pytest.raises(ValueError):
        entry_store(hass, "entry-1", "something_new")


async def test_a_waiting_save_does_not_bring_a_removed_file_back(
    hass: HomeAssistant, hass_storage: dict[str, Any]
) -> None:
    """The daily energy is saved ten seconds late, which can be after removal."""
    coordinator = _hybrid_coordinator(hass)
    store = f"{DOMAIN}_hybrid-test_qed"
    coordinator._qed_readings = {"SN": ("2026-12-26", 4.5)}
    coordinator._qed_unsaved = True
    coordinator._qed_store.async_delay_save(coordinator._qed_records, 10)

    await coordinator.async_shutdown()
    # Kept for a reload, which stops the entry in the same way.
    assert hass_storage[store]["data"] == {"SN": ["2026-12-26", 4.5, "local_qed"]}

    await async_remove_entry_stores(hass, "hybrid-test")
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=30))
    await hass.async_block_till_done()
    assert store not in hass_storage
