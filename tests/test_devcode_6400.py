"""Devcode 6400, a PIP 12KW MAX off-grid machine with two AC outputs (#115).

The report arrived with an empty body and a diagnostics download attached. The
download says what the report did not: 64 of this collector's 78 readings
reached no entity, because no profile for the devcode existed. Twenty-four of
them are counters - a day, a month, a year and a lifetime figure for each of
PV generation, load consumption, battery charge, battery discharge, grid
import and grid export - and the collector sends every one in watt-hours while
every sensor publishes kilowatt-hours.

Evidence is ``docs/evidence/devcodes/analysis_6400.json``, the reporter's own
download, and the figures asserted below are its own.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from custom_components.dessmonitor.device_support import is_setting_reading
from custom_components.dessmonitor.device_support.device_registry import (
    declared_reading_unit,
)
from custom_components.dessmonitor.device_support.device_registry import (
    is_devcode_supported,
)
from custom_components.dessmonitor.sensor_titles import (
    RESETTING_CUMULATIVE_KEYS,
    cumulative_sensor_key,
)
from custom_components.dessmonitor.support_report import resolved_key_for

DEVCODE = 6400

EVIDENCE = (
    Path(__file__).resolve().parent.parent
    / "docs/evidence/devcodes/analysis_6400.json"
)

# The family this devcode belongs to: devcode 2451 sends the same spellings,
# and a vendor title that resolved to two different sensors across the two
# would be a defect in its own right.
FAMILY = 2451

# Every counter the collector sends, with the canonical key it publishes
# through. All twenty-four arrive in watt-hours.
COUNTERS = {
    "Today generation": "Energy Today",
    "Month generation": "Energy Month",
    "Annual electricity generation": "Energy Year",
    "Total generation": "Energy Total",
    "Output load energy of day": "Daily Load Energy",
    "Monthly electricity consumption of the load": "Monthly Load Energy",
    "Annual electricity consumption by load": "Yearly Load Energy",
    "Total output load energy": "Accumulated Load Power",
    "Charging energy of day": "Battery Energy Today (Charge)",
    "Monthly battery charge": "Battery Energy Month (Charge)",
    "Annual battery charge": "Battery Energy Year (Charge)",
    "Total charging energy": "accumulated charger power",
    "Discharging energy of day": "Battery Energy Today (Discharge)",
    "Monthly battery discharge": "Battery Energy Month (Discharge)",
    "Annual discharge of the battery": "Battery Energy Year (Discharge)",
    "Total discharging energy": "accumulated discharger power",
    "Grid energy of day": "Grid Energy Today (Import)",
    "Power grid buys electricity every month": "Grid Energy Month (Import)",
    "Grid buys electricity annually": "Grid Energy Year (Import)",
    "Total grid energy": "accumulated buy power",
    "Feed-grid energy of day": "Grid Energy Today (Export)",
    "Power grid sells electricity monthly": "Grid Energy Month (Export)",
    "Grid sells electricity annually": "Grid Energy Year (Export)",
    "Total feed-grid energy": "Accumulated Sell Power",
}

# The nameplate ratings, which become diagnostic sensors. The output rating
# voltage is deliberately not here: it tracks the writable Output Voltage
# control, as on devcodes 2451 and 2452, and is declared a setting instead.
RATINGS = {
    "Grid Rating Voltage": "grid rated voltage",
    "Grid Rating Current": "grid rated current",
    "Battery Rating Voltage": "battery rated voltage",
    "AC Output Rating Current": "rated current",
    "AC Output Rating Frequency": "rated frequency",
    "AC Output Rating Apparent Power": "rated apparent power",
    "AC Output Rating Active Power": "rated power",
}

# Setpoints the collector returns among the telemetry, each the value of a
# control this account publishes, named here as the committed template spells
# the control.
SETTINGS = {
    "AC Input Range": "bse_ac_input_range",
    "AC Output Rating Voltage": "gd_bse_input_voltage",
    "Battery Bulk Voltage": "bat_charging_bulk_voltage",
    "Battery Float Voltage": "bat_charging_float_voltage",
    "Battery Re-Charge Voltage": "bat_battery_charging_voltage",
    "Battery Re-Discharge Voltage": "bat_battery_dischargevoltage",
    "Battery Type": "bat_battery_type",
    "Max AC Charging Current": "bat_ac_charging_current",
    "Max Charging Current": "bat_max_charging_current",
}

# Readings that reach no entity on purpose. None carries a unit, so none holds
# the support card open, and each would need a canonical key of its own.
UNPUBLISHED = {
    "AC2 Output Status",
    "Machine Type",
    "Main CPU Firmware Version",
    "Parallel Max Num",
    "Secondary CPU Firmware Version",
}


def _key(title: str, devcode: int = 6400) -> str | None:
    """The canonical sensor this raw title reaches on that devcode."""
    return resolved_key_for(devcode, {"title": title, "val": "1"})


def _device() -> dict[str, Any]:
    payload = json.loads(EVIDENCE.read_text("utf-8"))
    devices = payload["data"]["devices"]
    assert len(devices) == 1
    assert devices[0]["devcode"] == DEVCODE
    return devices[0]


def _readings() -> dict[str, dict[str, Any]]:
    return {
        str(reading["title"]): reading for reading in _device()["readings"]
    }


def _controls() -> dict[str, dict[str, Any]]:
    return {field["id"]: field for field in _device()["control_fields"]}


def test_the_devcode_is_registered() -> None:
    assert is_devcode_supported(DEVCODE)


def test_every_reading_that_carries_a_unit_reaches_an_entity() -> None:
    """The gap the report was about, asserted against the download itself.

    A reading the collector labels with a unit is a measurement, and a
    measurement that resolves to nothing is dropped in silence - which is the
    usual shape of a devcode added for one reported symptom.
    """
    missing = [
        title
        for title, reading in _readings().items()
        if str(reading.get("unit") or "").strip()
        and _key(title) is None
        and not is_setting_reading(DEVCODE, title)
    ]

    assert missing == []


def test_every_counter_resolves_and_is_scaled_from_watt_hours() -> None:
    """Twenty-four counters, every one of them in watt-hours.

    The collector labels them so itself and the registry scales from that
    label, so the declaration only states what the vendor showed in case a
    payload omits the unit. Getting this wrong by a thousand is the defect
    that put one enormous spike on an energy dashboard in #53.
    """
    readings = _readings()

    for title, key in COUNTERS.items():
        assert readings[title]["unit"] == "Wh", title
        assert _key(title) == key, title
        assert declared_reading_unit(DEVCODE, key) == "Wh", key


def test_the_lifetime_figure_agrees_with_the_summary_endpoint() -> None:
    """What says this collector's lifetime counter really is in watt-hours.

    Devcode 2452 reports its own in kilowatt-hours and leaves it out of the
    scaling table, so the unit cannot be inferred from the name. Here the two
    endpoints answer in the same download: 610900 against 610.9.
    """
    readings = _readings()

    total = float(readings["Total generation"]["value"])
    summary = float(readings["energyTotal"]["value"])

    assert readings["energyTotal"]["unit"] == "kWh"
    assert total == summary * 1000


def test_every_period_counter_is_classified_as_one_that_resets() -> None:
    """A daily or monthly counter going back to zero is a real meter reset.

    Holding one over midnight would be a worse bug than the dropped-sample
    hold it would be imitating (#103), so the ten keys this devcode adds are
    declared rather than guessed from their names.
    """
    for title, key in COUNTERS.items():
        resets = not title.startswith("Total")
        assert (key in RESETTING_CUMULATIVE_KEYS) is resets, title
        assert cumulative_sensor_key(key) == key, key


def test_the_nameplate_ratings_become_diagnostic_sensors() -> None:
    for title, key in RATINGS.items():
        assert _key(title) == key, title


def test_every_declared_setting_is_a_control_this_account_publishes() -> None:
    """A setting is not a reading whichever way the vendor delivers it.

    Declaring one that is not really a control would hide a measurement; not
    declaring one that is tells the owner a reading is missing when none is.
    So each is checked against the control template in the same download.
    """
    controls = _controls()

    for title, field_id in SETTINGS.items():
        assert is_setting_reading(DEVCODE, title), title
        assert field_id in controls, field_id


def test_the_output_rating_voltage_tracks_the_control_rather_than_the_hardware() -> (
    None
):
    """Why it is a setting here and a rating on devcode 2334.

    Both read 230.0 in this download, and the control is writable.
    """
    assert _readings()["AC Output Rating Voltage"]["value"] == "230.0"
    assert _controls()["gd_bse_input_voltage"]["value"] == "230.0"
    assert is_setting_reading(DEVCODE, "AC Output Rating Voltage")


def test_the_readings_left_unpublished_carry_no_unit() -> None:
    """Each would need a canonical key of its own, and none is a measurement."""
    readings = _readings()

    for title in UNPUBLISHED:
        assert str(readings[title].get("unit") or "").strip() == "", title
        assert _key(title) is None, title


def test_the_family_resolves_one_vendor_title_to_one_sensor() -> None:
    """Devcode 2451 sends these same spellings (#74).

    A title meaning one thing on one devcode of a family and another on the
    next is the kind of divergence nothing else would catch.
    """
    shared = [
        "AC Output Active Power",
        "AC1 Output Apparent Power",
        "AC1 Output Frequency",
        "AC1 Output Voltage",
        "Battery Capacity",
        "Output Load Percent",
        "Output Source Priority",
        "PV1 Charging Power",
        "PV1 Input Current",
        "PV1 Input Voltage",
        "PV2 Charging power",
        "PV2 Input current",
        "PV2 Input voltage",
        "Today generation",
        "Total generation",
        "Grid Rating Current",
        "Grid Rating Voltage",
        "Battery Rating Voltage",
        "AC Output Rating Active Power",
        "AC Output Rating Apparent Power",
        "AC Output Rating Current",
        "AC Output Rating Frequency",
    ]

    for title in shared:
        assert _key(title) == _key(title, FAMILY), title


def test_the_running_state_is_published_from_the_title_the_vendor_uses() -> None:
    """The collector reports the mode under "Model", which reads "Battery Mode".

    Devcodes 2334, 2428 and 2449 send the same title and publish nothing for
    it, which is a gap of its own and not this devcode's to close: adding the
    mapping there changes what three devcodes' installations publish.
    """
    assert _readings()["Model"]["value"] == "Battery Mode"
    assert _key("Model") == "Operating mode"
