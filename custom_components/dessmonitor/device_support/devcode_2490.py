"""Read-only DessMonitor cloud telemetry for the Felicity Solar IVEM5048."""

from __future__ import annotations

from math import isfinite
from typing import Any

DEVICE_INFO = {
    "name": "DessMonitor Data Collector (devcode 2490)",
    "description": "Wi-Fi Plug Pro-03 cloud telemetry for the Felicity Solar IVEM5048",
    "manufacturer": "DessMonitor",
    "known_inverters": ["Felicity Solar IVEM5048"],
    "supported_features": [
        "real_time_monitoring",
        "energy_tracking",
        "battery_management",
        "solar_tracking",
    ],
}

OPERATING_MODE_MAPPING = {
    "PowerOnMode": "Power On",
    "StandbyMode": "Standby",
    "BypassMode": "Grid Mode",
    "BatteryMode": "Battery",
    "FaultMode": "Fault",
    "LineMode": "Line",
    "PVChargeMode": "PV Charge",
}
DAILY_PV_ENERGY_TITLE = "PV Generated energy inquiry This day"

SENSOR_TITLE_MAPPINGS = {
    "AC intput voltage": "Grid Voltage",
    "AC intput frequency": "Grid Frequency",
    "AC output voltage": "Output Voltage",
    "AC output active power": "Output Active Power",
    "AC output apparent power": "Output Apparent Power",
    "Working mode": "Operating mode",
    "BMSSoc": "BMS State of Charge",
    "Load percentage": "Load Percent",
    "PV input power": "PV Power",
    "PV input voltage": "PV Voltage",
    "Line connect": "Grid Status",
    "Line flow": "Line Flow",
    "Batter flow": "Battery Flow",
    "Battery charging stage": "Charge Mode",
    "Battery connect": "Battery Status",
    "PV input connect": "PV Status",
    "Load connect": "Load Connection Permission",
    "Load flow": "Load Status",
    "PV MPPT flow": "PV MPPT Flow",
    "CPU1 F/W Version": "Software version",
    DAILY_PV_ENERGY_TITLE: "energyToday",
    "PV Generated energy inquiry This month": "Energy Month",
    "PV Generated energy inquiry This year": "Energy Year",
    "Load consumption energy inquiry This day": "Daily Load Energy",
    "Load consumption energy inquiry This month": "Monthly Load Energy",
    "Load consumption energy inquiry This year": "Yearly Load Energy",
    "Energy stored function": "Reported Stored Energy Counter",
}


def _grid_frequency(value: Any) -> float | None:
    """Zero was reported even with usable AC input on the sampled firmware."""
    try:
        frequency = float(value)
    except (TypeError, ValueError):
        return None
    return frequency if isfinite(frequency) and frequency > 0 else None


def _bms_soc(value: Any) -> float | None:
    """Reject invalid percentages and preserve zero as a real reading."""
    try:
        soc = float(value)
    except (TypeError, ValueError):
        return None
    return soc if 0 <= soc <= 100 else None


def _operating_mode(value: Any) -> str:
    """Publish only modes established by the 2490 evidence."""
    if isinstance(value, str) and value in OPERATING_MODE_MAPPING.values():
        return value
    return "Unknown"


DEVCODE_CONFIG = {
    "device_info": DEVICE_INFO,
    "operating_mode_mapping": OPERATING_MODE_MAPPING,
    "sensor_title_mappings": SENSOR_TITLE_MAPPINGS,
    "sensor_source_aliases": {
        "energyToday": (DAILY_PV_ENERGY_TITLE,),
        "Grid Voltage": ("Grid Voltage", "AC intput voltage"),
        "Grid Frequency": ("Grid Frequency", "AC intput frequency"),
        "Grid Status": ("Grid Status", "Line connect"),
        "Output Voltage": ("Output Voltage", "AC output voltage"),
        "Output Active Power": ("Output Active Power", "AC output active power"),
        "Output Apparent Power": ("Output Apparent Power", "AC output apparent power"),
        "Operating mode": ("Operating mode", "Working mode"),
        "Charge Mode": ("Charge Mode", "Battery charging stage"),
        "PV Power": ("PV Power", "PV input power"),
        "PV Voltage": ("PV Voltage", "PV input voltage"),
        "Software version": ("Software version", "CPU1 F/W Version"),
        "BMS State of Charge": ("BMS State of Charge", "BMSSoc"),
        "Load Percent": ("Load Percent", "Load percentage"),
        "Battery Status": ("Battery Status", "Battery connect"),
        "Battery Flow": ("Battery Flow", "Batter flow"),
        "PV Status": ("PV Status", "PV input connect"),
        "Load Connection Permission": ("Load Connection Permission", "Load connect"),
        "Load Status": ("Load Status", "Load flow"),
    },
    "value_transformations": {
        "Grid Frequency": _grid_frequency,
        "BMS State of Charge": _bms_soc,
        "Operating mode": _operating_mode,
    },
    "control_field_mappings": {},
    "controls_reviewed": False,
}
