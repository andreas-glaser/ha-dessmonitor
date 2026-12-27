"""Eybond Data Collector (devcode 2375).

Enertik IVM-3K-24, a 3 kW 24 V off-grid inverter used with the WatchPower app
(#128). It sends the PI30 titles devcode 2449 does, for one array and one AC
output.

``Model`` carries the running state and this collector sends no ``Operating
mode``, so it is mapped here, as on devcode 6400.

``Battery Charge Voltage`` and ``Battery Discharge Voltage`` are not
measurements. They read 23.0 V and 27.0 V, as the Back to Grid Voltage and Back
to Discharge Voltage controls do.
"""

from __future__ import annotations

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

DEVCODE_CONFIG = {
    "device_info": DEVICE_INFO,
    "output_priority_mapping": OUTPUT_PRIORITY_MAPPING,
    "charger_priority_mapping": CHARGER_PRIORITY_MAPPING,
    "operating_mode_mapping": OPERATING_MODE_MAPPING,
    "sensor_title_mappings": SENSOR_TITLE_MAPPINGS,
    "value_transformations": VALUE_TRANSFORMATIONS,
    "parameter_sensor_names": PARAMETER_SENSOR_NAMES,
    "setting_readings": SETTING_READINGS,
}
