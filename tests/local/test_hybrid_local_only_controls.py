"""Hybrid controls for settings only the inverter offers (#105)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.core import HomeAssistant

from custom_components.dessmonitor import _local_control_diagnostics
from custom_components.dessmonitor.control_values import (
    TRANSPORT_LOCAL,
    ControlWriteResult,
)
from custom_components.dessmonitor.entity_loader import async_setup_dynamic_entities
from custom_components.dessmonitor.local.settings import SettingNotWritable
from custom_components.dessmonitor.number import _async_build_number_entities
from custom_components.dessmonitor.select import _async_build_select_entities
from tests.local.test_hybrid_setting_readback import (
    CLOUD_SERIAL,
    LOCAL_SERIAL,
    OUTPUT_PRIORITY_CONTROL,
    _cloud,
    _hybrid,
    _snapshot,
    _wire_local,
)

PRIORITY = f"{CLOUD_SERIAL}_local_setting_charger_source_priority"
RECHARGE = f"{CLOUD_SERIAL}_local_setting_battery_recharge_voltage"
TEMPLATE = {"Output Source Priority": OUTPUT_PRIORITY_CONTROL}


def _entry(hass: HomeAssistant, *, devcode: int = 2428, controls=None, **kwargs):
    coordinator = _hybrid(
        hass, controls=dict(TEMPLATE) if controls is None else controls, **kwargs
    )
    coordinator.api.get_device_control_value = AsyncMock(return_value=None)
    coordinator._fetch_all_control_values = AsyncMock(return_value=({}, True))
    cloud = _cloud()
    cloud[CLOUD_SERIAL]["device"]["devcode"] = devcode
    coordinator.async_set_updated_data(cloud)
    return coordinator


async def _entities(coordinator) -> dict:
    built = await _async_build_select_entities(coordinator, set())
    built += await _async_build_number_entities(coordinator, set())
    return {entity.unique_id: entity for entity in built}


def _push(entity) -> None:
    with patch.object(entity, "async_write_ha_state"):
        entity._handle_coordinator_update()


async def test_the_missing_settings_are_published_from_the_inverter(
    hass: HomeAssistant,
) -> None:
    coordinator = _entry(hass)
    _wire_local(coordinator, _snapshot(charger_source_priority="2"))

    entities = await _entities(coordinator)

    assert set(entities) == {
        f"{CLOUD_SERIAL}_output_source_priority",
        PRIORITY,
        RECHARGE,
    }
    assert entities[PRIORITY].current_option == "Solar and Utility"
    assert entities[RECHARGE].native_value == 46.0
    for unique_id in (PRIORITY, RECHARGE):
        attributes = entities[unique_id].extra_state_attributes
        assert attributes["control_transport"] == TRANSPORT_LOCAL
    # The cloud's own template and values stay the cloud's.
    assert set(coordinator.ctrl_field_cache[CLOUD_SERIAL]) == set(TEMPLATE)


async def test_a_change_on_the_inverter_is_followed(hass: HomeAssistant) -> None:
    coordinator = _entry(hass)
    local = _wire_local(coordinator, _snapshot(charger_source_priority="2"))
    entities = await _entities(coordinator)

    local._settings[LOCAL_SERIAL] = _snapshot(
        charger_source_priority="3", battery_recharge_voltage="47.0"
    )
    for unique_id in (PRIORITY, RECHARGE):
        _push(entities[unique_id])

    assert entities[PRIORITY].current_option == "Only Solar"
    assert entities[RECHARGE].native_value == 47.0
    assert "local_setting" not in str(coordinator.ctrl_value_cache)


async def test_a_write_goes_to_the_inverter_and_never_to_the_cloud(
    hass: HomeAssistant,
) -> None:
    coordinator = _entry(hass)
    local = _wire_local(coordinator, _snapshot(charger_source_priority="2"))
    entities = await _entities(coordinator)
    local.async_set_control_value = AsyncMock(
        return_value=ControlWriteResult(
            value="3", transport=TRANSPORT_LOCAL, verified=True
        )
    )

    with patch.object(entities[PRIORITY], "async_write_ha_state"):
        await entities[PRIORITY].async_select_option("Only Solar")

    assert local.async_set_control_value.await_args.args == (
        LOCAL_SERIAL,
        "charger_source_priority",
        "3",
    )
    coordinator.api.set_device_control_value.assert_not_called()


async def test_a_refused_write_is_an_error_and_not_a_cloud_write(
    hass: HomeAssistant,
) -> None:
    coordinator = _entry(hass)
    local = _wire_local(coordinator, _snapshot(charger_source_priority="2"))
    entities = await _entities(coordinator)
    local.async_set_control_value = AsyncMock(side_effect=SettingNotWritable("no"))

    with pytest.raises(SettingNotWritable):
        await entities[PRIORITY].async_select_option("Only Solar")

    assert entities[PRIORITY].current_option == "Solar and Utility"
    coordinator.api.set_device_control_value.assert_not_called()


async def test_a_lost_link_makes_only_these_controls_unavailable(
    hass: HomeAssistant,
) -> None:
    coordinator = _entry(hass)
    local = _wire_local(coordinator, _snapshot(charger_source_priority="2"))
    entities = await _entities(coordinator)
    local.last_update_success = False

    assert entities[PRIORITY].available is False
    assert entities[RECHARGE].available is False
    assert entities[f"{CLOUD_SERIAL}_output_source_priority"].available is True
    with pytest.raises(SettingNotWritable, match="local link"):
        await entities[PRIORITY].async_select_option("Only Solar")

    local.last_update_success = True
    assert entities[PRIORITY].available is True


async def test_a_setting_the_cloud_offers_keeps_its_one_entity(
    hass: HomeAssistant,
) -> None:
    """The platform may add the control later, under the inverter's name."""
    offered = {
        "id": "bat_charging_source",
        "type": "options",
        "options": {"2": "Solar and mains", "3": "Solar only"},
    }
    coordinator = _entry(
        hass, controls={**TEMPLATE, "Charger Source Priority": offered}
    )
    _wire_local(coordinator, _snapshot(charger_source_priority="2"))

    entities = await _entities(coordinator)

    assert PRIORITY not in entities
    assert f"{CLOUD_SERIAL}_charger_source_priority" in entities
    assert RECHARGE in entities


@pytest.mark.parametrize("case", ["no control", "other devcode", "unknown template"])
async def test_nothing_is_added_where_it_was_not_declared(
    hass: HomeAssistant, case: str
) -> None:
    coordinator = _entry(
        hass,
        control=case != "no control",
        devcode=2449 if case == "other devcode" else 2428,
    )
    _wire_local(coordinator, _snapshot(charger_source_priority="2"))
    if case == "unknown template":
        coordinator.ctrl_field_cache = {}

    assert coordinator.local_only_controls(CLOUD_SERIAL) == {}


async def test_a_setting_without_a_reported_value_is_withheld(
    hass: HomeAssistant,
) -> None:
    coordinator = _entry(hass)
    snapshot = _snapshot()
    del snapshot.values["battery_recharge_voltage"]
    _wire_local(coordinator, snapshot)

    assert RECHARGE not in await _entities(coordinator)


async def test_settings_that_arrive_after_setup_are_still_found(
    hass: HomeAssistant,
) -> None:
    """The local link can come up long after the cloud's controls loaded."""
    coordinator = _entry(hass)
    known: set[str] = set()
    added: list = []
    entry = MagicMock()

    await async_setup_dynamic_entities(
        hass,
        entry,
        coordinator,
        added.extend,
        lambda: _async_build_select_entities(coordinator, known),
        task_name="test",
    )
    assert [entity.unique_id for entity in added] == [
        f"{CLOUD_SERIAL}_output_source_priority"
    ]

    local = _wire_local(coordinator, _snapshot())
    local._store_settings(LOCAL_SERIAL, _snapshot(charger_source_priority="2"))
    coordinator.async_update_listeners()
    await hass.async_block_till_done()

    assert [entity.unique_id for entity in added][1:] == [PRIORITY]
    await coordinator.async_shutdown()


async def test_the_download_names_the_controls_from_the_inverter(
    hass: HomeAssistant,
) -> None:
    coordinator = _entry(hass)
    _wire_local(coordinator, _snapshot(charger_source_priority="2"))

    report = _local_control_diagnostics(coordinator, CLOUD_SERIAL, dict(TEMPLATE), 2428)

    assert report["controls_from_the_inverter"] == [
        "Battery Re-Charge Voltage",
        "Charger Source Priority",
    ]


def test_the_declaration_matches_the_committed_download() -> None:
    from custom_components.dessmonitor.device_support import local_only_settings
    from tests.test_devcode_2428 import _cloud_controls, _local_control

    declared = local_only_settings(2428)

    assert declared == ("charger_source_priority", "battery_recharge_voltage")
    assert set(declared) <= set(_local_control()["reported"])
    names = {
        str(config.get("name", key)).casefold()
        for key, config in _cloud_controls().items()
    }
    assert not [name for name in names if "charger" in name or "charge volt" in name]
