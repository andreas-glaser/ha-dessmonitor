"""Eybond Data Collector (devcode 2537).

PowMr SP5K, a 5 kW 48 V inverter whose ``Equipment type`` reads
``HFP4850U100-H`` (#126).

``Mains Current`` is the battery-side current of the mains charger. In the
reporter's download 10.2 A at 52.8 V is 539 W, and with 64 W from the array
that is the 606 W the collector gives as ``ChargePower``. The current drawn
from the grid is ``Grid current``, 5.7 A at 115.1 V.

Left unmapped until the reporter can compare them with the inverter's screen:

- ``Cumulative charge``, an ampere-hour counter whose source is not named.
- ``PvCurr``, which read 0.0 A while the array delivered 64 W.

``contravariant operation`` is published as sent, as on devcode 2548.
"""

from __future__ import annotations

DEVICE_INFO = {
    "name": "Eybond Data Collector (devcode 2537)",
    "description": "Eybond data collector/gateway",
    "manufacturer": "Eybond",
    "known_inverters": ["PowMr SP5K (HFP4850U100-H)"],
    "supported_features": [
        "real_time_monitoring",
        "energy_tracking",
        "battery_management",
        "solar_tracking",
    ],
}

OUTPUT_PRIORITY_MAPPING: dict[str, str] = {}
CHARGER_PRIORITY_MAPPING: dict[str, str] = {}

OPERATING_MODE_MAPPING: dict[str, str] = {
    "mains operation": "Grid Mode",
}

SENSOR_TITLE_MAPPINGS: dict[str, str] = {
    "Current state of machine": "Operating mode",
    "BatSoc": "State of Charge",
    "BatVolt": "Battery Voltage",
    "ChargeCurr": "Battery Current",
    "ChargePower": "Battery Charging Power",
    "BusVolt": "Bus Voltage",
    "Mains voltage": "Grid Voltage",
    "GridFreq": "Grid Frequency",
    "Mains Current": "AC charging current",
    "PvInputVolt": "PV Voltage",
    "PvInputCurr": "PV Current",
    "PV charging power": "PV Power",
    "OutVolt": "Output Voltage",
    "InvCurr": "Inverter Current",
    "OutFreq": "Output Frequency",
    "Load active": "PLoad",
    "Load rate": "Load Percent",
    "Heat sink B temperature": "Radiator 2 Temperature",
    "PV power generation on the day": "Energy Today",
    "Load power consumption on the day": "Daily Load Energy",
    "Power consumption from the mains on the day of the load": (
        "Daily Mains Load Energy"
    ),
    "Load cumulative power consumption": "Accumulated Load Power",
    "Accumulated load from mains consumption": "Accumulated Mains Load Energy",
    "Battery charge on the same day": "Daily Battery Charge Ah",
    "Battery discharge on the same day": "Daily Battery Discharge Ah",
    "Accumulated battery charge hours": "Accumulated Battery Charge Ah",
    "Accumulated battery discharge time": "Accumulated Battery Discharge Ah",
    "battery energy today charge": "Battery Energy Today (Charge)",
    "battery energy today discharge": "Battery Energy Today (Discharge)",
    "battery energy total charge": "Battery Energy Total (Charge)",
    "battery energy total discharge": "Battery Energy Total (Discharge)",
}

# The nominal 48 V setting is a control under the live reading's own name.
CONTROL_FIELD_MAPPINGS: dict[str, str] = {
    "Battery Voltage": "Battery nominal voltage",
}

VALUE_TRANSFORMATIONS: dict = {}

SOURCE_UNITS: dict[str, str] = {
    "Battery Energy Today (Charge)": "Wh",
    "Battery Energy Today (Discharge)": "Wh",
    "Battery Energy Total (Charge)": "Wh",
    "Battery Energy Total (Discharge)": "Wh",
}

PARAMETER_SENSOR_NAMES: set[str] = set()

DEVCODE_CONFIG = {
    "device_info": DEVICE_INFO,
    "output_priority_mapping": OUTPUT_PRIORITY_MAPPING,
    "charger_priority_mapping": CHARGER_PRIORITY_MAPPING,
    "operating_mode_mapping": OPERATING_MODE_MAPPING,
    "sensor_title_mappings": SENSOR_TITLE_MAPPINGS,
    "control_field_mappings": CONTROL_FIELD_MAPPINGS,
    "value_transformations": VALUE_TRANSFORMATIONS,
    "source_units": SOURCE_UNITS,
    "parameter_sensor_names": PARAMETER_SENSOR_NAMES,
}
