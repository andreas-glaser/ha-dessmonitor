"""Eybond Data Collector (devcode 2375).

Enertik IVM-3K-24, a 3 kW 24 V off-grid inverter used with the WatchPower app
(#128). It sends the PI30 titles devcode 2449 does, for one array and one AC
output. Evidence is ``docs/evidence/devcodes/analysis_2375.json``.

``Model`` carries the running state and this collector sends no ``Operating
mode``, so it is mapped here, as on devcode 6400.

``Battery Charge Voltage`` and ``Battery Discharge Voltage`` are not
measurements. They read 23.0 V and 27.0 V, as the Back to Grid Voltage and Back
to Discharge Voltage controls do.
"""

from __future__ import annotations

import re
from typing import Any

DEVICE_INFO = {
    "name": "Eybond Data Collector (devcode 2375)",
    "description": "Eybond data collector/gateway",
    "manufacturer": "Eybond",
    "known_inverters": ["Enertik IVM-3K-24"],
    "supported_features": [
        "real_time_monitoring",
        "energy_tracking",
        "battery_management",
        "solar_tracking",
        "parameter_control",
    ],
}

OUTPUT_PRIORITY_MAPPING: dict[str, str] = {
    "UTI": "Utility First",
    "SOL": "Solar First",
    "SBU": "Solar → Battery → Utility",
}

CHARGER_PRIORITY_MAPPING: dict[str, str] = {
    "Solar First": "PV First",
    "Solar + Utility": "PV Is At The Same Level As Utility",
    "Solar Only": "Only PV",
}

OPERATING_MODE_MAPPING: dict[str, str] = {
    "Line Mode": "Grid Mode",
    "Battery Mode": "Battery Mode",
}

SENSOR_TITLE_MAPPINGS: dict[str, str] = {
    "Model": "Operating mode",
    "AC Output Active Power": "Output Active Power",
    "AC Output Apparent Power": "Output Apparent Power",
    "AC Output Frequency": "Output Frequency",
    "AC Output Voltage": "Output Voltage",
    "Output Load Percent": "Load Percent",
    "Output Source Priority": "Output priority",
    "Battery Capacity": "State of Charge",
    "PV Input Voltage": "PV Voltage",
    "PV Input Current For Battery": "PV Charging Current",
    # The summary endpoint's output figure reads 0 kW while the inverter
    # reports 102 W, so it must not become a sensor beside the real one.
    "outpower": "Output Active Power",
    # Nameplate ratings, none of which is a control on this devcode.
    "AC Output Rating Active Power": "rated power",
    "AC Output Rating Apparent Power": "rated apparent power",
    "AC Output Rating Current": "rated current",
    "Battery Rating Voltage": "battery rated voltage",
    "Grid Rating Current": "grid rated current",
    "Grid Rating Voltage": "grid rated voltage",
}

# Each is the value of a control the same device offers, except the last: PI30
# documents that field as the voltage offset at which the fans switch on.
SETTING_READINGS: set[str] = {
    "AC Input Range",
    "AC Output Rating Frequency",
    "AC Output Rating Voltage",
    "Battery Charge Voltage",
    "Battery Discharge Voltage",
    "Battery Type",
    "Bulk Charging Voltage",
    "Float Charging Voltage",
    "Max. AC Charging Current",
    "Max. Charging Current",
    "Battery Voltage Offset",
}

VALUE_TRANSFORMATIONS: dict = {}

PARAMETER_SENSOR_NAMES: set[str] = set()

# The platform offers the 12, 24 and 48 V choices of these two settings in one
# list, whatever the inverter behind the collector is. Only the group for the
# reported battery rating is offered. FULL (0.0) belongs to every rating.
_VOLTAGE_RANGES: dict[str, dict[int, tuple[float, float]]] = {
    # Back to Grid Voltage
    "bat_battery_charging_voltage": {
        12: (11.0, 12.8),
        24: (22.0, 25.5),
        48: (44.0, 51.0),
    },
    # Back to Discharge Voltage
    "bat_battery_dischargevoltage": {
        12: (12.0, 14.5),
        24: (24.0, 29.0),
        48: (48.0, 58.0),
    },
}
_FULL = "FULL"
_RATING_RE = re.compile(r"([0-9]+)(?:\.0+)?")


def _battery_rating(data: list[dict[str, Any]]) -> int | None:
    """Return the battery voltage the inverter is rated for, if it says so."""
    for point in data:
        if point.get("title") == "Battery Rating Voltage":
            match = _RATING_RE.fullmatch(str(point.get("val")).strip())
            return int(match.group(1)) if match else None
    return None


def filter_control_options(
    param_id: str, options: dict[str, str], data: list[dict[str, Any]]
) -> dict[str, str]:
    """Drop the voltage choices meant for another battery voltage."""
    ranges = _VOLTAGE_RANGES.get(param_id)
    if ranges is None:
        return options
    limits = ranges.get(_battery_rating(data) or 0)
    if limits is None:
        raise ValueError("missing or unsupported battery rating voltage")
    low, high = limits
    return {
        key: label
        for key, label in options.items()
        if label == _FULL or low <= float(label) <= high
    }


# The template in the committed evidence is 32 fields: battery voltages and
# currents, both priorities, equalization, the output voltage and frequency,
# and the display, buzzer and restart switches. All but one are owner settings.
CONTROLS_REVIEWED = True

PROTECTED_CONTROLS: frozenset[str] = frozenset(
    {
        # Restore To The Default
        "sys_set_default",
    }
)

DEVCODE_CONFIG = {
    "device_info": DEVICE_INFO,
    "output_priority_mapping": OUTPUT_PRIORITY_MAPPING,
    "charger_priority_mapping": CHARGER_PRIORITY_MAPPING,
    "operating_mode_mapping": OPERATING_MODE_MAPPING,
    "sensor_title_mappings": SENSOR_TITLE_MAPPINGS,
    "value_transformations": VALUE_TRANSFORMATIONS,
    "parameter_sensor_names": PARAMETER_SENSOR_NAMES,
    "setting_readings": SETTING_READINGS,
    "control_options_filter": filter_control_options,
    "controls_reviewed": CONTROLS_REVIEWED,
    "protected_controls": PROTECTED_CONTROLS,
}
