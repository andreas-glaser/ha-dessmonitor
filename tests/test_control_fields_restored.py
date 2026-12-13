"""Controls surviving an outage of the endpoint that defines them (#99).

The control field list is the platform's template for a device: the ids, the
kinds, the option vocabularies. It is also the only thing that says a control
exists at all, so when ``queryDeviceCtrlField`` goes down, every control
entity on the account goes with it - including on a hybrid entry whose local
link is up and whose owner enabled local control precisely so that a cloud
outage would not take the controls away.

That is what happened to the account in #99 during the DessMonitor
maintenance window of 4-5 December 2026: a cached cloud snapshot, five-second
local telemetry, local control enabled, and no selects at all. The owner
changed the charger priority on the inverter's own panel while the battery
went from 41% to 19%.

The template is restored. No value comes with it.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from homeassistant.core import HomeAssistant

from custom_components.dessmonitor import (
    MAX_CONTROL_FIELD_RETRIES,
    DessMonitorDataUpdateCoordinator,
)
from custom_components.dessmonitor.api import DessMonitorError
from custom_components.dessmonitor.select import _async_build_select_entities

SERIAL = "TEST"
CONTROLS = {
    "Output source priority": {
        "type": "options",
        "id": "bse_output_source_priority",
        "options": {"0": "Solar-Utility-Battery", "1": "Solar-Battery-Utility"},
    },
    "Charger source priority": {
        "type": "options",
        "id": "bat_charging_source",
        "options": {"0": "Solar first", "1": "Solar and Utility", "2": "Only solar"},
    },
}


def _cloud() -> dict:
    return {
        SERIAL: {
            "collector": {"pn": "PN"},
            "device": {"devcode": 2449, "devaddr": 1, "alias": "Inverter"},
            "data": [{"title": "Timestamp", "val": "first"}],
        }
    }


def _coordinator(hass: HomeAssistant, *, entry_id: str = "entry"):
    api = AsyncMock()
    api.get_device_control_fields.return_value = CONTROLS
    api.get_device_control_value.side_effect = DessMonitorError("ERR_TIMEOUT", 2)
    coordinator = DessMonitorDataUpdateCoordinator(hass, api, 300, entry_id=entry_id)
    coordinator.cloud_revision = 1
    coordinator._cached_cloud_data = _cloud()
    coordinator.async_set_updated_data(_cloud())
    return coordinator


async def _controls(coordinator) -> dict:
    controls, _values = await coordinator.async_get_controls_with_values(
        "PN", 2449, 1, SERIAL
    )
    return controls


async def test_a_successful_field_list_is_persisted(hass: HomeAssistant) -> None:
    """The record is written beside the cached snapshot it belongs to."""
    coordinator = _coordinator(hass)
    try:
        assert await _controls(coordinator) == CONTROLS
        await hass.async_block_till_done()

        stored = await coordinator._cloud_snapshot_store.async_load()
        assert stored["control_fields"][SERIAL] == CONTROLS
        assert SERIAL in stored["data"]
    finally:
        await coordinator.async_shutdown()


async def test_the_stored_list_publishes_controls_when_the_endpoint_is_down(
    hass: HomeAssistant,
) -> None:
    """The symptom the issue was opened for: no selects during the outage."""
    first = _coordinator(hass)
    try:
        assert await _controls(first) == CONTROLS
        await hass.async_block_till_done()
    finally:
        await first.async_shutdown()

    # A reload, or a restart, into an outage of the defining endpoint.
    second = _coordinator(hass)
    second.api.get_device_control_fields.side_effect = DessMonitorError("ERR_SIGN", 10)
    try:
        await second.async_setup_cloud_cache()

        selects = await _async_build_select_entities(second, set())

        assert {entity._param_id for entity in selects} == {
            "bse_output_source_priority",
            "bat_charging_source",
        }
        # The template, and nothing else: no value rides along with it.
        assert all(entity.current_option is None for entity in selects)
        assert second._ctrl_fields_restored == {SERIAL}
    finally:
        await second.async_shutdown()


async def test_a_live_list_replaces_the_restored_one(hass: HomeAssistant) -> None:
    """A restored list is standing in, so it keeps asking for a real one."""
    first = _coordinator(hass)
    try:
        assert await _controls(first) == CONTROLS
        await hass.async_block_till_done()
    finally:
        await first.async_shutdown()

    second = _coordinator(hass)
    second.api.get_device_control_fields.side_effect = DessMonitorError("ERR_SIGN", 10)
    try:
        await second.async_setup_cloud_cache()
        assert await _controls(second) == CONTROLS
        assert second._ctrl_fields_restored == {SERIAL}

        # The outage ends, and the platform answers with a different template.
        updated = {**CONTROLS, "Buzzer": {"type": "options", "id": "buzz"}}
        second.api.get_device_control_fields.side_effect = None
        second.api.get_device_control_fields.return_value = updated
        second.cloud_revision += 1

        assert await _controls(second) == updated
        assert second._ctrl_fields_restored == set()
    finally:
        await second.async_shutdown()


async def test_a_device_the_platform_never_answered_for_is_still_bounded(
    hass: HomeAssistant,
) -> None:
    """A grid-tie collector with no control template gets no new requests (#62).

    Nothing was ever stored for it, so there is nothing to restore and the
    bounded attempts are the whole of its behaviour, unchanged.
    """
    coordinator = _coordinator(hass)
    coordinator.api.get_device_control_fields.side_effect = DessMonitorError(
        "ERR_NO_TEMPLATE", 5
    )
    try:
        for _ in range(MAX_CONTROL_FIELD_RETRIES + 3):
            assert await _controls(coordinator) == {}
            coordinator.cloud_revision += 1

        assert (
            coordinator.api.get_device_control_fields.await_count
            == MAX_CONTROL_FIELD_RETRIES
        )
        assert coordinator._ctrl_fields_restored == set()
    finally:
        await coordinator.async_shutdown()


async def test_a_restored_list_keeps_asking_past_the_bound(
    hass: HomeAssistant,
) -> None:
    """The bound exists for a device that has no controls, which this is not.

    One request per cloud refresh for a device known to have controls is how
    the live list comes back, and the warning is said once rather than on
    every revision.
    """
    first = _coordinator(hass)
    try:
        assert await _controls(first) == CONTROLS
        await hass.async_block_till_done()
    finally:
        await first.async_shutdown()

    second = _coordinator(hass)
    second.api.get_device_control_fields.side_effect = DessMonitorError("ERR_SIGN", 10)
    try:
        await second.async_setup_cloud_cache()
        for _ in range(MAX_CONTROL_FIELD_RETRIES + 3):
            assert await _controls(second) == CONTROLS
            second.cloud_revision += 1

        assert second.api.get_device_control_fields.await_count == (
            MAX_CONTROL_FIELD_RETRIES + 3
        )
    finally:
        await second.async_shutdown()


async def test_the_download_says_whether_the_list_was_restored(
    hass: HomeAssistant,
) -> None:
    """A restored template carries no values, so "all unknown" means two things."""
    from custom_components.dessmonitor import _control_read_state

    coordinator = _coordinator(hass)
    try:
        assert (
            _control_read_state(coordinator, SERIAL, {})["field_list_restored"] is False
        )
        coordinator._ctrl_fields_restored.add(SERIAL)
        assert (
            _control_read_state(coordinator, SERIAL, {})["field_list_restored"] is True
        )
    finally:
        await coordinator.async_shutdown()


async def test_the_download_reports_the_list_the_entry_is_publishing_from(
    hass: HomeAssistant,
) -> None:
    """#107, #109: the file said no controls while the entry was publishing them.

    The download asks the platform for the field list again rather than
    reading the cache, so during the outage the restore exists to survive it
    reported ``control_fields: []`` beside ``field_list_restored: true`` - and
    every pairing a reporter is asked for is built from that empty list.
    """
    from custom_components.dessmonitor import _fetch_control_details

    coordinator = _coordinator(hass)
    try:
        assert await _controls(coordinator) == CONTROLS
        coordinator.api.get_device_control_fields.side_effect = DessMonitorError(
            "ERR_FAIL", 1
        )
        coordinator.api.get_device_parameters.return_value = {
            "Battery Voltage": {"value": "57.3", "unit": "V", "id": "bt_volt"}
        }

        fields, parameters, error = await _fetch_control_details(
            coordinator,
            SERIAL,
            _cloud()[SERIAL],
            _cloud()[SERIAL]["data"],
        )

        assert error == "ERR_FAIL"
        assert set(fields) == set(CONTROLS)
        # The endpoint that refused is not the one that answers for these.
        assert "Battery Voltage" in parameters
    finally:
        await coordinator.async_shutdown()


async def test_a_refused_parameter_read_does_not_blank_the_controls(
    hass: HomeAssistant,
) -> None:
    """The two endpoints are asked separately; one refusing is not both."""
    from custom_components.dessmonitor import _fetch_control_details

    coordinator = _coordinator(hass)
    try:
        coordinator.api.get_device_parameters.side_effect = DessMonitorError(
            "ERR_SYSTEM_EXCEPTION", 3
        )

        fields, parameters, error = await _fetch_control_details(
            coordinator,
            SERIAL,
            _cloud()[SERIAL],
            _cloud()[SERIAL]["data"],
        )

        assert set(fields) == set(CONTROLS)
        assert parameters == {}
        assert error == "ERR_SYSTEM_EXCEPTION"
    finally:
        await coordinator.async_shutdown()
