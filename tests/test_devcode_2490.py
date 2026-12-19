"""Felicity Solar IVEM5048 cloud telemetry and entity compatibility."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from custom_components.dessmonitor.device_support import apply_devcode_transformations
from custom_components.dessmonitor.device_support.device_registry import (
    control_enabled_by_default,
    get_devcode_config,
)
from custom_components.dessmonitor.sensor import _build_sensor_entities
from custom_components.dessmonitor.support_report import device_support_status

SERIAL = "TEST-SERIAL"


def point(title, value, unit=""):
    return {"title": title, "val": value, "unit": unit}


@pytest.fixture
def device(hass):
    payload = {
        "device": {"devcode": 2490},
        "collector": {"pn": "TEST-PN"},
        "data": [],
    }
    return MagicMock(hass=hass, data={SERIAL: payload}), payload


def entities(coordinator):
    return {
        entity.unique_id.removeprefix(f"{SERIAL}_"): entity
        for entity in _build_sensor_entities(coordinator, set())
    }


def test_diagnostics_readings_publish_with_existing_entities_and_no_controls(device):
    coordinator, payload = device
    evidence = (
        Path(__file__).resolve().parents[1]
        / "docs/evidence/devcodes/analysis_2490.json"
    )
    report = json.loads(evidence.read_text(encoding="utf-8"))["data"]["devices"][0]
    payload["data"] = [
        point(row["title"], row["value"], row["unit"]) for row in report["readings"]
    ]
    config = get_devcode_config(2490)
    assert config["device_info"]["known_inverters"] == ["Felicity Solar IVEM5048"]
    assert config["control_field_mappings"] == {}
    assert config["controls_reviewed"] is False
    assert not control_enabled_by_default(2490, "example-control")

    support = device_support_status(2490, payload["data"])
    assert support["status"] == "supported"
    assert (support["resolved"], support["total"], support["sensors"]) == (34, 40, 33)
    assert support["unresolved_without_unit"] == [
        "BMSConnetNum",
        "CPU2 F/W Version",
        "DeviceType",
        "Power flow version",
        "SettingDataSn",
        "SubType",
    ]

    sensors = entities(coordinator)
    assert len(sensors) == 34
    assert sensors["battery_power"].native_value == -410
    assert sensors["battery_current"].native_value == -7
    assert sensors["battery_voltage"].native_value == 53.28
    assert sensors["load_percent"].native_value == 10
    assert sensors["data_source"].native_value == "Cloud"
    assert sensors["outpower"].name.endswith("Inverter Output Power")
    assert sensors["outpower"].native_unit_of_measurement == "kW"
    assert sensors["outpower"].native_value == 0.239
    assert sensors["energytotal"].native_value == 12627.97
    assert sensors["reported_stored_energy_counter"].native_value == 12627.971
    assert sensors["reported_stored_energy_counter"].entity_category == "diagnostic"
    assert sensors["last_reading_received"].device_class == "timestamp"


@pytest.mark.parametrize(
    ("title", "key", "unit", "device_class", "state_class"),
    [
        ("AC intput voltage", "grid_voltage", "V", "voltage", "measurement"),
        ("AC intput frequency", "grid_frequency", "Hz", "frequency", "measurement"),
        ("AC output voltage", "output_voltage", "V", "voltage", "measurement"),
        ("AC output active power", "output_active_power", "W", "power", "measurement"),
        (
            "AC output apparent power",
            "output_apparent_power",
            "VA",
            "apparent_power",
            "measurement",
        ),
        ("PV input power", "pv_power", "W", "power", "measurement"),
        ("PV input voltage", "pv_voltage", "V", "voltage", "measurement"),
        ("BMSSoc", "bms_state_of_charge", "%", "battery", "measurement"),
        (
            "PV Generated energy inquiry This day",
            "energytoday",
            "kWh",
            "energy",
            "total_increasing",
        ),
        (
            "PV Generated energy inquiry This month",
            "energy_month",
            "kWh",
            "energy",
            "total_increasing",
        ),
        (
            "PV Generated energy inquiry This year",
            "energy_year",
            "kWh",
            "energy",
            "total_increasing",
        ),
        (
            "Load consumption energy inquiry This day",
            "daily_load_energy",
            "kWh",
            "energy",
            "total_increasing",
        ),
        (
            "Load consumption energy inquiry This month",
            "monthly_load_energy",
            "kWh",
            "energy",
            "total_increasing",
        ),
        (
            "Load consumption energy inquiry This year",
            "yearly_load_energy",
            "kWh",
            "energy",
            "total_increasing",
        ),
        (
            "Energy stored function",
            "reported_stored_energy_counter",
            "kWh",
            "energy",
            None,
        ),
    ],
)
def test_numeric_fields(device, title, key, unit, device_class, state_class):
    coordinator, payload = device
    payload["data"] = [point(title, "17", "HZ" if unit == "Hz" else unit)]
    sensor = entities(coordinator)[key]
    assert sensor.native_value == 17
    assert sensor.native_unit_of_measurement == unit
    assert sensor.device_class == device_class
    assert sensor.state_class == state_class


def test_operating_mode_and_utility_are_independent(device):
    coordinator, payload = device
    observations = [
        (
            "BatteryMode",
            0,
            "Line abnormal",
            "No power flow",
            "Battery discharging",
            "No charge",
            "Battery",
        ),
        (
            "BypassMode",
            219,
            "Line normal",
            "Draw power from Line",
            "Battery charging",
            "Bulk charge",
            "Grid Mode",
        ),
        (
            "BatteryMode",
            0,
            "Line abnormal",
            "No power flow",
            "Battery discharging",
            "Bulk charge",
            "Battery",
        ),
        (
            "Unrecognized mode",
            219,
            "Line normal",
            "No power flow",
            "Battery discharging",
            "No charge",
            "Unknown",
        ),
    ]
    for index, (mode, volts, status, flow, battery, stage, expected) in enumerate(
        observations
    ):
        payload["data"] = [
            point("Working mode", mode),
            point("AC intput voltage", volts, "V"),
            point("Line connect", status),
            point("Line flow", flow),
            point("Batter flow", battery),
            point("Battery charging stage", stage),
        ]
        if index == 0:
            sensors = entities(coordinator)
            assert sensors["operating_mode"].device_class == "enum"
        assert sensors["operating_mode"].native_value == expected
        assert sensors["grid_voltage"].native_value == volts
        assert sensors["grid_status"].native_value == status
        assert sensors["line_flow"].native_value == flow
        assert sensors["battery_flow"].native_value == battery
        assert sensors["charge_mode"].native_value == stage

    payload["data"] = []
    assert sensors["operating_mode"].native_value is None
    assert sensors["grid_voltage"].native_value is None


@pytest.mark.parametrize(
    ("title", "key", "value", "expected"),
    [
        ("BMSSoc", "bms_state_of_charge", "0", 0),
        ("BMSSoc", "bms_state_of_charge", "100", 100),
        ("BMSSoc", "bms_state_of_charge", "-1", None),
        ("BMSSoc", "bms_state_of_charge", "101", None),
        ("BMSSoc", "bms_state_of_charge", "NaN", None),
        ("BMSSoc", "bms_state_of_charge", "--", None),
        ("AC intput frequency", "grid_frequency", "0.00", None),
        ("AC intput frequency", "grid_frequency", None, None),
        ("AC intput voltage", "grid_voltage", "--", None),
        ("Working mode", "operating_mode", None, "Unknown"),
    ],
)
def test_missing_invalid_and_zero_values(device, title, key, value, expected):
    coordinator, payload = device
    payload["data"] = [point(title, value)]
    assert entities(coordinator)[key].native_value == expected


def test_zero_frequency_remains_valid_on_another_devcode():
    reading = point("Grid Frequency", "0.00", "Hz")
    assert apply_devcode_transformations(2452, reading)["val"] == "0.00"


@pytest.mark.parametrize(
    "period,key",
    [
        ("day", "daily_load_energy"),
        ("month", "monthly_load_energy"),
        ("year", "yearly_load_energy"),
    ],
)
def test_load_counter_publishes_new_period_values(device, period, key):
    coordinator, payload = device
    reading = point(f"Load consumption energy inquiry This {period}", "50.2", "kWh")
    payload["data"] = [reading]
    sensor = entities(coordinator)[key]
    assert sensor.native_value == 50.2
    assert sensor.state_class == "total_increasing"
    reading["val"] = "0"
    assert sensor.native_value == 0
    reading["val"] = "0.1"
    assert sensor.native_value == 0.1
