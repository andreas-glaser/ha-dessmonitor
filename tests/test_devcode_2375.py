"""Devcode 2375, an Enertik IVM-3K-24 (#128)."""

from __future__ import annotations

import pytest

from custom_components.dessmonitor.const import SENSOR_TYPES
from custom_components.dessmonitor.device_support.device_registry import (
    apply_devcode_transformations,
    control_enabled_by_default,
    filter_control_options,
    get_all_charger_priorities,
    get_all_operating_modes,
    get_all_output_priorities,
)
from custom_components.dessmonitor.support_report import build_support_report

DEVCODE = 2375

# What the reporter's collector sent, title, value and unit.
READINGS = (
    ("Timestamp", "2026-12-26 17:42:48", ""),
    ("Grid Voltage", "204.0", "V"),
    ("Grid Frequency", "50.2", "Hz"),
    ("PV Input Voltage", "0.0", "V"),
    ("Battery Voltage", "27.0", "V"),
    ("Battery Capacity", "100", "%"),
    ("Battery Charging Current", "0", "A"),
    ("Battery Discharge Current", "0", "A"),
    ("AC Output Voltage", "206.0", "V"),
    ("AC Output Frequency", "50.2", "Hz"),
    ("AC Output Apparent Power", "159", "VA"),
    ("AC Output Active Power", "102", "W"),
    ("Output Load Percent", "5", "%"),
    ("Machine Type", "Off Grid", ""),
    ("Grid Rating Voltage", "230.0", "V"),
    ("Grid Rating Current", "13.0", "A"),
    ("Battery Rating Voltage", "24.0", "V"),
    ("AC Output Rating Voltage", "230.0", "V"),
    ("AC Output Rating Current", "13.0", "A"),
    ("AC Output Rating Frequency", "50.0", "Hz"),
    ("AC Output Rating Apparent Power", "3000", "VA"),
    ("AC Output Rating Active Power", "3000", "W"),
    ("Battery Charge Voltage", "23.0", "V"),
    ("Bulk Charging Voltage", "29.2", "V"),
    ("Float Charging Voltage", "27.0", "V"),
    ("Battery Type", "FLD", ""),
    ("Max. AC Charging Current", "25.0", "A"),
    ("Max. Charging Current", "40.0", "A"),
    ("AC Input Range", "APL", ""),
    ("Output Source Priority", "UTI", ""),
    ("Charger Source Priority", "Utility First", ""),
    ("Battery Discharge Voltage", "27.0", "V"),
    ("BUS Voltage", "450", "v"),
    ("PV Input Current For Battery", "0", "A"),
    ("Battery Voltage From SCC", "26.7", "V"),
    ("Load Status", "Load on", ""),
    ("Charging Status", "Charging On With AC Charge On", ""),
    ("Battery Voltage Offset", "0", "V"),
    ("PV Power", "0", "W"),
    ("Model", "Line Mode", ""),
    ("energyToday", "0.0000", "kWh"),
    ("energyTotal", "0.0140", "kWh"),
)


def _transform(title: str, value: str, unit: str = "") -> dict:
    return apply_devcode_transformations(
        DEVCODE, {"title": title, "val": value, "unit": unit}
    )


def test_every_reading_with_a_unit_is_accounted_for() -> None:
    readings = [{"title": t, "val": v, "unit": u} for t, v, u in READINGS]

    support = build_support_report(devcode=DEVCODE, readings=readings)["support"]

    assert support["unresolved_with_unit"] == []


def test_no_two_readings_share_a_sensor() -> None:
    assert len({_transform(*row)["title"] for row in READINGS}) == len(READINGS)


@pytest.mark.parametrize(
    ("title", "sensor"),
    [
        ("AC Output Active Power", "Output Active Power"),
        ("AC Output Apparent Power", "Output Apparent Power"),
        ("AC Output Voltage", "Output Voltage"),
        ("AC Output Frequency", "Output Frequency"),
        ("Battery Capacity", "State of Charge"),
    ],
)
def test_the_readings_the_reporter_missed_reach_a_sensor(title, sensor) -> None:
    assert _transform(title, "1")["title"] == sensor
    assert sensor in SENSOR_TYPES


def test_the_empty_summary_power_does_not_get_its_own_sensor() -> None:
    assert _transform("outpower", "0", "kW")["title"] == "Output Active Power"


@pytest.mark.parametrize(
    ("title", "values", "offered"),
    [
        ("Model", ("Line Mode", "Battery Mode"), get_all_operating_modes),
        ("Output Source Priority", ("UTI", "SOL", "SBU"), get_all_output_priorities),
        (
            "Charger Source Priority",
            ("Utility First", "Solar First", "Solar + Utility", "Solar Only"),
            get_all_charger_priorities,
        ),
    ],
)
def test_every_state_is_one_its_sensor_offers(title, values, offered) -> None:
    states = [_transform(title, value)["val"] for value in values]

    assert set(states) <= set(offered())
    assert len(set(states)) == len(values)


# The choices the platform sends, from the committed download.
BACK_TO_GRID = {v: v for v in ("11.0", "12.8", "22.0", "25.5", "44.0", "51.0")}
BACK_TO_DISCHARGE = {
    "0.0": "FULL",
    **{v: v for v in ("12.0", "14.5", "24.0", "29.0", "48.0", "58.0")},
}


def _rated(value: str) -> list[dict]:
    return [{"title": "Battery Rating Voltage", "val": value, "unit": "V"}]


@pytest.mark.parametrize(
    ("rating", "grid", "discharge"),
    [
        ("12.0", ["11.0", "12.8"], ["0.0", "12.0", "14.5"]),
        ("24.0", ["22.0", "25.5"], ["0.0", "24.0", "29.0"]),
        ("48", ["44.0", "51.0"], ["0.0", "48.0", "58.0"]),
    ],
)
def test_voltage_choices_follow_the_battery_rating(rating, grid, discharge) -> None:
    def offered(field: str, options: dict[str, str]) -> list[str]:
        return list(filter_control_options(DEVCODE, field, options, _rated(rating)))

    assert offered("bat_battery_charging_voltage", BACK_TO_GRID) == grid
    assert offered("bat_battery_dischargevoltage", BACK_TO_DISCHARGE) == discharge


@pytest.mark.parametrize("data", [[], _rated("36.0"), _rated("--")])
def test_no_voltage_is_offered_without_a_known_rating(data) -> None:
    with pytest.raises(ValueError, match="battery rating"):
        filter_control_options(
            DEVCODE, "bat_battery_charging_voltage", BACK_TO_GRID, data
        )


def test_other_controls_keep_every_option() -> None:
    options = {"48": "Cancel", "49": "Activation"}

    assert (
        filter_control_options(
            DEVCODE, "bat_activate_battery_equalization", options, []
        )
        == options
    )


def test_only_the_factory_reset_starts_disabled() -> None:
    assert control_enabled_by_default(DEVCODE, "sys_set_default") is False
    assert control_enabled_by_default(DEVCODE, "bse_output_source_priority") is True
