"""Devcode 2428's local-control pairings, from the download in #99.

The reporter had local control enabled on a hybrid entry, eleven settings
reading back off the inverter, and no write that could take the local link:
every cloud control on this devcode is spelled differently from the command
that writes it, so nothing paired and every write went down the cloud path -
the path that was refusing requests, which is the situation a local link
exists to survive.

Every value asserted here comes from
``docs/evidence/devcodes/analysis_2428.json``, the reporter's own diagnostics
download. It is a per-device download, which is what reporters attach; its
``local_control`` section carries the inverter's side of each pairing and is
the one part of the file no checksum covers, which
``tools/evidence_from_diagnostics.py`` says when it writes it.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from unittest.mock import AsyncMock, MagicMock

from custom_components.dessmonitor.control_values import (
    option_key_for,
    setting_value,
)
from custom_components.dessmonitor.device_support.device_registry import (
    is_devcode_supported,
    local_control_options,
    local_control_setting,
)
from custom_components.dessmonitor.select import _async_build_select_entities

DEVCODE = 2428

EVIDENCE = (
    Path(__file__).resolve().parent.parent
    / "docs/evidence/devcodes/analysis_2428.json"
)

# Cloud control field id -> the local setting it writes, and the figure both
# sides carried at the moment of the download. The figure is the evidence: the
# names differ on all five, so nothing else says these are one register.
PAIRINGS = {
    "bse_output_source_priority": ("output_source_priority", "Utility first", "0"),
    "grd_output_frequency": ("output_frequency", "50.0", "50"),
    "bat_ac_charging_current": ("max_ac_charging_current", "60.0", "060"),
    "bat_charging_bulk_voltage": ("battery_bulk_voltage", "13.80", "13.8"),
    "bat_charging_float_voltage": ("battery_float_voltage", "13.50", "13.5"),
}


def _report() -> dict[str, Any]:
    payload = json.loads(EVIDENCE.read_text("utf-8"))
    devices = payload["data"]["devices"]
    assert len(devices) == 1
    assert devices[0]["devcode"] == DEVCODE
    return payload["data"]


def _local_control() -> dict[str, Any]:
    return _report()["local_control"]


def _pairing(setting: str) -> dict[str, Any]:
    return next(
        item
        for item in _local_control()["cloud_pairing"]
        if item["setting"] == setting
    )


def _cloud_controls() -> dict[str, dict[str, Any]]:
    return {
        field["id"]: field for field in _report()["devices"][0]["control_fields"]
    }


def test_the_devcode_is_registered() -> None:
    assert is_devcode_supported(DEVCODE)


def test_every_declared_pairing_names_a_control_this_device_publishes() -> None:
    """A field id that does not exist would keep the write on the cloud."""
    controls = _cloud_controls()

    for field_id in PAIRINGS:
        assert field_id in controls, field_id
        assert local_control_setting(DEVCODE, field_id) == PAIRINGS[field_id][0]


def test_every_declared_pairing_names_a_setting_the_inverter_reports() -> None:
    """The hybrid route only takes the local link for a reported setting.

    So a typo on this side is silent: the write keeps working, over the cloud,
    which is the bug this declaration fixes.
    """
    report = _local_control()

    for setting, _cloud, _local in PAIRINGS.values():
        assert setting in report["reported"], setting
        assert setting not in report["not_reported"], setting


def test_the_two_sides_of_each_pairing_carried_the_same_figure() -> None:
    """The evidence itself, asserted rather than described in a comment.

    Four of the five are a figure on both sides. The fifth is a selection, and
    its agreement is a label - the platform read "Utility first" while the
    inverter reported 0, whose own label is "Utility first" too.
    """
    controls = _cloud_controls()

    for field_id, (setting, cloud_value, local_value) in PAIRINGS.items():
        assert controls[field_id]["value"] == cloud_value, field_id
        assert _local_control()["reported"][setting] == local_value, setting
        entry = _pairing(setting)
        assert entry["reported"] == local_value, setting


def test_the_pairing_report_named_no_candidate_for_three_of_them() -> None:
    """Why these needed a declaration rather than a spelling fix.

    The two voltages do produce a candidate, on their figure, with
    ``name_matches`` false. The priority, the frequency and the charging
    current produce nothing at all: a selection is never paired by its figure,
    and a quantity offered as a list was not either when this download was
    taken.
    """
    for setting in (
        "output_source_priority",
        "output_frequency",
        "max_ac_charging_current",
    ):
        entry = _pairing(setting)
        assert entry["paired_by_name"] is None, setting
        assert entry["declared_by_profile"] is None, setting

    for setting in ("battery_bulk_voltage", "battery_float_voltage"):
        entry = _pairing(setting)
        assert entry["paired_by_name"] is None, setting
        assert [item["name_matches"] for item in entry["candidates"]] == [False], (
            setting
        )


def test_every_declared_option_is_one_the_local_command_accepts() -> None:
    """A code the inverter's own list does not offer is refused (#87)."""
    declared = local_control_options(DEVCODE, "bse_output_source_priority")
    assert declared

    accepted = set(_pairing("output_source_priority")["options"])
    assert set(declared.values()) <= accepted


def test_the_declared_vocabulary_matches_the_platforms_own_option_list() -> None:
    """Declaring a code the platform does not offer would be dead weight, and
    leaving one out withdraws that option from the local link."""
    offered = {
        option.split(":", 1)[0].strip()
        for option in _cloud_controls()["bse_output_source_priority"]["options"]
    }
    declared = local_control_options(DEVCODE, "bse_output_source_priority")
    assert declared
    assert set(declared) == offered


def test_the_two_anchored_codes_agree_with_their_labels() -> None:
    """What the declaration rests on besides the ASCII rule.

    12336 and 12337 are spelled the same word on both sides, so the sequence
    is anchored by the download rather than only decoded. 12338 is "SBU first"
    against "Solar -> Battery -> Utility" and is the one inference left.
    """
    cloud_options = dict(
        option.split(": ", 1)
        for option in _cloud_controls()["bse_output_source_priority"]["options"]
    )
    local_options = _pairing("output_source_priority")["options"]
    declared = local_control_options(DEVCODE, "bse_output_source_priority")
    assert declared

    for code in ("12336", "12337"):
        assert cloud_options[code].casefold() == (
            local_options[declared[code]].casefold()
        ), code


def test_the_charger_priority_is_not_declared() -> None:
    """This account's control template has no charger priority to pair with.

    Devcode 2449 declares one, from its own download. Declaring one here would
    name a field id this platform does not publish, which is how a pairing
    becomes a write that goes nowhere.
    """
    assert "bat_charging_source" not in _cloud_controls()
    assert local_control_setting(DEVCODE, "bat_charging_source") is None


def test_the_total_charging_current_reads_the_same_on_both_sides() -> None:
    """The committed download predates the read-back, so the reply is quoted.

    It is the QPIRI answer from this devcode's probe in #111, taken while the
    platform showed the same 80 A.
    """
    from custom_components.dessmonitor.local.pi30_settings import settings_for

    reply = (
        "230.0 09.5 230.0 50.0 09.5 2200 1600 12.0 12.0 11.7 13.8 13.5 2 60 080 "
        "1 0 2 6 01 0 0 00.0 0 1"
    ).split()
    key = local_control_setting(DEVCODE, "bat_max_charging_current")
    setting = {item.key: item for item in settings_for(tuple(reply))}[key]

    offered = {"QMCHGCR": ("070", "080", "090")}
    assert float(setting.decode(reply[setting.index], offered)) == float(
        _cloud_controls()["bat_max_charging_current"]["value"]
    )


def test_no_other_devcode_inherits_these_declarations() -> None:
    """Each profile is a standalone contract (#69)."""
    assert local_control_setting(2449, "bse_output_source_priority") is None
    assert local_control_setting(684, "grd_output_frequency") is None


def test_the_battery_type_the_platform_reports_resolves_to_its_option() -> None:
    """One word, two spellings, and a select that read unknown beside it (#99).

    The download has ``bat_battery_type`` offering 12336: AGM, 12337: FLD and
    12338: USER, and the platform answering "User" - its own option in another
    case. That matched no key and no label, so the value was recorded as
    unmatched and the entity showed nothing while the inverter's ``PBT`` said
    2, which is USER. The key is what a write has to send, so the key is what
    comes back.
    """
    field = _cloud_controls()["bat_battery_type"]
    # "12338: USER" is how a download spells one option.
    options = dict(option.split(": ", 1) for option in field["options"])

    assert option_key_for(options, "User") == "12338"
    assert option_key_for(options, "  user  ") == "12338"
    assert setting_value({"type": "options", "options": options}, "User") == "12338"

    # The inverter's own read-back agrees, which is why this was only ever a
    # display defect and never a wrong setting.
    assert _pairing("battery_type")["reported"] == "2"


def test_a_word_two_options_spell_alike_resolves_to_nothing() -> None:
    """Returning the first of them would be a guess, and a writable one."""
    assert option_key_for({"0": "User", "1": "USER"}, "user") is None
    assert option_key_for({"0": "AGM", "1": "FLD", "2": "USER"}, "Gel") is None


async def test_the_battery_type_select_shows_the_option_it_resolved_to() -> None:
    """The symptom rather than the mechanism: the entity showed nothing (#99)."""
    control = {
        "type": "options",
        "id": "bat_battery_type",
        "options": {"12336": "AGM", "12337": "FLD", "12338": "USER"},
    }
    coordinator = MagicMock()
    coordinator.last_update_success = True
    coordinator.cloud_revision = 1
    coordinator.data = {
        "TEST-SN": {
            "collector": {"pn": "TEST-PN"},
            "device": {"devcode": DEVCODE, "devaddr": 1},
            "data": [{"title": "Battery Type", "val": "User", "unit": ""}],
        }
    }
    stored = {"bat_battery_type": setting_value(control, "User")}
    coordinator.async_get_controls_with_values = AsyncMock(
        return_value=({"Battery Type": control}, stored)
    )
    coordinator.ctrl_value_cache = {"TEST-SN": dict(stored)}

    (entity,) = await _async_build_select_entities(coordinator, set())

    assert entity.options == ["AGM", "FLD", "USER"]
    assert entity.current_option == "USER"
    assert entity.extra_state_attributes["value_status"] == "last_known"

    # And again from the reading alone, which is the other way the value
    # arrives: nothing is cached until something resolves.
    coordinator.ctrl_value_cache = {"TEST-SN": {}}
    (entity,) = await _async_build_select_entities(coordinator, set())
    entity.hass = MagicMock()
    entity.async_write_ha_state = MagicMock()
    entity._handle_coordinator_update()

    assert entity.current_option == "USER"
