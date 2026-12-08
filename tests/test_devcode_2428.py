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

from custom_components.dessmonitor.device_support.device_registry import (
    is_devcode_supported,
    local_control_options,
    local_control_setting,
)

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


def test_no_other_devcode_inherits_these_declarations() -> None:
    """Each profile is a standalone contract (#69)."""
    assert local_control_setting(2449, "bse_output_source_priority") is None
    assert local_control_setting(684, "grd_output_frequency") is None
