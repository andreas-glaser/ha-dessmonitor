"""Devcode 2537, a PowMr SP5K (#126)."""

from __future__ import annotations

import pytest

from custom_components.dessmonitor.device_support.device_registry import (
    apply_devcode_transformations,
    map_control_field,
)
from custom_components.dessmonitor.support_report import build_support_report

DEVCODE = 2537

# What the reporter's collector sent, title, value and unit.
READINGS = (
    ("Timestamp", "2026-12-25 07:54:29", ""),
    ("MachType", "Control reverse machine", ""),
    ("Current state of machine", "mains operation", ""),
    ("BatVolt", "52.8", "V"),
    ("ChargeCurr", "-6.2", "A"),
    ("BatSoc", "30", "%"),
    ("BatTypeSet", "16 series lithium iron phosphate battery", ""),
    ("BusVolt", "398.1", "V"),
    ("Mains voltage", "115.1", "V"),
    ("Grid current", "5.7", "A"),
    ("GridFreq", "59.99", "Hz"),
    ("Mains Current", "10.2", "A"),
    ("PvInputVolt", "322.9", "V"),
    ("PvInputCurr", "0.2", "A"),
    ("PV charging power", "64", "W"),
    ("PvCurr", "0.0", "A"),
    ("ChargePower", "606", "W"),
    ("OutVolt", "117.4", "V"),
    ("InvCurr", "4.7", "A"),
    ("OutFreq", "59.99", "Hz"),
    ("Load current", "1.3", "A"),
    ("Load active", "110", "W"),
    ("Load apparent power", "161", "VA"),
    ("Load rate", "3", "%"),
    ("PV radiator temperature", "32.0", "°C"),
    ("Heat sink B temperature", "44.5", "°C"),
    ("Inverter radiator temperature", "57.5", "°C"),
    ("Battery charge on the same day", "2", "AH"),
    ("Battery discharge on the same day", "42", "AH"),
    ("PV power generation on the day", "0.0", "kWh"),
    ("Load power consumption on the day", "1.8", "kWh"),
    ("Power consumption from the mains on the day of the load", "0.2", "kWh"),
    ("Accumulated battery charge hours", "139438", "AH"),
    ("Accumulated battery discharge time", "98810", "AH"),
    ("Cumulative charge", "1209.1", "AH"),
    ("PV cumulative power generation", "9583.6", "kWh"),
    ("Load cumulative power consumption", "7230.7", "kWh"),
    ("Accumulated load from mains consumption", "1462.3", "kWh"),
    ("Equipment type", "HFP4850U100-H", ""),
    ("battery energy today discharge", "2217.6", "Wh"),
    ("battery energy today charge", "105.6", "Wh"),
    ("battery energy total charge", "441724.8", "Wh"),
    ("battery energy total discharge", "1756867.2", "Wh"),
)


def _published() -> dict[str, object]:
    points = (
        apply_devcode_transformations(DEVCODE, {"title": t, "val": v, "unit": u})
        for t, v, u in READINGS
    )
    return {point["title"]: point["val"] for point in points}


def test_only_the_two_open_questions_are_left_unmapped() -> None:
    readings = [{"title": t, "val": v, "unit": u} for t, v, u in READINGS]

    support = build_support_report(devcode=DEVCODE, readings=readings)["support"]

    assert [row["title"] for row in support["unresolved_with_unit"]] == [
        "Cumulative charge",
        "PvCurr",
    ]


def test_no_two_readings_share_a_sensor() -> None:
    assert len(_published()) == len(READINGS)


def test_the_mains_charging_current_is_not_the_grid_current() -> None:
    published = _published()

    assert float(published["AC charging current"]) == 10.2
    assert float(published["Grid current"]) == 5.7


def test_battery_energy_arrives_in_watt_hours() -> None:
    assert _published()["Battery Energy Today (Discharge)"] == pytest.approx(2.2176)


def test_the_machine_state_is_an_operating_mode() -> None:
    assert _published()["Operating mode"] == "Grid Mode"


def test_the_nominal_voltage_control_does_not_carry_the_readings_name() -> None:
    """Its 48 V would otherwise be shown under the live reading's name."""
    assert map_control_field(DEVCODE, "Battery Voltage") == "Battery nominal voltage"
