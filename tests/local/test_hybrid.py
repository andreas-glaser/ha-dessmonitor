"""Tests for preferred-local data merging and cloud fallback."""

from __future__ import annotations

import asyncio
import copy
from binascii import crc_hqx
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import UpdateFailed

from custom_components.dessmonitor import DessMonitorDataUpdateCoordinator
from custom_components.dessmonitor.const import (
    CONF_LOCAL_COLLECTOR_IP,
    CONF_LOCAL_COLLECTOR_IPS,
    CONF_LOCAL_LISTEN_IP,
    CONF_LOCAL_TCP_PORT,
    CONF_LOCAL_UDP_PORT,
)
from custom_components.dessmonitor.local import felicity, hybrid
from custom_components.dessmonitor.local.hybrid import (
    DessMonitorHybridCoordinator,
    merge_cloud_and_local,
)
from custom_components.dessmonitor.sensor import _build_sensor_entities
from custom_components.dessmonitor.support_report import short_identity


def _cloud_payload() -> dict:
    return {
        "CLOUD-SERIAL": {
            "collector": {"pn": "COLLECTOR-1"},
            "device": {"devcode": 2452, "devaddr": 1, "alias": "Main"},
            "data": [
                {"title": "Grid voltage", "val": 228, "unit": "V"},
                {"title": "AC output active power", "val": 700, "unit": "W"},
                {"title": "Cloud only", "val": 123, "unit": ""},
            ],
        }
    }


def _local_payload() -> dict:
    return {
        "LOCAL-SERIAL": {
            "collector": {"pn": "COLLECTOR-1"},
            "device": {"devcode": 2452, "devaddr": 1},
            "data": [
                {"title": "Grid Voltage", "val": 231.2, "unit": "V"},
                {"title": "Output Active Power", "val": 900, "unit": "W"},
            ],
        }
    }


def test_unaddressed_ascii_requires_a_serial_match() -> None:
    local = _local_payload()
    local["LOCAL-SERIAL"]["device"]["local_address_verified"] = False
    merged = merge_cloud_and_local(_cloud_payload(), local, local_available=True)
    values = {point["title"]: point["val"] for point in merged["CLOUD-SERIAL"]["data"]}
    assert values["AC output active power"] == 700
    assert values["Data Source"] == "Cloud"

    local["CLOUD-SERIAL"] = local.pop("LOCAL-SERIAL")
    merged = merge_cloud_and_local(_cloud_payload(), local, local_available=True)
    values = {point["title"]: point["val"] for point in merged["CLOUD-SERIAL"]["data"]}
    assert values["Output Active Power"] == 900
    assert values["Data Source"] == "Local"


def test_one_inverter_behind_one_collector_pairs_despite_the_address() -> None:
    """The refusal that cost #61 a working local mode until the owner guessed.

    Discovery pairs on whichever RS485 address answers first - 5 on that
    collector - and the cloud's record carried a different one, so local
    telemetry flowed and the overlay declined it in silence. With one device
    on each side of one collector there is nothing the pairing can get wrong.
    """
    local = _local_payload()
    local["LOCAL-SERIAL"]["device"]["devaddr"] = 5

    merged = merge_cloud_and_local(_cloud_payload(), local, local_available=True)
    values = {point["title"]: point["val"] for point in merged["CLOUD-SERIAL"]["data"]}

    assert values["Data Source"] == "Local"
    assert values["Output Active Power"] == 900


def test_a_second_cloud_device_on_the_collector_refuses_the_pairing() -> None:
    """A wrong pairing publishes one inverter's readings on another's entities."""
    cloud = _cloud_payload()
    cloud["SECOND-CLOUD-SERIAL"] = {
        "collector": {"pn": "COLLECTOR-1"},
        "device": {"devcode": 2452, "devaddr": 2, "alias": "Second"},
        "data": [{"title": "Grid voltage", "val": 229, "unit": "V"}],
    }
    local = _local_payload()
    local["LOCAL-SERIAL"]["device"]["devaddr"] = 5

    merged = merge_cloud_and_local(cloud, local, local_available=True)

    for serial in ("CLOUD-SERIAL", "SECOND-CLOUD-SERIAL"):
        values = {point["title"]: point["val"] for point in merged[serial]["data"]}
        assert values["Data Source"] == "Cloud"


def test_a_second_local_device_on_the_collector_refuses_the_pairing() -> None:
    """Two local devices and one cloud record is not an unambiguous pairing."""
    local = _local_payload()
    local["LOCAL-SERIAL"]["device"]["devaddr"] = 5
    local["SECOND-LOCAL-SERIAL"] = {
        "collector": {"pn": "COLLECTOR-1"},
        "device": {"devcode": 2452, "devaddr": 6},
        "data": [{"title": "Grid Voltage", "val": 232.0, "unit": "V"}],
    }

    merged = merge_cloud_and_local(_cloud_payload(), local, local_available=True)
    values = {point["title"]: point["val"] for point in merged["CLOUD-SERIAL"]["data"]}

    assert values["Data Source"] == "Cloud"
    assert values["Grid voltage"] == 228


def test_an_unverified_address_is_not_paired_by_being_the_only_one() -> None:
    """An ASCII driver that cannot confirm its address still needs a serial."""
    local = _local_payload()
    local["LOCAL-SERIAL"]["device"]["devaddr"] = 5
    local["LOCAL-SERIAL"]["device"]["local_address_verified"] = False

    merged = merge_cloud_and_local(_cloud_payload(), local, local_available=True)
    values = {point["title"]: point["val"] for point in merged["CLOUD-SERIAL"]["data"]}

    assert values["Data Source"] == "Cloud"


def test_another_collector_is_not_paired_by_being_the_only_one() -> None:
    """Being alone is only evidence within one collector."""
    local = _local_payload()
    local["LOCAL-SERIAL"]["collector"]["pn"] = "OTHER-COLLECTOR"
    local["LOCAL-SERIAL"]["device"]["devaddr"] = 5

    merged = merge_cloud_and_local(_cloud_payload(), local, local_available=True)
    values = {point["title"]: point["val"] for point in merged["CLOUD-SERIAL"]["data"]}

    assert values["Data Source"] == "Cloud"


def test_an_unpairable_local_address_is_reported_with_what_to_set(caplog) -> None:
    """The silent refusal is what cost #61 weeks; it now names the addresses."""
    from custom_components.dessmonitor.local import hybrid

    hybrid._REPORTED_UNPAIRED_LOCAL.clear()
    cloud = _cloud_payload()
    cloud["SECOND-CLOUD-SERIAL"] = {
        "collector": {"pn": "COLLECTOR-1"},
        "device": {"devcode": 2452, "devaddr": 2, "alias": "Second"},
        "data": [{"title": "Grid voltage", "val": 229, "unit": "V"}],
    }
    local = _local_payload()
    local["LOCAL-SERIAL"]["device"]["devaddr"] = 5

    with caplog.at_level("WARNING"):
        merge_cloud_and_local(cloud, local, local_available=True)

    assert "answered locally for RS485 address(es) 5" in caplog.text
    assert short_identity("COLLECTOR-1") in caplog.text
    assert "Inverter address" in caplog.text

    # Said once, not on every poll.
    caplog.clear()
    with caplog.at_level("WARNING"):
        merge_cloud_and_local(cloud, local, local_available=True)
    assert caplog.text == ""


def test_a_paired_collector_reports_nothing(caplog) -> None:
    from custom_components.dessmonitor.local import hybrid

    hybrid._REPORTED_UNPAIRED_LOCAL.clear()

    with caplog.at_level("WARNING"):
        merge_cloud_and_local(_cloud_payload(), _local_payload(), local_available=True)

    assert caplog.text == ""


def test_healthy_local_values_overlay_matching_cloud_device() -> None:
    """The cloud entity identity is retained while local values win by title."""
    merged = merge_cloud_and_local(
        _cloud_payload(), _local_payload(), local_available=True
    )

    assert set(merged) == {"CLOUD-SERIAL"}
    points = {point["title"]: point["val"] for point in merged["CLOUD-SERIAL"]["data"]}
    assert points["Grid Voltage"] == 231.2
    assert points["Output Active Power"] == 900
    assert points["Cloud only"] == 123
    assert points["Data Source"] == "Local"


def test_local_outage_falls_back_to_cloud_values() -> None:
    """Unhealthy local state is never served as current telemetry."""
    merged = merge_cloud_and_local(
        _cloud_payload(), _local_payload(), local_available=False
    )
    points = {point["title"]: point["val"] for point in merged["CLOUD-SERIAL"]["data"]}
    assert points["Grid voltage"] == 228
    assert points["AC output active power"] == 700
    assert points["Data Source"] == "Cloud"


def test_dual_pv_local_overlay_and_cloud_fallback_keep_existing_titles() -> None:
    """Local PV powers replace cloud values only while their query succeeds."""
    cloud = {
        "AXPERT": {
            "collector": {"pn": "COLLECTOR-1"},
            "device": {"devcode": 2449, "devaddr": 0},
            "data": [
                {"title": "PV1 Charging Power", "val": 100, "unit": "W"},
                {"title": "PV2 Charging power", "val": 200, "unit": "W"},
                {"title": "outpower", "val": 0.3, "unit": "kW"},
            ],
        }
    }
    local = {
        "AXPERT": {
            "collector": {"pn": "COLLECTOR-1"},
            "device": {"devaddr": 0},
            "data": [
                {"title": "PV1 Charger Power", "val": 1088, "unit": "W"},
                {"title": "PV2 Charger Power", "val": 1881, "unit": "W"},
                {"title": "outpower", "val": 2.969, "unit": "kW"},
            ],
        }
    }
    overlay = merge_cloud_and_local(cloud, local, local_available=True)
    active = {p["title"]: p["val"] for p in overlay["AXPERT"]["data"]}
    assert (active["PV1 Charger Power"], active["PV2 Charger Power"]) == (1088, 1881)
    assert active["outpower"] == 2.969

    fallback = merge_cloud_and_local(cloud, {}, local_available=False)
    stale = {p["title"]: p["val"] for p in fallback["AXPERT"]["data"]}
    assert (stale["PV1 Charging Power"], stale["PV2 Charging power"]) == (100, 200)
    assert stale["outpower"] == 0.3


def test_unrelated_collector_is_not_overlaid() -> None:
    """An unrelated local device cannot create a second hybrid identity."""
    local = _local_payload()
    local["LOCAL-SERIAL"]["collector"]["pn"] = "OTHER-COLLECTOR"
    merged = merge_cloud_and_local(_cloud_payload(), local, local_available=True)

    assert set(merged) == {"CLOUD-SERIAL"}
    cloud_points = {
        point["title"]: point["val"] for point in merged["CLOUD-SERIAL"]["data"]
    }
    assert cloud_points["Grid voltage"] == 228
    assert cloud_points["Data Source"] == "Cloud"


def test_local_only_snapshot_waits_for_canonical_cloud_identity() -> None:
    """Hybrid never invents entity IDs before the API or cache can map them."""
    assert merge_cloud_and_local({}, _local_payload(), local_available=True) == {}


def test_merge_does_not_mutate_coordinator_snapshots() -> None:
    """Push updates can safely reuse source snapshots across refreshes."""
    cloud = _cloud_payload()
    local = _local_payload()
    original_cloud = copy.deepcopy(cloud)
    original_local = copy.deepcopy(local)

    merge_cloud_and_local(cloud, local, local_available=True)

    assert cloud == original_cloud
    assert local == original_local


def test_partial_local_availability_falls_back_per_collector() -> None:
    """One failed local route cannot demote healthy routes or lose cloud data."""
    cloud = _cloud_payload()
    cloud["SECOND-CLOUD-SERIAL"] = {
        "collector": {"pn": "COLLECTOR-2"},
        "device": {"devcode": 2452, "devaddr": 1, "alias": "Second"},
        "data": [{"title": "Grid voltage", "val": 229, "unit": "V"}],
    }

    merged = merge_cloud_and_local(cloud, _local_payload(), local_available=True)
    first = {point["title"]: point["val"] for point in merged["CLOUD-SERIAL"]["data"]}
    second = {
        point["title"]: point["val"] for point in merged["SECOND-CLOUD-SERIAL"]["data"]
    }

    assert first["Data Source"] == "Local"
    assert first["Grid Voltage"] == 231.2
    assert second["Data Source"] == "Cloud"
    assert second["Grid voltage"] == 229


def _hybrid_coordinator(
    hass: HomeAssistant, *collector_ips: str
) -> DessMonitorHybridCoordinator:
    """Create a hybrid coordinator without opening sockets."""
    api = MagicMock()
    api.token = "token"
    api.secret = "secret"
    api.close = AsyncMock()
    return DessMonitorHybridCoordinator(
        hass,
        api,
        300,
        {
            CONF_LOCAL_LISTEN_IP: "127.0.0.1",
            CONF_LOCAL_COLLECTOR_IP: "127.0.0.2",
            **(
                {CONF_LOCAL_COLLECTOR_IPS: list(collector_ips)} if collector_ips else {}
            ),
            CONF_LOCAL_TCP_PORT: 0,
            CONF_LOCAL_UDP_PORT: 9,
        },
        "hybrid-test",
    )


async def test_cloud_outage_keeps_healthy_local_data(hass: HomeAssistant) -> None:
    """A cloud failure never makes fresh local telemetry unavailable."""
    coordinator = _hybrid_coordinator(hass)
    coordinator._cached_cloud_data = _cloud_payload()
    coordinator.local.async_set_updated_data(_local_payload())
    try:
        with patch.object(
            DessMonitorDataUpdateCoordinator,
            "_async_update_data",
            new=AsyncMock(side_effect=UpdateFailed("cloud unavailable")),
        ):
            result = await coordinator._async_update_data()
        points = {
            point["title"]: point["val"] for point in result["CLOUD-SERIAL"]["data"]
        }
        assert points["Output Active Power"] == 900
        assert points["Data Source"] == "Local"
    finally:
        await coordinator.async_shutdown()


async def test_local_data_arriving_during_cloud_timeout_is_used(
    hass: HomeAssistant,
) -> None:
    """A slow failed API request cannot hide a collector that connected meanwhile."""
    coordinator = _hybrid_coordinator(hass)
    coordinator._cached_cloud_data = _cloud_payload()

    async def _cloud_failure_after_local_arrives(*_args: object) -> dict:
        coordinator.local.async_set_updated_data(_local_payload())
        raise UpdateFailed("cloud unavailable")

    try:
        with patch.object(
            DessMonitorDataUpdateCoordinator,
            "_async_update_data",
            new=_cloud_failure_after_local_arrives,
        ):
            result = await coordinator._async_update_data()
        points = {
            point["title"]: point["val"] for point in result["CLOUD-SERIAL"]["data"]
        }
        assert points["Grid Voltage"] == 231.2
        assert points["Data Source"] == "Local"
    finally:
        await coordinator.async_shutdown()


async def test_local_arriving_during_successful_cloud_refresh_is_used(hass):
    coordinator = _hybrid_coordinator(hass)

    async def cloud_result():
        coordinator.local.async_set_updated_data(_local_payload())
        return _cloud_payload()

    try:
        with patch.object(
            DessMonitorDataUpdateCoordinator,
            "_async_update_data",
            AsyncMock(side_effect=cloud_result),
        ):
            result = await coordinator._async_update_data()
        points = {p["title"]: p["val"] for p in result["CLOUD-SERIAL"]["data"]}
        assert points["Data Source"] == "Local"
        assert points["Output Active Power"] == 900
    finally:
        await coordinator.async_shutdown()


async def test_disconnect_during_successful_cloud_refresh_does_not_restore_local(hass):
    coordinator = _hybrid_coordinator(hass)
    coordinator.local.async_set_updated_data(_local_payload())

    async def cloud_result():
        coordinator.local.async_set_update_error(UpdateFailed("disconnected"))
        return _cloud_payload()

    try:
        with patch.object(
            DessMonitorDataUpdateCoordinator,
            "_async_update_data",
            AsyncMock(side_effect=cloud_result),
        ):
            result = await coordinator._async_update_data()
        points = {p["title"]: p["val"] for p in result["CLOUD-SERIAL"]["data"]}
        assert points["Data Source"] == "Cloud"
        assert points["AC output active power"] == 700
    finally:
        await coordinator.async_shutdown()


async def test_both_outages_keep_last_cloud_snapshot(hass: HomeAssistant) -> None:
    """A transient double outage preserves history with an explicit stale source."""
    coordinator = _hybrid_coordinator(hass)
    coordinator._cached_cloud_data = _cloud_payload()
    coordinator.local.async_set_update_error(UpdateFailed("local unavailable"))
    try:
        with patch.object(
            DessMonitorDataUpdateCoordinator,
            "_async_update_data",
            new=AsyncMock(side_effect=UpdateFailed("cloud unavailable")),
        ):
            result = await coordinator._async_update_data()
        points = {
            point["title"]: point["val"] for point in result["CLOUD-SERIAL"]["data"]
        }
        assert points["Grid voltage"] == 228
        assert points["Data Source"] == "Cached Cloud"
    finally:
        await coordinator.async_shutdown()


async def test_cloud_outage_marks_each_unmatched_device_as_cached(
    hass: HomeAssistant,
) -> None:
    """A healthy local route cannot make another device's stale API data look live."""
    coordinator = _hybrid_coordinator(hass)
    cloud = _cloud_payload()
    cloud["SECOND-CLOUD-SERIAL"] = {
        "collector": {"pn": "COLLECTOR-2"},
        "device": {"devcode": 2452, "devaddr": 1},
        "data": [{"title": "Grid voltage", "val": 229, "unit": "V"}],
    }
    coordinator._cached_cloud_data = cloud
    coordinator.local.async_set_updated_data(_local_payload())
    try:
        with patch.object(
            DessMonitorDataUpdateCoordinator,
            "_async_update_data",
            new=AsyncMock(side_effect=UpdateFailed("cloud unavailable")),
        ):
            result = await coordinator._async_update_data()
        first = {
            point["title"]: point["val"] for point in result["CLOUD-SERIAL"]["data"]
        }
        second = {
            point["title"]: point["val"]
            for point in result["SECOND-CLOUD-SERIAL"]["data"]
        }
        assert first["Data Source"] == "Local"
        assert second["Data Source"] == "Cached Cloud"
    finally:
        await coordinator.async_shutdown()


async def test_hybrid_shutdown_is_idempotent(hass: HomeAssistant) -> None:
    """Reload cleanup closes each owned resource exactly once."""
    coordinator = _hybrid_coordinator(hass)
    coordinator.local.async_shutdown = AsyncMock()
    await coordinator.async_shutdown()
    await coordinator.async_shutdown()
    coordinator.local.async_shutdown.assert_awaited_once()
    coordinator.api.close.assert_awaited_once()


async def test_hybrid_coalesces_simultaneous_collector_pushes(
    hass: HomeAssistant,
) -> None:
    """Local pushes coalesce without postponing the cloud refresh timer."""
    coordinator = _hybrid_coordinator(hass)
    coordinator._initial_refresh_completed = True
    coordinator._cached_cloud_data = _cloud_payload()
    coordinator.local.async_set_updated_data(_local_payload())
    listener = MagicMock()
    remove_listener = coordinator.async_add_listener(listener)
    scheduled_cloud_refresh = coordinator._unsub_refresh
    assert scheduled_cloud_refresh is not None
    try:
        coordinator._handle_local_update()
        coordinator._handle_local_update()
        coordinator._handle_local_update()
        await asyncio.sleep(0.15)
        listener.assert_called_once()
        assert coordinator._unsub_refresh is scheduled_cloud_refresh
        assert coordinator.data is not None
        points = {
            point["title"]: point["val"]
            for point in coordinator.data["CLOUD-SERIAL"]["data"]
        }
        assert points["Data Source"] == "Local"
    finally:
        remove_listener()
        await coordinator.async_shutdown()


def test_hybrid_builds_one_local_route_per_collector(hass: HomeAssistant) -> None:
    """One cloud entry can prefer local telemetry for every configured collector."""
    api = MagicMock(token="token", secret="secret", close=AsyncMock())
    coordinator = DessMonitorHybridCoordinator(
        hass,
        api,
        300,
        {
            CONF_LOCAL_LISTEN_IP: "127.0.0.1",
            CONF_LOCAL_COLLECTOR_IPS: ["127.0.0.2", "127.0.0.3", "127.0.0.2"],
            CONF_LOCAL_TCP_PORT: 0,
            CONF_LOCAL_UDP_PORT: 9,
        },
        "multi-hybrid-test",
    )
    assert [local._server.allowed_peer_ip for local in coordinator.locals] == [
        "127.0.0.2",
        "127.0.0.3",
    ]


def test_hybrid_coordinator_is_attached_to_config_entry(
    hass: HomeAssistant,
) -> None:
    """HA first-refresh lifecycle requires the owning config entry."""
    api = MagicMock(token="token", secret="secret", close=AsyncMock())
    entry = MagicMock()
    coordinator = DessMonitorHybridCoordinator(
        hass,
        api,
        300,
        {
            CONF_LOCAL_LISTEN_IP: "127.0.0.1",
            CONF_LOCAL_COLLECTOR_IP: "127.0.0.2",
            CONF_LOCAL_TCP_PORT: 0,
            CONF_LOCAL_UDP_PORT: 9,
        },
        "attached-hybrid-test",
        config_entry=entry,
    )
    assert coordinator.config_entry is entry


async def test_a_local_failure_with_no_cloud_snapshot_stays_a_failure(
    hass: HomeAssistant,
) -> None:
    """An empty push must not clear a cloud failure and claim success.

    A local failure notifies the same listener a local reading does. Before a
    first cloud snapshot exists there is nothing to merge, and publishing that
    as a successful update hid an outage of both transports.
    """
    coordinator = _hybrid_coordinator(hass)
    coordinator._initial_refresh_completed = True
    coordinator.last_update_success = False
    coordinator.last_exception = UpdateFailed("cloud unavailable")
    try:
        coordinator.local.async_set_update_error(UpdateFailed("local unavailable"))
        await asyncio.sleep(0.15)

        assert coordinator.last_update_success is False
        assert isinstance(coordinator.last_exception, UpdateFailed)
        assert not coordinator.data
    finally:
        await coordinator.async_shutdown()


async def test_a_local_failure_still_publishes_the_cloud_snapshot(
    hass: HomeAssistant,
) -> None:
    """The guard above must not suppress a push that still carries devices."""
    coordinator = _hybrid_coordinator(hass)
    coordinator._initial_refresh_completed = True
    coordinator._cached_cloud_data = _cloud_payload()
    coordinator.last_update_success = False
    try:
        coordinator.local.async_set_update_error(UpdateFailed("local unavailable"))
        await asyncio.sleep(0.15)

        assert coordinator.last_update_success is True
        points = {
            point["title"]: point["val"]
            for point in coordinator.data["CLOUD-SERIAL"]["data"]
        }
        assert points["Data Source"] == "Cloud"
    finally:
        await coordinator.async_shutdown()


def test_local_total_energy_overlays_the_cloud_counter_in_kilowatt_hours() -> None:
    """Local and cloud must agree on the scale of the lifetime counter (#53).

    The diagnostics in #53 show the PI18 ``ET`` query answering 10104399 for an
    inverter whose cloud account reported 10104.399 kWh at the same moment. The
    overlay puts the local figure on the Energy Total entity, so a unit
    mismatch in the driver reaches the energy dashboard as a thousandfold jump
    every time local telemetry becomes healthy.
    """
    from custom_components.dessmonitor.local.profile import parse_command_response

    content = b"^D01110104399"
    frame = content + crc_hqx(content, 0).to_bytes(2, "big") + b"\r"
    local_total = parse_command_response("ET", frame, protocol_id="18")["Energy Total"]

    cloud = _cloud_payload()
    cloud["CLOUD-SERIAL"]["data"].append(
        {"title": "Total generation", "val": 10104.399, "unit": "kWh"}
    )
    local = _local_payload()
    local["CLOUD-SERIAL"] = local.pop("LOCAL-SERIAL")
    local["CLOUD-SERIAL"]["data"].append(
        {"title": "Energy Total", "val": local_total, "unit": "kWh"}
    )

    merged = merge_cloud_and_local(cloud, local, local_available=True)
    points = {point["title"]: point["val"] for point in merged["CLOUD-SERIAL"]["data"]}

    assert points["Data Source"] == "Local"
    assert points["Energy Total"] == 10104.399
    assert "Total generation" not in points


def _with_total(payload: dict, serial: str, title: str, value: float) -> dict:
    payload[serial]["data"].append({"title": title, "val": value, "unit": "kWh"})
    return payload


def _hybrid_merge(coordinator, cloud_total: float, local_total: float | None) -> float:
    """Merge one snapshot through the coordinator and return Energy Total."""
    cloud = _with_total(
        _cloud_payload(), "CLOUD-SERIAL", "Total generation", cloud_total
    )
    local: dict = {}
    if local_total is not None:
        local = _local_payload()
        local["CLOUD-SERIAL"] = local.pop("LOCAL-SERIAL")
        _with_total(local, "CLOUD-SERIAL", "Energy Total", local_total)
    merged = coordinator._merge(
        cloud, local, local_available=bool(local), cloud_source="Cloud"
    )
    points = {point["title"]: point["val"] for point in merged["CLOUD-SERIAL"]["data"]}
    # The cloud spells the counter "Total generation"; the local overlay
    # replaces it with its own title, so whichever survives is the counter.
    return points.get("Energy Total", points.get("Total generation"))


def test_a_source_switch_cannot_walk_the_lifetime_counter_backwards(
    hass: HomeAssistant,
) -> None:
    """Energy Total stepped from 10113.896 to 10113.801 kWh across a switch (#53).

    The local driver reads the counter once a minute and the cloud reports its
    own every five, so whichever is publishing can be behind the other. Home
    Assistant reads a decrease on a total_increasing sensor as a meter reset.
    """
    coordinator = _hybrid_coordinator(hass)

    assert _hybrid_merge(coordinator, 10113.896, 10113.896) == 10113.896
    # Local is a minute stale and publishes the lower figure.
    assert _hybrid_merge(coordinator, 10113.896, 10113.801) == 10113.896
    # Local falls out; the cloud figure is five minutes stale.
    assert _hybrid_merge(coordinator, 10113.700, None) == 10113.896
    # Both sources move on together, so the counter follows them.
    assert _hybrid_merge(coordinator, 10114.000, 10114.100) == 10114.100


def test_a_real_counter_reset_is_published_as_reported(hass: HomeAssistant) -> None:
    """Midnight on a daily counter, or replaced hardware, is not a disagreement."""
    coordinator = _hybrid_coordinator(hass)

    assert _hybrid_merge(coordinator, 10113.896, 10113.896) == 10113.896
    assert _hybrid_merge(coordinator, 0.0, 0.0) == 0.0
    assert _hybrid_merge(coordinator, 1.5, 1.5) == 1.5


def test_only_cumulative_readings_are_held(hass: HomeAssistant) -> None:
    """A measurement that legitimately falls must never be held at a high mark."""
    coordinator = _hybrid_coordinator(hass)

    def _voltage(value: float) -> float:
        cloud = _cloud_payload()
        cloud["CLOUD-SERIAL"]["data"] = [
            {"title": "Grid voltage", "val": value, "unit": "V"}
        ]
        merged = coordinator._merge(cloud, {}, local_available=False)
        return {
            point["title"]: point["val"] for point in merged["CLOUD-SERIAL"]["data"]
        }["Grid voltage"]

    assert _voltage(240.0) == 240.0
    assert _voltage(236.0) == 236.0


def test_holding_a_counter_does_not_touch_the_cached_cloud_snapshot(
    hass: HomeAssistant,
) -> None:
    """The held value must never reach the snapshot the fallback reads back.

    ``merge_cloud_and_local`` copies the cloud payload and the hold is applied
    to that copy. If it were ever applied in place, the cached-cloud fallback
    and the stored snapshot would carry a figure no source reported.
    """
    coordinator = _hybrid_coordinator(hass)
    cached = _with_total(
        _cloud_payload(), "CLOUD-SERIAL", "Total generation", 10113.896
    )
    coordinator._cached_cloud_data = cached
    before = copy.deepcopy(cached)

    local = _local_payload()
    local["CLOUD-SERIAL"] = local.pop("LOCAL-SERIAL")
    _with_total(local, "CLOUD-SERIAL", "Energy Total", 10113.896)
    coordinator._merge(cached, local, local_available=True)
    local["CLOUD-SERIAL"]["data"][-1]["val"] = 10113.801
    merged = coordinator._merge(cached, local, local_available=True)

    points = {point["title"]: point["val"] for point in merged["CLOUD-SERIAL"]["data"]}
    assert points["Energy Total"] == 10113.896
    assert coordinator._cached_cloud_data == before


async def test_the_download_keeps_the_clouds_titles_under_an_overlay(
    hass: HomeAssistant,
) -> None:
    """Item 3 of #63, end to end through the real coordinator.

    The overlay keeps the local driver's spelling for every reading it
    replaces, so the published snapshot says "Grid Voltage" and "Output
    Active Power" and the cloud's own "Grid voltage" and "AC output active
    power" were nowhere in the file. A hybrid owner's download was therefore
    weak devcode evidence exactly because their setup works well, and
    "Cloud only" - the one reading no local driver answers - was all that
    survived of what the vendor sends.
    """
    coordinator = _hybrid_coordinator(hass)
    coordinator._cached_cloud_data = _cloud_payload()
    coordinator.local.async_set_updated_data(_local_payload())
    try:
        overlaid = coordinator.cloud_readings_under_overlay("CLOUD-SERIAL")
        assert [row["title"] for row in overlaid] == [
            "Grid voltage",
            "AC output active power",
            "Cloud only",
        ]
        assert coordinator.cloud_readings_under_overlay("NO-SUCH-SERIAL") == []
    finally:
        await coordinator.async_shutdown()


async def test_no_cloud_titles_are_recorded_without_a_live_overlay(
    hass: HomeAssistant,
) -> None:
    """With no local data the published readings are the cloud's own.

    Recording them twice would only grow the file.
    """
    coordinator = _hybrid_coordinator(hass)
    coordinator._cached_cloud_data = _cloud_payload()
    try:
        assert coordinator.local_overlay_active is False
        assert coordinator.cloud_readings_under_overlay("CLOUD-SERIAL") == []
    finally:
        await coordinator.async_shutdown()


async def test_qed_uses_existing_daily_entity_and_holds_only_for_its_day(
    hass: HomeAssistant, monkeypatch
) -> None:
    today = datetime(2026, 12, 5, 10)
    monkeypatch.setattr(hybrid.dt_util, "now", lambda: today)
    coordinator = DessMonitorHybridCoordinator(
        hass,
        MagicMock(),
        300,
        {CONF_LOCAL_COLLECTOR_IP: "192.168.1.50", CONF_LOCAL_LISTEN_IP: "127.0.0.1"},
        "qed-test",
    )
    coordinator._qed_store = MagicMock(async_save=AsyncMock())
    cloud = _cloud_payload()
    local = _local_payload()
    device = cloud["CLOUD-SERIAL"]
    device["device"]["devcode"] = 2449
    cloud_reading = {"title": "Today generation", "val": 23594, "unit": "Wh"}
    device["data"].append(cloud_reading)
    local_reading = {
        "title": "Energy Today",
        "val": 2.041,
        "unit": "kWh",
        "qed_day": "2026-12-05",
    }
    local["LOCAL-SERIAL"]["data"].append(local_reading)

    def merged_daily(local_data, **kwargs):
        merged = coordinator._merge(
            cloud, local_data, local_available=bool(local_data), **kwargs
        )
        data = merged["CLOUD-SERIAL"]["data"]
        assert not any(point["title"] == "Energy Today" for point in data)
        return next(point for point in data if point["title"] == "Today generation")

    assert merged_daily(local) == {**local_reading, "title": "Today generation"}
    coordinator._qed_store.async_delay_save.assert_called_once()
    cloud_reading["val"] = 106
    assert merged_daily({})["val"] == 2.041
    cloud_reading["val"] = 23594
    assert merged_daily({})["val"] == 2.041
    assert cloud_reading["val"] == 23594
    local_reading["val"] = 0.1
    assert merged_daily(local)["val"] == 2.041

    today = datetime(2026, 12, 6, 0)
    assert merged_daily({})["val"] is None
    device["data"].append({"title": "Timestamp", "val": "2026-12-05T12:00:00+00:00"})
    assert merged_daily({})["val"] is None
    local_reading.update(qed_day="2026-12-06", val=0.0)
    assert merged_daily(local)["val"] == 0.0

    today = datetime(2026, 12, 6, 13)
    device["data"][-1]["val"] = "2026-12-06T12:00:00+00:00"
    cloud_reading["val"] = 25
    assert merged_daily({})["val"] == 0.0


async def test_live_undated_cloud_after_midnight_cannot_block_first_qed(
    hass, monkeypatch
):
    coordinator = _hybrid_coordinator(hass)
    coordinator._qed_store = MagicMock(async_save=AsyncMock())
    today = datetime(2026, 12, 6, 0, 0, 11)
    monkeypatch.setattr(hybrid.dt_util, "now", lambda: today)
    coordinator._qed_readings["CLOUD-SERIAL"] = ("2026-12-05", 23.6)
    cloud = _cloud_payload()
    local = _local_payload()
    raw = {"title": "energyToday", "val": "23.6", "unit": "kWh"}
    cloud["CLOUD-SERIAL"]["data"].extend(
        [{"title": "Timestamp", "val": "2026-12-05 15:00:00"}, raw]
    )

    def daily(local_data=None, **options):
        merged = coordinator._merge(
            cloud, local_data or {}, local_available=bool(local_data), **options
        )
        return next(
            point
            for point in merged["CLOUD-SERIAL"]["data"]
            if point["title"] == "energyToday"
        )

    try:
        with patch.object(
            DessMonitorDataUpdateCoordinator,
            "_async_update_data",
            new=AsyncMock(return_value=cloud),
        ):
            refreshed = await coordinator._async_update_data()
        assert (
            next(
                point["val"]
                for point in refreshed["CLOUD-SERIAL"]["data"]
                if point["title"] == "energyToday"
            )
            is None
        )

        # A local publication cannot turn cached cloud into a fresh response.
        assert daily()["val"] is None
        assert daily(stale_serials={"CLOUD-SERIAL"})["val"] is None
        assert daily(cloud_source="Cached Cloud")["val"] is None
        raw["val"] = "0.0"
        assert daily()["val"] is None
        assert daily(cloud_source="Cached Cloud")["val"] is None
        raw["val"] = "18.4"
        assert daily()["val"] is None
        local_reading = {
            "title": "Energy Today",
            "val": 23.6,
            "unit": "kWh",
            "qed_day": "2026-12-05",
        }
        local["LOCAL-SERIAL"]["data"].append(local_reading)
        assert daily(local)["val"] is None
        local_reading.update(qed_day="2026-12-06", val=17.9)
        assert daily(local)["val"] == 17.9
        local_reading["val"] = 19.0
        assert daily(local)["val"] == 19.0
        assert daily(cloud_source="Cached Cloud")["val"] == 19.0
    finally:
        await coordinator.async_shutdown()


async def test_device_without_qed_keeps_undated_cloud_daily_energy(hass, monkeypatch):
    coordinator = _hybrid_coordinator(hass)
    coordinator._qed_store = MagicMock(async_save=AsyncMock())
    monkeypatch.setattr(hybrid.dt_util, "now", lambda: datetime(2026, 12, 6, 0, 0, 11))
    cloud, local = _cloud_payload(), _local_payload()
    daily = {"title": "energyToday", "val": "23.6", "unit": "kWh"}
    cloud["CLOUD-SERIAL"]["data"].append(daily)

    try:
        # The local device answers normal polls, but has never reported QED.
        with patch.object(coordinator, "_current_local_data", return_value=local):
            with patch.object(
                DessMonitorDataUpdateCoordinator,
                "_async_update_data",
                new=AsyncMock(return_value=cloud),
            ):
                refreshed = await coordinator._async_update_data()

        assert daily in refreshed["CLOUD-SERIAL"]["data"]
        fallback = coordinator._merge(
            cloud, {}, local_available=False, cloud_source="Cached Cloud"
        )
        assert daily in fallback["CLOUD-SERIAL"]["data"]
        assert not coordinator._qed_readings
        coordinator._qed_store.async_delay_save.assert_not_called()
    finally:
        await coordinator.async_shutdown()


async def test_qed_dated_cloud_fallback_is_not_persisted_as_local(hass, monkeypatch):
    coordinator = _hybrid_coordinator(hass)
    coordinator._qed_store = MagicMock(async_save=AsyncMock())
    monkeypatch.setattr(
        hybrid.dt_util, "now", lambda: datetime(2026, 12, 6, 13, tzinfo=timezone.utc)
    )
    coordinator._legacy_qed_devices.add("CLOUD-SERIAL")
    cloud, local = _cloud_payload(), _local_payload()
    stamp = {"title": "Timestamp", "val": "2026-12-06T14:00:00+00:00"}
    cloud["CLOUD-SERIAL"]["device"]["devcode"] = 2449
    cloud["CLOUD-SERIAL"]["data"].extend(
        [stamp, {"title": "Today generation", "val": 4600, "unit": "Wh"}]
    )
    local["LOCAL-SERIAL"]["data"].append(
        {"title": "Energy Today", "val": 4.5, "unit": "kWh", "qed_day": "2026-12-06"}
    )

    def daily(local_data, **kwargs):
        merged = coordinator._merge(
            cloud, local_data, local_available=bool(local_data), **kwargs
        )
        return next(
            point["val"]
            for point in merged["CLOUD-SERIAL"]["data"]
            if point["title"] == "Today generation"
        )

    try:
        assert daily({}) is None  # Future timestamp
        stamp["val"] = "2026-12-06 12:00:00"
        assert daily({}) is None  # Unknown device timezone
        stamp["val"] = "2026-12-06T12:00:00+00:00"
        assert daily({}, stale_serials={"CLOUD-SERIAL"}) is None
        assert daily({}) == 4.6
        assert daily(local) == 4.6
        assert coordinator._qed_readings == {"CLOUD-SERIAL": ("2026-12-06", 4.5)}
        save = coordinator._qed_store.async_delay_save.call_args.args[0]
        assert save() == {"CLOUD-SERIAL": ["2026-12-06", 4.5, "local_qed"]}
    finally:
        await coordinator.async_shutdown()


async def test_qed_never_adds_a_hybrid_entity_without_cloud_daily_counter(
    hass, monkeypatch
):
    coordinator = _hybrid_coordinator(hass)
    old_day = "2026-12-05"
    monkeypatch.setattr(hybrid.dt_util, "now", lambda: datetime(2026, 12, 6))
    coordinator._qed_readings["CLOUD-SERIAL"] = (old_day, 23.6)
    cloud, local = _cloud_payload(), _local_payload()
    cloud["CLOUD-SERIAL"]["data"].append(
        {"title": "Energy Total", "val": 60, "unit": "kWh"}
    )
    local["LOCAL-SERIAL"]["data"].append(
        {"title": "Energy Today", "val": 0.1, "unit": "kWh", "qed_day": "2026-12-06"}
    )
    try:
        for local_data in ({}, local):
            merged = coordinator._merge(
                cloud, local_data, local_available=bool(local_data)
            )
            titles = {point["title"] for point in merged["CLOUD-SERIAL"]["data"]}
            assert "Energy Total" in titles
            assert "Energy Today" not in titles
    finally:
        await coordinator.async_shutdown()


async def test_qed_store_skips_invalid_records_at_startup(hass):
    coordinator = _hybrid_coordinator(hass)
    coordinator.async_setup_cloud_cache = AsyncMock()
    coordinator.local.async_setup = AsyncMock()
    coordinator._qed_store = MagicMock(async_save=AsyncMock())
    coordinator._qed_store.async_load = AsyncMock(
        return_value={
            "ok": ["2026-12-05", 23.6, "local_qed"],
            "legacy": ["2026-12-05", 23.899],
            "long": ["2026-12-05", 23.6, 42],
            "short": ["2026-12-05"],
            "bad_day": ["2026-99-05", 1],
            "bad_value": ["2026-12-05", "broken"],
            "negative": ["2026-12-05", -1],
            "infinite": ["2026-12-05", float("inf")],
        }
    )
    try:
        await coordinator.async_setup_local()
        assert coordinator._qed_readings == {"ok": ("2026-12-05", 23.6)}
        assert coordinator._legacy_qed_devices == {"legacy"}
        coordinator.local.async_setup.assert_awaited_once()
    finally:
        await coordinator.async_shutdown()


async def test_a_retained_snapshot_does_not_walk_a_reading_back(
    hass: HomeAssistant,
) -> None:
    """Nothing live means nothing newer to say, so the published values stay.

    The hybrid entry in #99 had a cloud refusing since the previous morning
    and a local link that reconnected a dozen times a day. Each reconnect
    republished the retained payload, so State of Charge went back to the 42%
    the cloud last answered with while the battery was really at 26%, for ten
    to twenty seconds at a time and once for almost two minutes.
    """
    coordinator = _hybrid_coordinator(hass)
    cached = _cloud_payload()
    cached["CLOUD-SERIAL"]["data"].extend(
        [
            {
                "title": "Battery capacity",
                "val": 42,
                "unit": "%",
                "cloud_provenance": {"endpoint": "queryDeviceLastData"},
            },
            {"title": "Timestamp", "val": "2026-12-12 06:59:46", "unit": ""},
        ]
    )
    cached["CLOUD-SERIAL"]["data"][0]["cloud_provenance"] = {
        "endpoint": "queryDeviceParsEs",
    }
    coordinator._cached_cloud_data = cached
    # What the entry is publishing when the local link drops: the inverter's
    # own reading, taken long after the cloud stopped answering.
    published = copy.deepcopy(cached)
    previous_cloud_origin = {
        "endpoint": "queryDeviceLastData",
        "record_timestamp": "2026-12-11 22:00:00",
    }
    published["CLOUD-SERIAL"]["data"][0].update(
        val=230, cloud_provenance=previous_cloud_origin
    )
    for point in published["CLOUD-SERIAL"]["data"]:
        if point["title"] == "Battery capacity":
            point.pop("cloud_provenance")
            point.update(
                val=26, sample_timestamp="original-local", sample_source="Local"
            )
    coordinator.data = published
    coordinator.local.async_set_update_error(UpdateFailed("local reconnecting"))
    try:
        with patch.object(
            DessMonitorDataUpdateCoordinator,
            "_async_update_data",
            new=AsyncMock(side_effect=UpdateFailed("ERR_SYSTEM_EXCEPTION")),
        ):
            result = await coordinator._async_update_data()
        points = {
            point["title"]: point["val"] for point in result["CLOUD-SERIAL"]["data"]
        }
        assert points["Battery capacity"] == 26
        held = next(
            point
            for point in result["CLOUD-SERIAL"]["data"]
            if point["title"] == "Battery capacity"
        )
        assert held["sample_timestamp"] == "original-local"
        assert held["sample_source"] == "Local"
        assert "cloud_provenance" not in held
        held_cloud = next(
            point
            for point in result["CLOUD-SERIAL"]["data"]
            if point["title"] == "Grid voltage"
        )
        assert held_cloud["val"] == 230
        assert held_cloud["cloud_provenance"] == previous_cloud_origin
        # Still not live, and still saying so: an automation gated on live
        # telemetry has to see the outage.
        assert points["Data Source"] == "Cached Cloud"
        # The cloud payload's own clock is not a measurement and is not held,
        # so the freshness sensor does not advance on a held reading.
        assert points["Timestamp"] == "2026-12-12 06:59:46"
    finally:
        await coordinator.async_shutdown()


async def test_a_retained_snapshot_is_published_when_nothing_was_published_yet(
    hass: HomeAssistant,
) -> None:
    """With no previous snapshot the cached payload is all the entry has."""
    coordinator = _hybrid_coordinator(hass)
    coordinator._cached_cloud_data = _cloud_payload()
    assert coordinator.data is None
    coordinator.local.async_set_update_error(UpdateFailed("local unavailable"))
    try:
        with patch.object(
            DessMonitorDataUpdateCoordinator,
            "_async_update_data",
            new=AsyncMock(side_effect=UpdateFailed("cloud unavailable")),
        ):
            result = await coordinator._async_update_data()
        points = {
            point["title"]: point["val"] for point in result["CLOUD-SERIAL"]["data"]
        }
        assert points["Grid voltage"] == 228
        assert points["Data Source"] == "Cached Cloud"
    finally:
        await coordinator.async_shutdown()


async def test_a_local_push_during_a_cloud_outage_holds_readings_too(
    hass: HomeAssistant,
) -> None:
    """A dropped local link notifies listeners without any cloud refresh."""
    coordinator = _hybrid_coordinator(hass)
    coordinator._cached_cloud_data = _cloud_payload()
    published = _cloud_payload()
    for point in published["CLOUD-SERIAL"]["data"]:
        if point["title"] == "Grid voltage":
            point["val"] = 999
    coordinator.data = published
    coordinator._cloud_stale = True
    coordinator.local.async_set_update_error(UpdateFailed("local reconnecting"))
    try:
        coordinator._publish_local_update()
        points = {
            point["title"]: point["val"]
            for point in coordinator.data["CLOUD-SERIAL"]["data"]
        }
        assert points["Grid voltage"] == 999
        assert points["Data Source"] == "Cached Cloud"
    finally:
        await coordinator.async_shutdown()


async def test_outage_hold_cannot_restore_withdrawn_readings(
    hass: HomeAssistant,
) -> None:
    """A cloud refresh racing expiry cannot restore optional or failed core data."""
    coordinator = _hybrid_coordinator(hass)
    cached = _cloud_payload()
    cached_points = cached["CLOUD-SERIAL"]["data"]
    cached_points.extend(
        [
            {"title": "BMS State of Charge", "val": 37, "unit": "%"},
            {"title": "Timestamp", "val": "2026-12-12 06:59:46", "unit": ""},
        ]
    )
    coordinator._cached_cloud_data = cached
    published = copy.deepcopy(cached)
    published["CLOUD-SERIAL"]["clears_local_on_failure"] = True
    for point in published["CLOUD-SERIAL"]["data"]:
        if point["title"] in ("BMS State of Charge", "Grid voltage"):
            point.update(val=55, sample_source="Local", sample_timestamp="local-stamp")
    coordinator.data = published
    coordinator.local.async_set_update_error(UpdateFailed("local reconnecting"))

    try:
        with patch.object(
            DessMonitorDataUpdateCoordinator,
            "_async_update_data",
            new=AsyncMock(side_effect=UpdateFailed("ERR_SYSTEM_EXCEPTION")),
        ):
            result = await coordinator._async_update_data()

        payload = result["CLOUD-SERIAL"]
        points = {point["title"]: point for point in payload["data"]}
        assert payload["skip_reading_freshness"]
        assert points["Data Source"]["val"] == "Cached Cloud"
        assert points["BMS State of Charge"]["val"] == 37
        assert points["Grid voltage"]["val"] == 228
        assert points["BMS State of Charge"]["sample_source"] == "Cached Cloud"
        assert (
            points["BMS State of Charge"]["sample_timestamp"] == "2026-12-12 06:59:46"
        )
    finally:
        await coordinator.async_shutdown()


def _felicity_pair():
    stamp = "2026-01-01T00:00:00+00:00"
    cloud = {
        "FELICITY-CLOUD": {
            "collector": {"pn": "COLLECTOR-2"},
            "device": {"devcode": 2490, "devaddr": 1},
            "data": [
                {"title": "Timestamp", "val": stamp},
                {"title": "BMS State of Charge", "val": 37},
            ],
        }
    }
    local = {
        "FELICITY-LOCAL": {
            "collector": {"pn": "COLLECTOR-2"},
            "device": {
                "devcode": 2490,
                "devaddr": 1,
                "local_protocol": felicity.DRIVER_KEY,
                "local_address_verified": True,
            },
            "data": [
                {"title": "Timestamp", "val": "2026-01-01T00:00:05+00:00"},
                {
                    "title": "BMS State of Charge",
                    "val": 55,
                    "sample_source": "Local",
                    "sample_timestamp": "2026-01-01T00:00:05+00:00",
                },
            ],
        }
    }
    return cloud, local


def _reading(payloads, serial, title):
    return next(point for point in payloads[serial]["data"] if point["title"] == title)


async def test_retained_only_route_does_not_disable_another_collectors_outage_hold(
    hass,
):
    coordinator = _hybrid_coordinator(hass, "127.0.0.2", "127.0.0.3")
    assert len(coordinator.locals) == 2
    cloud, local = _felicity_pair()
    cached = _cloud_payload() | cloud
    coordinator._cached_cloud_data = cached
    coordinator.data = copy.deepcopy(cached)
    _reading(coordinator.data, "CLOUD-SERIAL", "Grid voltage")["val"] = 230
    coordinator.locals[0].async_set_update_error(
        UpdateFailed("Other collector disconnected")
    )
    coordinator.locals[1].async_set_update_error(UpdateFailed("Felicity disconnected"))
    local["FELICITY-LOCAL"]["retained_only"] = True
    try:
        with (
            patch.object(coordinator.locals[1], "hybrid_data", side_effect=[local, {}]),
            patch.object(
                DessMonitorDataUpdateCoordinator,
                "_async_update_data",
                new=AsyncMock(side_effect=UpdateFailed("cloud unavailable")),
            ),
        ):
            coordinator.data = await coordinator._async_update_data()
            assert (
                _reading(coordinator.data, "CLOUD-SERIAL", "Grid voltage")["val"] == 230
            )
            retained = _reading(
                coordinator.data, "FELICITY-CLOUD", "BMS State of Charge"
            )
            assert retained["val"] == 55
            assert retained["sample_timestamp"] == "2026-01-01T00:00:05+00:00"
            assert (
                _reading(coordinator.data, "FELICITY-CLOUD", "Data Source")["val"]
                == "Cached Cloud"
            )
            coordinator._publish_local_update()
            assert (
                _reading(coordinator.data, "CLOUD-SERIAL", "Grid voltage")["val"] == 230
            )
            assert (
                _reading(coordinator.data, "FELICITY-CLOUD", "BMS State of Charge")[
                    "val"
                ]
                == 37
            )
    finally:
        await coordinator.async_shutdown()


@pytest.mark.parametrize("new_sample", [False, True])
async def test_cloud_snapshot_advances_freshness_only_when_new_after_local_loss(
    hass, new_sample
):
    coordinator = _hybrid_coordinator(hass)
    cloud, local = _felicity_pair()
    coordinator._cached_cloud_data = cloud
    coordinator.data = cloud
    freshness = next(
        sensor
        for sensor in _build_sensor_entities(coordinator, set())
        if sensor.unique_id == "FELICITY-CLOUD_last_reading_received"
    )
    snapshot = copy.deepcopy(cloud)
    cloud_stamp = (
        "2026-01-01T00:01:00+00:00" if new_sample else "2026-01-01T00:00:00+00:00"
    )
    _reading(snapshot, "FELICITY-CLOUD", "Timestamp")["val"] = cloud_stamp

    async def fetch():
        coordinator._cached_cloud_data = snapshot
        return snapshot

    try:
        with patch.object(coordinator.local, "hybrid_data", return_value=local):
            coordinator._publish_local_update()
            freshness._note_reported_stamp()
            local_received = freshness.native_value
            local_stamp = freshness.extra_state_attributes["payload_timestamp"]
            assert local_stamp == "2026-01-01T00:00:05+00:00"
            local["FELICITY-LOCAL"]["retained_only"] = True
            coordinator._publish_local_update()
            assert (
                _reading(coordinator.data, "FELICITY-CLOUD", "Data Source")["val"]
                == "Cloud"
            )
            freshness._note_reported_stamp()
            assert freshness.native_value == local_received
            assert freshness.extra_state_attributes["payload_timestamp"] == local_stamp
            with patch.object(
                DessMonitorDataUpdateCoordinator,
                "_async_update_data",
                side_effect=fetch,
            ):
                coordinator.data = await coordinator._async_update_data()
            freshness._note_reported_stamp()
            assert freshness.extra_state_attributes["payload_timestamp"] == (
                cloud_stamp if new_sample else local_stamp
            )
            if not new_sample:
                assert freshness.native_value == local_received
    finally:
        await coordinator.async_shutdown()


@pytest.mark.parametrize(
    "cloud_stamp,cloud_value,expected",
    [
        (None, 37, 55),
        ("2026-01-01T11:59:00+00:00", 37, 55),
        ("2026-01-01T12:00:00+00:00", 37, 55),
        ("2026-01-01T12:10:00+00:00", 0, 0),
        ("2026-01-01T12:10:00", 37, 55),
        ("invalid", 37, 55),
        ("2026-01-01T13:00:00+00:00", 37, 55),
        ("2026-01-01T12:10:00+00:00", None, 55),
        ("2026-01-01T12:10:00+00:00", "", 55),
        ("2026-01-01T12:10:00+00:00", 101, 55),
        ("2026-01-01T12:10:00+00:00", float("nan"), 55),
    ],
)
def test_optional_cloud_candidate_requires_original_time_and_valid_value(
    monkeypatch, cloud_stamp, cloud_value, expected
):
    monkeypatch.setattr(
        hybrid.dt_util,
        "utcnow",
        lambda: datetime.fromisoformat("2026-01-01T12:40:00+00:00"),
    )
    cloud, local = _felicity_pair()
    local["FELICITY-LOCAL"].update(
        retained_only=True,
        data=[],
        held_optional={
            "BMS State of Charge": (55, "2026-01-01T12:00:00+00:00"),
            "Load Percent": (14, "2026-01-01T12:00:00+00:00"),
        },
    )
    candidate = {"title": "BMSSoc", "val": cloud_value}
    if cloud_stamp is not None:
        candidate["sample_timestamp"] = cloud_stamp
    cloud["FELICITY-CLOUD"]["data"] = [
        {"title": "Timestamp", "val": "2026-01-01T12:30:00+00:00"},
        candidate,
    ]
    result = merge_cloud_and_local(cloud, local, local_available=True)
    points = result["FELICITY-CLOUD"]["data"]
    soc = next(p for p in points if p["title"] in ("BMSSoc", "BMS State of Charge"))
    assert soc["val"] == expected
    assert soc["sample_source"] == ("Cloud" if expected == 0 else "Held Local")
    assert soc["sample_timestamp"] == (
        cloud_stamp if expected == 0 else "2026-01-01T12:00:00+00:00"
    )
    assert _reading(result, "FELICITY-CLOUD", "Load Percent")["val"] == 14


async def test_duplicate_optional_aliases_and_cached_republication(hass, monkeypatch):
    monkeypatch.setattr(
        hybrid.dt_util,
        "utcnow",
        lambda: datetime.fromisoformat("2026-01-01T12:40:00+00:00"),
    )
    coordinator = _hybrid_coordinator(hass)
    cloud, local = _felicity_pair()
    serial = "FELICITY-CLOUD"
    old = "2026-01-01T12:00:00+00:00"
    newer = "2026-01-01T12:10:00+00:00"
    local["FELICITY-LOCAL"].update(
        retained_only=True,
        data=[],
        held_optional={"BMS State of Charge": (55, old), "Load Percent": (14, old)},
    )
    cloud[serial]["data"] = [
        {"title": "Timestamp", "val": "2026-01-01T12:30:00+00:00"},
        {"title": "BMSSoc", "val": 37},
        {"title": "Load percentage", "val": ""},
    ]
    coordinator._cached_cloud_data = cloud
    with patch.object(coordinator.local, "hybrid_data", return_value=local):
        try:
            coordinator._publish_local_update()
            entities = {
                e.unique_id: e for e in _build_sensor_entities(coordinator, set())
            }
            soc = entities[f"{serial}_bms_state_of_charge"]
            load = entities[f"{serial}_load_percent"]
            freshness = entities[f"{serial}_last_reading_received"]
            assert soc.native_value == 55
            assert load.native_value == 14
            cloud[serial]["data"].extend(
                [
                    {
                        "title": "BMS State of Charge",
                        "val": 0,
                        "sample_timestamp": newer,
                    },
                    {
                        "title": "BMSSoc",
                        "val": 12,
                        "sample_timestamp": "2026-01-01T12:05:00+00:00",
                    },
                    {"title": "Load Percent", "val": 135, "sample_timestamp": newer},
                ]
            )
            for source in ("Cloud", "Cached Cloud"):
                coordinator._cloud_stale = source == "Cached Cloud"
                before = freshness.native_value
                coordinator._publish_local_update()
                freshness._note_reported_stamp()
                assert freshness.native_value == before
                assert not coordinator.local_overlay_active
                for entity, value in ((soc, 0), (load, 135)):
                    assert entity.native_value == value
                    assert entity.extra_state_attributes["reading_source"] == source
                    assert entity.extra_state_attributes["last_updated"] == newer
        finally:
            await coordinator.async_shutdown()


def _held(coordinator, devcode, published, retained) -> dict[str, tuple]:
    """Publish one snapshot, then hold it over an older cloud payload."""
    device = {"devcode": devcode, "devaddr": 1}
    coordinator.data = {"SN": {"device": device, "data": published}}
    merged = {"SN": {"device": device, "data": retained}}
    return {
        point["title"]: (point["val"], point.get("unit"))
        for point in coordinator._hold_published_readings(merged)["SN"]["data"]
    }


async def test_a_local_reading_is_held_over_the_clouds_own_title(
    hass: HomeAssistant,
) -> None:
    """The local driver and the platform name one sensor differently (#99).

    A 17 second gap published an 85 minute old state of charge, 35% after 37%,
    because devcode 2449's cloud payload calls it Battery Capacity.
    """
    points = _held(
        _hybrid_coordinator(hass),
        2449,
        [
            {"title": "Battery Voltage", "val": 53.5, "unit": "V"},
            {"title": "State of Charge", "val": 37, "unit": "%"},
            {"title": "Data Source", "val": "Local", "unit": ""},
        ],
        [
            {"title": "Battery Voltage", "val": "52.9", "unit": "V"},
            {"title": "Battery Capacity", "val": "35", "unit": "%"},
            {"title": "Data Source", "val": "Cached Cloud", "unit": ""},
        ],
    )

    assert points == {
        "Battery Voltage": (53.5, "V"),
        "State of Charge": (37, "%"),
        "Data Source": ("Cached Cloud", ""),
    }


async def test_two_cloud_titles_for_one_sensor_keep_their_own_values(
    hass: HomeAssistant,
) -> None:
    """Matching on the sensor must not copy one reading over the other."""
    titles = ("Battery Capacity", "State of Charge")
    published = [
        {"title": title, "val": value, "unit": "%"}
        for title, value in zip(titles, (40, 41))
    ]
    retained = [
        {"title": title, "val": value, "unit": "%"}
        for title, value in zip(titles, (30, 31))
    ]

    points = _held(_hybrid_coordinator(hass), 2449, published, retained)

    assert points == {"Battery Capacity": (40, "%"), "State of Charge": (41, "%")}


async def test_a_held_value_keeps_the_unit_it_was_published_in(
    hass: HomeAssistant,
) -> None:
    """A local kWh figure under the cloud's Wh label would be a thousandth."""
    points = _held(
        _hybrid_coordinator(hass),
        2449,
        [{"title": "Energy Total", "val": 12.5, "unit": "kWh"}],
        [{"title": "Energy Total", "val": "12400", "unit": "Wh"}],
    )

    assert points == {"Energy Total": (12.5, "kWh")}
