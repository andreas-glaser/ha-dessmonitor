"""Devcode 2334's local-control pairings, from the download in #114.

The reporter runs a hybrid entry with local control enabled and the local link
preferred, and watched the platform refuse ``queryDeviceLastData`` for about
25 hours on 12 December 2026. Ten settings were reading back off the inverter
throughout and not one write could reach them: three of this devcode's nine
cloud controls are spelled the way the command that writes them is, and the
rest went down the cloud path - the path a local link exists to survive.

Every value asserted here comes from
``docs/evidence/devcodes/analysis_2334.json``, the reporter's own diagnostics
download, written by ``tools/evidence_from_diagnostics.py``. It is a report
version 7 entry download, so its ``local_control`` section sits inside the
device record and the record's checksum covers it: the figures below are
signed, which the same evidence for devcode 2428 is not.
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

DEVCODE = 2334

EVIDENCE = (
    Path(__file__).resolve().parent.parent
    / "docs/evidence/devcodes/analysis_2334.json"
)

# Cloud control field id -> the local setting it writes, and the figure both
# sides carried at the moment of the download. The figure is the evidence: the
# names differ on all five, so nothing else says these are one register.
PAIRINGS = {
    "bse_output_source_priority": ("output_source_priority", "Utility first", "0"),
    "grd_output_frequency": ("output_frequency", "50.0", "50"),
    "bat_ac_charging_current": ("max_ac_charging_current", "30.0", "030"),
    "bat_charging_bulk_voltage": ("battery_bulk_voltage", "28.80", "28.8"),
    "bat_charging_float_voltage": ("battery_float_voltage", "28.60", "28.6"),
}


def _device() -> dict[str, Any]:
    payload = json.loads(EVIDENCE.read_text("utf-8"))
    devices = payload["data"]["devices"]
    assert len(devices) == 1
    assert devices[0]["devcode"] == DEVCODE
    return devices[0]


def _local_control() -> dict[str, Any]:
    return _device()["local_control"]


def _pairing(setting: str) -> dict[str, Any]:
    return next(
        item
        for item in _local_control()["cloud_pairing"]
        if item["setting"] == setting
    )


def _cloud_controls() -> dict[str, dict[str, Any]]:
    return {field["id"]: field for field in _device()["control_fields"]}


def test_the_devcode_is_registered() -> None:
    assert is_devcode_supported(DEVCODE)


def test_the_evidence_was_taken_with_the_local_link_carrying_the_settings() -> None:
    """A pairing is only evidence where both sides answered at once."""
    report = _local_control()

    assert report["enabled"] is True
    assert report["protocol"] == "pi30"
    # No write had been attempted when this was taken, so every figure below
    # is the inverter's own state rather than something Home Assistant set.
    assert report["writes"] == []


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
        assert _pairing(setting)["reported"] == local_value, setting


def test_the_pairing_report_named_no_candidate_for_the_priority() -> None:
    """Why these needed a declaration rather than a spelling fix.

    Four of the five produce a candidate on their figure with ``name_matches``
    false, which is the pairing report asking a maintainer to decide. The
    output source priority produces nothing at all: a selection's codes are 0,
    1 and 2 on every one of these settings, so a code that agrees means
    nothing and is never reported as a candidate.
    """
    priority = _pairing("output_source_priority")
    assert priority["paired_by_name"] is None
    assert priority["declared_by_profile"] is None
    assert priority["candidates"] == []

    for setting in (
        "output_frequency",
        "max_ac_charging_current",
        "battery_bulk_voltage",
        "battery_float_voltage",
    ):
        entry = _pairing(setting)
        assert entry["paired_by_name"] is None, setting
        assert entry["declared_by_profile"] is None, setting
        assert [item["id"] for item in entry["candidates"]].count(
            next(
                field_id
                for field_id, pair in PAIRINGS.items()
                if pair[0] == setting
            )
        ) == 1, setting


def test_the_frequency_candidate_list_also_names_a_charging_current() -> None:
    """The coincidence this declaration exists to settle, recorded as found.

    ``AC Output Rating Frequency`` reported 50 while ``Max. Charging Current``
    sat at 50.0, so the figure match offered both. The unit guard from #99
    cannot drop the second one: the platform declares no unit for it and
    "Max. Charging Current" resolves to no reading, so nothing contradicts the
    frequency's hertz and only a contradiction excludes. A maintainer reading
    the list is what decides it, and this is the entry they read.
    """
    candidates = {item["id"] for item in _pairing("output_frequency")["candidates"]}

    assert candidates == {"grd_output_frequency", "bat_max_charging_current"}
    assert local_control_setting(DEVCODE, "bat_max_charging_current") is None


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


def test_the_total_charging_current_and_charger_priority_are_not_declared() -> None:
    """Neither has both halves of a pairing to declare.

    The platform publishes ``bat_max_charging_current`` and this inverter's
    rating reply carries no total charging current to pair it with; the
    inverter reports ``charger_source_priority`` and this account's template
    has no charger priority among its nine fields. A declaration either way
    would name something that does not exist, which is how a pairing becomes
    a write that goes nowhere.
    """
    assert "charger_source_priority" in _local_control()["reported"]
    assert "bat_charging_source" not in _cloud_controls()
    assert local_control_setting(DEVCODE, "bat_charging_source") is None

    assert "bat_max_charging_current" in _cloud_controls()
    assert not [
        setting
        for setting in _local_control()["reported"]
        if "max_charging_current" in setting and not setting.startswith("max_ac")
    ]


def test_the_battery_type_pairs_by_name_and_is_left_to_its_labels() -> None:
    """Declaring this vocabulary would withdraw the options that already work.

    A profile that declares a control's option values replaces label matching
    outright, and two of this list's three labels are the same word on both
    sides - "AGM" against "AGM" and "USER" against "User", the case-insensitive
    match from #99. Only "FLD" against "Flooded" is not, and no reporter has
    asked to write a battery type over the local link.
    """
    pairing = _pairing("battery_type")

    assert pairing["paired_by_name"] == "bat_battery_type"
    assert local_control_options(DEVCODE, "bat_battery_type") is None
    assert {"AGM", "Flooded", "User"} == set(pairing["options"].values())


def test_no_other_devcode_inherits_these_declarations() -> None:
    """Each profile is a standalone contract (#69).

    Devcode 2452 is the reason this one is not shared: it publishes
    ``bse_output_source_priority`` on the same control vocabulary and offers
    it as 0 and 1, where this devcode offers 12336 and 12337.
    """
    assert local_control_setting(2452, "bse_output_source_priority") is None
    assert local_control_setting(2449, "grd_output_frequency") is None
    assert local_control_options(2452, "bse_output_source_priority") == {
        "0": "0",
        "1": "1",
    }
