"""Eybond Data Collector (devcode 2452).

Axpert-family PI18 inverter on the DessMonitor platform. Evidence for the
rating and setting titles below is the diagnostics download in
``docs/evidence/devcodes/analysis_2452.json`` (#53).

``queryDeviceLastData`` returns the inverter's nameplate ratings and its own
setpoints alongside the live readings. The ratings are facts about the hardware
and become diagnostic sensors; the setpoints are settings, five of which the
account already publishes as number and select entities, so they are declared
in ``SETTING_READINGS`` rather than mapped onto a sensor each. Without that the
support report counted all fourteen as readings that reach no entity and told
the owner readings were missing when none were.
"""

from __future__ import annotations

DEVICE_INFO = {
    "name": "Eybond Data Collector (devcode 2452)",
    "description": "Eybond data collector/gateway",
    "manufacturer": "Eybond",
    "known_inverters": ["Axpert (PI18 protocol, rebranded)"],
    "supported_features": [
        "real_time_monitoring",
        "energy_tracking",
        "battery_management",
        "solar_tracking",
        "parameter_control",
    ],
}

OUTPUT_PRIORITY_MAPPING: dict[str, str] = {
    "Solar-Utility-Battery": "Solar → Utility → Battery",
    "Solar-Battery-Utility": "Solar → Battery → Utility",
}

CHARGER_PRIORITY_MAPPING: dict[str, str] = {
    "Solar first": "PV First",
    "Solar and Utility": "PV Is At The Same Level As Utility",
    "Only solar": "Only PV",
}

OPERATING_MODE_MAPPING: dict[str, str] = {}

SENSOR_TITLE_MAPPINGS: dict[str, str] = {
    "AC Output Frequency": "Output Frequency",
    "AC output active power": "Output Active Power",
    "AC output apparent power": "Output Apparent Power",
    "AC output voltage": "Output Voltage",
    "Battery Capacity": "State of Charge",
    "Battery Discharging Current": "Battery Discharge Current",
    "Grid voltage": "Grid Voltage",
    "Output load percent": "Load Percent",
    "PV1 Input Power": "PV1 Charger Power",
    "PV1 Input voltage": "PV1 Voltage",
    "PV2 Input Power": "PV2 Charger Power",
    "Today generation": "Energy Today",
    "Total generation": "Energy Total",
    "Month generation": "Energy Month",
    "Year generation": "Energy Year",
    "Second AC output frequency": "Second Output Frequency",
    "Second AC output voltage": "Second Output Voltage",
    # Nameplate ratings. The collector labels each with a unit, so each is a
    # reading, and none of them is a control on this devcode.
    "AC output rating active power": "rated power",
    "AC output rating apparent power": "rated apparent power",
    "AC Output Rating Current": "rated current",
    "AC rated frequency": "rated frequency",
    "Battery Rating Voltage": "battery rated voltage",
    "Grid Rating Current": "grid rated current",
    # Summary endpoint (webQueryDeviceEs) returns energyToday/energyTotal
    # alongside the lastData-sourced Today/Total generation. Map them to
    # the same canonical names so the coordinator's summary-dedup logic
    # recognises them as duplicates and skips them.
    "energyToday": "Energy Today",
    "energyTotal": "Energy Total",
}


VALUE_TRANSFORMATIONS: dict = {}

# queryDeviceLastData reports Today/Month/Year generation in watt-hours while
# the sensor publishes kilowatt-hours. The collector says so itself - the
# committed download labels all three "Wh" - and the registry scales from that
# label, so this only states what the vendor showed in case a payload omits
# the unit. Total generation is already in kWh (it matches the parameters API
# and the summary endpoint) and is deliberately absent.
#
# This replaced a per-title conversion callback. That callback scaled whatever
# it was given, so it would have divided a collector already reporting kWh by
# a thousand, and it fixed this devcode alone while devcode 2449 had the same
# defect and no callback (#71).
SOURCE_UNITS: dict[str, str] = {
    "Energy Today": "Wh",
    "Energy Month": "Wh",
    "Energy Year": "Wh",
}

PARAMETER_SENSOR_NAMES: set[str] = set()

# Setpoints this collector returns among the telemetry. The first five are the
# values of controls the account publishes as number and select entities, so a
# sensor for them would be a second entity for one setting; the last three are
# settings the control template on the account in #53 does not advertise, and a
# setting is not a reading whichever way the vendor delivers it.
SETTING_READINGS: set[str] = {
    "AC Output Rating Voltage",
    "Back To Discharge Voltage",
    "Battery bulk voltage",
    "Battery float voltage",
    "Battery recharge voltage",
    "Battery under voltage",
    "Low DC cut off voltage on second output",
    "Setting discharge time on the 2nd output",
    "Scheduled time for 2nd AC output on",
    "Scheduled time for 2nd AC output off",
    "Whether the second route is enabled",
}

# Cloud control ids, not local Modbus write addresses. Each entry moves the
# field off the number platform, where a clock value cannot be represented: a
# number entity shows nothing at all for "00:00" or for a nineteen-character
# calendar string, which is what the reporter in #53 saw as four controls that
# stayed empty. The ids and the two value shapes are the account's own control
# readback in ``docs/evidence/devcodes/analysis_2452.json``: the four schedule
# boundaries read "00:00" and the clock reads "2026-11-04 21:29:38". The write
# format is the string the API returned, unchanged.
#
# All five entities read their values on the reporter's hardware, and one
# write has been attempted: Set Date Time, which the platform refused with
# ``ERR_FAIL(1C 5E 00 01 00 02 01 04)`` (#53). The rejection is the platform's
# and is reported as it came; nothing here retries it or rewrites the value.
# What it does not say is whether the format is wrong or the inverter refused
# the command, and no second account has written one of these fields. A write
# that is accepted on another devcode's clock field, or one accepted here
# after a different format, is what would tell the two apart.
TEMPORAL_CONTROLS: dict[str, str] = {
    "cts_start_time_for_enable_ac_charger_working": "time",
    "cts_endin_time_for_enable_ac_charger_working": "time",
    "cts_scheduled_time_for_ac_output_on": "time",
    "cts_scheduled_time_for_ac_output_off": "time",
    "cts_set_date_time": "text",
}

# Which local P17 option each cloud option code means.
#
# The committed download offers Output source priority as 0 and 1, labelled
# "Solar-Utility-Battery" and "Solar-Battery-Utility", which are POP0 and POP1
# in the P17 command table under the spelling this integration gives them
# ("Solar - Utility - Battery"). The platform's code is the command's code.
#
# Charger source priority needs no entry: the same download labels its codes
# "Solar first", "Solar and Utility" and "Only solar", which are the command's
# own labels, so the two vocabularies pair on the words alone.
#
# Solar supply priority is offered as 0 "Battery-Load-Utility" and 1
# "Load-Battery-Utility", which are PSP0 and PSP1.
LOCAL_CONTROL_OPTION_VALUES: dict[str, dict[str, str]] = {
    "bse_output_source_priority": {"0": "0", "1": "1"},
    "cts_power_priority": {"0": "0", "1": "1"},
}

# "Solar Supply Priority" on the platform is the inverter's "Solar Power
# Priority". A download with both sides answering read "Load-Battery-Utility"
# on the platform while the inverter reported 1 (#121).
LOCAL_CONTROL_SETTINGS: dict[str, str] = {
    "cts_power_priority": "solar_power_priority",
}

# This devcode's control template has been read against the committed
# evidence, so its controls are registered enabled rather than left for the
# owner to find (#90).
#
# The committed template is 41 owner settings: battery voltages and
# currents, both priorities, the RGB LED, and the AC charger and output
# schedules.
#
# The fields below are registered disabled instead. Each is destructive,
# irreversible or a grid-compliance setting, and none is something to change
# by accident; an owner who wants one enables it once.
CONTROLS_REVIEWED = True

PROTECTED_CONTROLS: frozenset[str] = frozenset(
    {
        # Restore To The Default
        "sys_set_default",
        # Reset PV energy storaget, which clears a lifetime counter
        "cts_reset_pv_energy_storage",
    }
)


DEVCODE_CONFIG = {
    "device_info": DEVICE_INFO,
    "output_priority_mapping": OUTPUT_PRIORITY_MAPPING,
    "charger_priority_mapping": CHARGER_PRIORITY_MAPPING,
    "operating_mode_mapping": OPERATING_MODE_MAPPING,
    "sensor_title_mappings": SENSOR_TITLE_MAPPINGS,
    "value_transformations": VALUE_TRANSFORMATIONS,
    "source_units": SOURCE_UNITS,
    "parameter_sensor_names": PARAMETER_SENSOR_NAMES,
    "setting_readings": SETTING_READINGS,
    "temporal_controls": TEMPORAL_CONTROLS,
    "local_control_settings": LOCAL_CONTROL_SETTINGS,
    "local_control_option_values": LOCAL_CONTROL_OPTION_VALUES,
    "controls_reviewed": CONTROLS_REVIEWED,
    "protected_controls": PROTECTED_CONTROLS,
}
