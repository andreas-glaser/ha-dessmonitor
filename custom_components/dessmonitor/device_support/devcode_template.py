"""Device support template for Eybond devcode XXXX.

COPY THIS FILE TO CREATE SUPPORT FOR A NEW DEVCODE:
1. Copy this file to devcode_XXXX.py (replace XXXX with your devcode number)
2. Update all the mappings below with values specific to your data collector
3. Add the import in device_registry.py
4. Test with your collector and submit a PR!

This file contains all collector-specific mappings and configurations for devcode XXXX.
The devcode represents the data collector/gateway device, not the inverter itself.
Replace XXXX with your actual devcode throughout this file.
"""

from __future__ import annotations

# Device Information
# Update this with information about your specific data collector model
DEVICE_INFO = {
    "name": "Your Data Collector Model (devcode XXXX)",
    "description": "Description of your data collector/gateway device",
    "manufacturer": "Eybond",  # the collector maker, not the monitoring portal
    "known_inverters": [
        # Optional: list confirmed inverter models this devcode has been tested with
        # "Example Inverter Model 1",
        # "Example Inverter Model 2",
    ],
    "supported_features": [
        # List features your device supports - common options:
        "real_time_monitoring",
        "energy_tracking",
        "battery_management",
        "solar_tracking",
        "parameter_control",
        # Add any collector-specific features
    ],
}

# Output Priority Mappings
# Map the actual API values your data collector returns to user-friendly descriptions
# To find these: check your collector's API response for "Output priority" sensor
OUTPUT_PRIORITY_MAPPING: dict = {
    # Example mappings - replace with your device's actual values:
    # "API_VALUE": "User Friendly Description",
    # "0": "Utility First",
    # "1": "Solar First",
    # "2": "Solar → Battery → Utility",
}

# Charger Priority Mappings
# Map the actual API values your data collector returns to user-friendly descriptions
# To find these: check your collector's API response for "Charger Source Priority" sensor
CHARGER_PRIORITY_MAPPING: dict = {
    # Example mappings - replace with your device's actual values:
    # "API_VALUE": "User Friendly Description",
    # "Utility First": "Grid charging priority",
    # "PV First": "Solar charging priority",
}

# Operating Mode Mappings
# Map the actual API values your data collector returns to user-friendly descriptions
# To find these: check your collector's API response for "Operating mode" sensor
OPERATING_MODE_MAPPING: dict = {
    # Example mappings - replace with your device's actual values:
    # "API_VALUE": "User Friendly Description",
    # "Power On": "Starting up",
    # "Standby": "Standby mode",
    # "Line": "Grid Mode",
    # "Mains Mode": "Grid Mode",  # Example: normalize synonyms to avoid enum errors
    # "Battery": "Battery mode",
}

# Sensor Title Mappings
# Map API sensor titles to cleaner, standardized display names
# This is useful for fixing typos or making names more consistent
SENSOR_TITLE_MAPPINGS: dict = {
    # Example mappings - add any sensors that need better names:
    # "API Sensor Name": "Better Display Name",
    # "INV Module Termperature": "Inverter Temperature",  # Fix typo
    # "energyToday": "Daily Energy",  # More readable
}

# Sensor Display Names
# Give one canonical sensor key a different *display name* on this devcode.
# Unlike a title mapping, this changes nothing but the name: the key, the
# unique id, the entity id and the history stay as they are, so it is the
# only safe way to name a reading whose correct name is devcode-specific.
# Declare one only on a measurement committed under docs/evidence/, and
# never to relabel a shared key on another devcode's evidence: the key is
# right for every other devcode whose title resolves to it.
# Renaming an entity is still visible to every installation running this
# devcode, so it needs its own CHANGELOG entry and an upgrade note.
SENSOR_DISPLAY_NAMES: dict = {
    # "Charger Current": "PV Charger Current",  # measured PV-only here
}

# Control Field Mappings
# Map API control field names to cleaner display names. Use this only where the
# collector reports a setting under an internal identifier such as
# "bat_eq_time", or where its name is misspelled. Padding and doubled spaces are
# trimmed for every devcode, so they never need a mapping.
# Renaming a control changes its entity identity; the integration migrates the
# existing registry entry, so pick the final name rather than iterating.
CONTROL_FIELD_MAPPINGS: dict = {
    # "bat_eq_time": "Eq charging time",
}

# Sensor Value Transformations
# Define functions to transform sensor values if needed
# This is for more complex transformations than simple mappings
VALUE_TRANSFORMATIONS: dict = {
    # Example: Convert units or apply calculations
    # "sensor_name": lambda value: float(value) * 1000,  # Convert kW to W
    # "temperature_sensor": lambda value: float(value) * 9/5 + 32,  # C to F
}

# Parameter Sensor Names
# Some sensors are only available via the queryDeviceParsEs API endpoint
# ("parameters"), not in queryDeviceLastData ("sensors").  List their raw
# parameter *names* here so the coordinator fetches and merges them
# automatically.  Leave empty if all sensors come from the primary endpoint.
PARAMETER_SENSOR_NAMES: set[str] = set()
# Example:
# PARAMETER_SENSOR_NAMES: set[str] = {"Battery percentage"}

# Temporal Controls
# Cloud control ids whose value is a clock rather than a number. A number
# entity cannot carry "16:32": with no API range hint Home Assistant would
# publish it 0-100 and a write would send "50" into a schedule field, so an
# unlisted field of this shape is not published at all. List one here only with
# a read of it in the committed analysis, and "text" only with a confirmed
# write, since a calendar string in the wrong format sets the inverter clock
# rather than being rejected. See docs/ADDING_DEVCODES.md section 4.6.
TEMPORAL_CONTROLS: dict[str, str] = {
    # "bat_eybond_read_61": "time",   # HH:MM schedule boundary
    # "sys_eybond_read_95": "text",   # YYYY-MM-DD HH:MM:SS inverter clock
}

# Export all mappings in standardized structure
# DO NOT MODIFY THIS PART - just update the mappings above
DEVCODE_CONFIG = {
    "device_info": DEVICE_INFO,
    "output_priority_mapping": OUTPUT_PRIORITY_MAPPING,
    "charger_priority_mapping": CHARGER_PRIORITY_MAPPING,
    "operating_mode_mapping": OPERATING_MODE_MAPPING,
    "sensor_title_mappings": SENSOR_TITLE_MAPPINGS,
    "sensor_display_names": SENSOR_DISPLAY_NAMES,
    "control_field_mappings": CONTROL_FIELD_MAPPINGS,
    "temporal_controls": TEMPORAL_CONTROLS,
    "value_transformations": VALUE_TRANSFORMATIONS,
    "parameter_sensor_names": PARAMETER_SENSOR_NAMES,
}
