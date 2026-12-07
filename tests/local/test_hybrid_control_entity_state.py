"""What a control entity shows after a hybrid write (#96).

A hybrid entry publishes the cloud's control entities and may carry their
writes over the local link. The two transports keep their own value caches,
keyed differently on purpose, and the entities read the cloud's. The reporter
in #96 wrote Output Source Priority over the local link on devcode 2452, the
inverter confirmed it in two seconds, and the select dropped back to the
previous option within five - the interval of a local telemetry push, not of a
cloud refresh, because every push re-read a cloud cache the write had never
reached. The write was never lost: the inverter had it, and the diagnostics
download recorded it as verified.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

from homeassistant.core import HomeAssistant

from custom_components.dessmonitor.control_values import (
    TRANSPORT_LOCAL,
    ControlWriteResult,
)
from custom_components.dessmonitor.select import DessMonitorSelect

from tests.local.test_hybrid_control_routing import (
    CLOUD_SERIAL,
    LOCAL_SERIAL,
    _hybrid,
    _local_snapshot,
)

# Devcode 2452's own control, as the download in #96 records it: the vendor's
# labels, and the two keys the platform offers for them.
OUTPUT_PRIORITY = {
    "id": "bse_output_source_priority",
    "type": "options",
    "options": {"0": "Solar-Utility-Battery", "1": "Solar-Battery-Utility"},
}


def _select(coordinator) -> DessMonitorSelect:
    """Build the select the way the platform builds it, on the old value."""
    coordinator.ctrl_field_cache = {CLOUD_SERIAL: {"Output source priority": OUTPUT_PRIORITY}}
    coordinator.ctrl_value_cache = {CLOUD_SERIAL: {OUTPUT_PRIORITY["id"]: "0"}}
    entity = DessMonitorSelect(
        coordinator,
        CLOUD_SERIAL,
        coordinator.data[CLOUD_SERIAL]["device"],
        coordinator.data[CLOUD_SERIAL]["collector"],
        "Output source priority",
        OUTPUT_PRIORITY["id"],
        OUTPUT_PRIORITY["options"],
        "0",
        api_name="Output source priority",
    )
    entity.hass = MagicMock()
    return entity


def _wire_local_write(coordinator) -> MagicMock:
    """Give the entry a local transport whose write is verified at "1"."""
    local = coordinator.locals[0]
    local.async_set_updated_data(
        {
            LOCAL_SERIAL: {
                "collector": {"pn": "COLLECTOR-1"},
                "device": {"devcode": 2452, "devaddr": 1},
                "data": [],
            }
        }
    )

    local._settings[LOCAL_SERIAL] = _local_snapshot({"output_source_priority": "1"})
    local.async_set_control_value = AsyncMock(
        return_value=ControlWriteResult(
            value="1", transport=TRANSPORT_LOCAL, verified=True
        )
    )
    return local


async def test_a_local_push_after_a_verified_write_keeps_the_new_option(
    hass: HomeAssistant,
) -> None:
    """The symptom the issue was opened for, at the entity."""
    coordinator = _hybrid(hass)
    entity = _select(coordinator)
    local = _wire_local_write(coordinator)
    try:
        with patch.object(entity, "async_write_ha_state"):
            await entity.async_select_option("Solar-Battery-Utility")
            assert entity.current_option == "Solar-Battery-Utility"
            local.async_set_control_value.assert_awaited_once()

            # Every local telemetry push notifies the cloud coordinator's
            # listeners, which is where the old value used to come back.
            for _ in range(5):
                entity._handle_coordinator_update()

        assert entity.current_option == "Solar-Battery-Utility"
        assert entity.extra_state_attributes["control_transport"] == TRANSPORT_LOCAL
    finally:
        await coordinator.async_shutdown()


async def test_a_write_the_local_link_refused_still_shows_what_was_sent(
    hass: HomeAssistant,
) -> None:
    """The cloud carried it instead, so the entity shows the cloud's write.

    An accepted cloud write is not proof the inverter applied it, and the
    entity has always said so through ``control_transport`` rather than by
    refusing to show the value.
    """
    from custom_components.dessmonitor.local.settings import SettingNotWritable

    coordinator = _hybrid(hass)
    entity = _select(coordinator)
    local = _wire_local_write(coordinator)
    local.async_set_control_value = AsyncMock(
        side_effect=SettingNotWritable("the inverter refused it")
    )
    try:
        with patch.object(entity, "async_write_ha_state"):
            await entity.async_select_option("Solar-Battery-Utility")
            for _ in range(5):
                entity._handle_coordinator_update()

        assert entity.current_option == "Solar-Battery-Utility"
        coordinator.api.set_device_control_value.assert_awaited_once()
    finally:
        await coordinator.async_shutdown()
