"""Eybond Data Collector (devcode 6514)."""

from __future__ import annotations

from .eybond_ess import SETTING_READINGS

DEVICE_INFO = {
    "name": "Eybond Data Collector (devcode 6514)",
    "description": "Eybond data collector/gateway for dual-output inverters",
    "manufacturer": "Eybond",
    "known_inverters": [
        "ANENJI 5KW 48V Hybrid Solar Inverter",
        "Aninerel 6.2KW 48V",
        "Aninerel 4.2KW 24V (firmware 8.50.18.3, external Wi-Fi module)",
        "ANENJI 4.2KW 24V",
    ],
    "supported_features": [
        "real_time_monitoring",
        "battery_management",
        "solar_tracking",
        "parameter_control",
        "split_phase_output",
    ],
}

# Codes from the API control enums bse_eybond_read_55 and bat_eybond_read_74.
OUTPUT_PRIORITY_MAPPING: dict[str, str] = {
    "UTI": "Utility First",
    "SOL": "Solar First",
    "SBU": "Solar → Battery → Utility",
    "SUB": "Solar → Utility → Battery",
    "SUF": "Solar → Utility First",
}

# "CSO" is the third code this collector offers and is left unlabelled: its
# meaning is not established by the API, the manual, or an observed reading, and
# a wrong charge-source label would be worse than the raw code.
CHARGER_PRIORITY_MAPPING: dict[str, str] = {
    "SNU": "Solar and Utility",
    "OSO": "Only Solar",
    # The vendor manual for the Aninerel 4.2KW 24V names CSO solar-first
    # charging: solar charges as priority and utility only steps in when solar
    # is unavailable (#56).
    "CSO": "Solar First",
}

OPERATING_MODE_MAPPING: dict[str, str] = {
    "OffgridMode": "Off-grid Mode",
}

SENSOR_TITLE_MAPPINGS: dict[str, str] = {
    # Fix typos
    "Total Output Aparent Power": "Output Apparent Power",
    "Output L1 Aparent Power": "Output L1 Apparent Power",
    "Output L2 Aparent Power": "Output L2 Apparent Power",
    # This collector reports only per-leg and summed output, no single "Output" set
    "Total Output Active Power": "Output Active Power",
    "Total Output Current": "Output Current",
    "Total Load Percentage": "Load Percent",
    # PV sensors
    "PV Charging Power": "PV Charge Power",
    # Firmware 8.50.12.3 reports SOC under this name
    "Battery percentage": "State of Charge",
}

VALUE_TRANSFORMATIONS: dict = {}

# Firmware 8.50.12.3 reports SOC as bt_battery_capacity in queryDeviceParsEs.
# The coordinator selects parameters by their API name, not their ID.
PARAMETER_SENSOR_NAMES: set[str] = {"Battery percentage"}

# The setpoints this collector returns among the telemetry, shared with the
# other Eybond ESS collectors in ``eybond_ess``. Every one is spelled exactly
# as a control field on the same device and carries the value that control
# reads back, so each already reaches Home Assistant as a number or select
# entity, or, for "Output mode", is a control with a single option and nothing
# to choose. A sensor for them would be a second entity for one setting. The
# evidence is the ANENJI 4.2KW 24V diagnostics download in
# ``docs/evidence/devcodes/analysis_6514_anenji_4200.json``: of its 76 counted
# titles 38 resolved, and the support report told the owner twenty readings
# were missing when every one of the twenty was a setting. The earlier CLI
# analysis recorded a unit for its first twenty samples only, which is why the
# coverage guard never saw them.

# This devcode's control template has been read against the committed
# evidence, so its controls are registered enabled rather than left for the
# owner to find (#90).
#
# The committed template is 41 owner settings, the Eybond ESS setpoint
# vocabulary this profile shares with devcodes 6515 and 6544.
#
# The fields below are registered disabled instead. Each is destructive,
# irreversible or a grid-compliance setting, and none is something to change
# by accident; an owner who wants one enables it once.
CONTROLS_REVIEWED = True

PROTECTED_CONTROLS: frozenset[str] = frozenset(
    {
        # Remote switch, which stops the inverter
        "sys_eybond_read_92",
    }
)

# The platform's option codes are the register values themselves. An owner of
# an Anenji 5 kW set UTI, SBU, SUB, SUF and all three charger modes, and
# registers 301 and 331 followed (#120). SOL is 1 in the protocol document and
# was seen as 1 on devcode 2376.
LOCAL_CONTROL_OPTION_VALUES: dict[str, dict[str, str]] = {
    "bse_eybond_read_55": {"0": "0", "1": "1", "2": "2", "3": "3", "4": "4"},
    "bat_eybond_read_74": {"1": "1", "2": "2", "3": "3"},
}


DEVCODE_CONFIG = {
    "device_info": DEVICE_INFO,
    "output_priority_mapping": OUTPUT_PRIORITY_MAPPING,
    "charger_priority_mapping": CHARGER_PRIORITY_MAPPING,
    "operating_mode_mapping": OPERATING_MODE_MAPPING,
    "sensor_title_mappings": SENSOR_TITLE_MAPPINGS,
    "value_transformations": VALUE_TRANSFORMATIONS,
    "parameter_sensor_names": PARAMETER_SENSOR_NAMES,
    "setting_readings": SETTING_READINGS,
    "local_control_option_values": LOCAL_CONTROL_OPTION_VALUES,
    "controls_reviewed": CONTROLS_REVIEWED,
    "protected_controls": PROTECTED_CONTROLS,
}
