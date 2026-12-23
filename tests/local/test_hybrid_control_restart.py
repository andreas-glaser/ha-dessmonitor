"""Paired hybrid controls after a restart, before the cloud catches up (#123)."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.core import HomeAssistant

from custom_components.dessmonitor.control_values import ControlWriteResult
from custom_components.dessmonitor.local.settings import SettingNotWritable
from custom_components.dessmonitor.number import DessMonitorNumber
from custom_components.dessmonitor.select import DessMonitorSelect
from tests.local.test_hybrid_setting_readback import (
    CLOUD_SERIAL,
    LOCAL_SERIAL,
    OUTPUT_PRIORITY_CONTROL,
    _cloud,
    _hybrid,
    _snapshot,
    _wire_local,
)

UTILITY = "Utility Solar Bat"
SOLAR = "Solar Utility Bat"
FIELD = "bse_output_source_priority"


def _loaded(hass: HomeAssistant, *, control: bool = True):
    """An entry whose cloud still answers with the option before the change."""
    coordinator = _hybrid(hass, control=control)
    coordinator.async_set_updated_data(_cloud())
    coordinator.ctrl_value_cache = {CLOUD_SERIAL: {FIELD: "12336"}}
    coordinator.cloud_revision = 1
    return coordinator


def _select(coordinator, options=None) -> DessMonitorSelect:
    payload = coordinator.data[CLOUD_SERIAL]
    return DessMonitorSelect(
        coordinator,
        CLOUD_SERIAL,
        payload["device"],
        payload["collector"],
        "Output Source Priority",
        FIELD,
        options or OUTPUT_PRIORITY_CONTROL["options"],
        "12336",
    )


def _push(entity) -> None:
    with patch.object(entity, "async_write_ha_state"):
        entity._handle_coordinator_update()


async def test_the_inverter_wins_over_an_older_cloud_value(hass: HomeAssistant) -> None:
    coordinator = _loaded(hass)
    _wire_local(coordinator, _snapshot(output_source_priority="1"))
    select = _select(coordinator)

    _push(select)

    assert select.current_option == SOLAR
    assert coordinator.ctrl_value_cache[CLOUD_SERIAL] == {FIELD: "12336"}


async def test_a_lost_link_does_not_bring_the_older_value_back(
    hass: HomeAssistant,
) -> None:
    """Only a new cloud refresh replaces what the inverter last said."""
    coordinator = _loaded(hass)
    local = _wire_local(coordinator, _snapshot(output_source_priority="1"))
    select = _select(coordinator)
    _push(select)

    local.last_update_success = False
    _push(select)
    assert select.current_option == SOLAR

    coordinator.cloud_revision = 2
    _push(select)
    assert select.current_option == UTILITY


async def test_a_cloud_write_shows_until_the_inverter_is_read_again(
    hass: HomeAssistant,
) -> None:
    coordinator = _loaded(hass)
    local = _wire_local(coordinator, _snapshot(output_source_priority="1"))
    local.async_set_control_value = AsyncMock(side_effect=SettingNotWritable("no"))
    coordinator.api.set_device_control_value = AsyncMock(return_value={"err": 0})
    select = _select(coordinator)
    _push(select)

    with patch.object(select, "async_write_ha_state"):
        await select.async_select_option(UTILITY)
    _push(select)
    assert select.current_option == UTILITY

    local._settings[LOCAL_SERIAL] = _snapshot(output_source_priority="2")
    _push(select)
    assert select.current_option == "Solar Bat Utility"


async def test_a_number_follows_the_inverter_too(hass: HomeAssistant) -> None:
    field = "bat_charging_bulk_voltage"
    coordinator = _hybrid(
        hass, controls={"Battery Bulk Voltage": {"id": field, "type": "value"}}
    )
    coordinator.async_set_updated_data(_cloud())
    coordinator.ctrl_value_cache = {CLOUD_SERIAL: {field: "56.4"}}
    local = _wire_local(coordinator, _snapshot(battery_bulk_voltage="57.6"))
    payload = coordinator.data[CLOUD_SERIAL]
    number = DessMonitorNumber(
        coordinator,
        CLOUD_SERIAL,
        payload["device"],
        payload["collector"],
        "Battery Bulk Voltage",
        "Battery Bulk Voltage",
        field,
        "56.4",
        "V",
        None,
    )

    _push(number)
    assert number.native_value == 57.6
    assert coordinator.ctrl_value_cache[CLOUD_SERIAL] == {field: "56.4"}

    local.last_update_success = False
    _push(number)
    assert number.native_value == 57.6


@pytest.mark.parametrize("control", [True, False])
async def test_the_transport_of_the_next_write_is_shown_before_any_write(
    hass: HomeAssistant, control: bool
) -> None:
    coordinator = _loaded(hass, control=control)
    local = _wire_local(coordinator, _snapshot(output_source_priority="1"))
    select = _select(coordinator)
    _push(select)

    expected = "local" if control else "cloud"
    assert select.extra_state_attributes["control_transport"] == expected

    local.last_update_success = False
    assert select.extra_state_attributes["control_transport"] == "cloud"


async def test_a_written_control_reports_the_transport_that_carried_it(
    hass: HomeAssistant,
) -> None:
    coordinator = _loaded(hass)
    _wire_local(coordinator, _snapshot(output_source_priority="1"))
    coordinator.async_set_control_value = AsyncMock(
        return_value=ControlWriteResult(
            value="12336", transport="cloud", verified=False
        )
    )
    select = _select(coordinator)
    with patch.object(select, "async_write_ha_state"):
        await select.async_select_option(UTILITY)

    assert select.extra_state_attributes["control_transport"] == "cloud"


async def test_a_value_with_several_codes_is_offered_once(hass: HomeAssistant) -> None:
    coordinator = _loaded(hass)
    options = {"10": "10.0", "010": "10.0", "0010": "10.0", "20": "20.0", "020": "20.0"}

    assert _select(coordinator, options).options == ["10.0", "20.0"]
