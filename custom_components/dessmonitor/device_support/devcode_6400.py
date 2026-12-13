"""Eybond Data Collector (devcode 6400).

A 12 kW off-grid PIP MAX with two AC outputs, on the DessMonitor platform.
Evidence for every mapping below is
``docs/evidence/devcodes/analysis_6400.json``, the reporter's own diagnostics
download on 3.1.0 (#115). The download reports the inverter's own state as
``Machine Type: Off Grid`` and its second output as live, which is what the
AC1/AC2 split and the four grid counters are about.

``queryDeviceLastData`` returns the nameplate ratings and the inverter's own
setpoints alongside the live readings. The ratings are facts about the
hardware and become diagnostic sensors; the setpoints are the values of
controls this account already publishes, so they are declared in
``SETTING_READINGS`` rather than mapped onto a sensor each. Without that the
support report counts them as readings that reach no entity and tells the
owner readings are missing when none are.
"""

from __future__ import annotations

DEVICE_INFO = {
    "name": "Eybond Data Collector (devcode 6400)",
    "description": "Eybond data collector/gateway",
    "manufacturer": "Eybond",
    "known_inverters": ["PIP 12KW MAX (220-240 V, off-grid)"],
    "supported_features": [
        "real_time_monitoring",
        "energy_tracking",
        "battery_management",
        "solar_tracking",
        "parameter_control",
    ],
}

# Both priorities are reported among the telemetry and both are controls, and
# the control labels in the committed template are the same strings, so these
# only give them the project's spelling. The strings and their translations
# are devcode 2451's, which sends exactly these words: one vendor vocabulary
# resolving to two sets of state values across two devcodes of one family
# would be a defect of its own.
OUTPUT_PRIORITY_MAPPING: dict[str, str] = {
    "Utility Solar Bat": "Utility → Solar → Battery",
    "Solar Utility Bat": "Solar → Utility → Battery",
    "Solar Bat Utility": "Solar → Battery → Utility",
}

CHARGER_PRIORITY_MAPPING: dict[str, str] = {
    "Solar First": "PV First",
    "Solar + Utility": "PV Is At The Same Level As Utility",
    "Only Solar Charging Permitted": "Only PV",
}

# The collector reports the running state under the title "Model", whose value
# on the committed download is "Battery Mode".
OPERATING_MODE_MAPPING: dict[str, str] = {
    "Battery Mode": "Battery Mode",
    "Line Mode": "Grid Mode",
    "Mains Mode": "Grid Mode",
    "Standby": "Standby",
    "Fault": "Fault",
}

SENSOR_TITLE_MAPPINGS: dict[str, str] = {
    # Live readings. The two arrays are reported as voltage, current and
    # charging power each; the first AC output carries the apparent power and
    # the active power is reported once for the machine.
    "PV1 Input Voltage": "PV1 Voltage",
    # Devcode 2451 sends these two titles and publishes them as charger
    # currents, because on a PIP machine the array feeds the battery through
    # the MPPT: the same title must not mean two things across one family.
    "PV1 Input Current": "PV1 Charger Current",
    "PV1 Charging Power": "PV1 Charger Power",
    "PV2 Input voltage": "PV2 Voltage",
    "PV2 Input current": "PV2 Charger Current",
    "PV2 Charging power": "PV2 Charger Power",
    "Battery Capacity": "State of Charge",
    "Battery discharge power": "Battery Discharge Power",
    "AC1 Output Voltage": "Output Voltage",
    "AC1 Output Frequency": "Output Frequency",
    "AC1 Output Apparent Power": "Output Apparent Power",
    "AC Output Active Power": "Output Active Power",
    "AC2 Output Voltage": "Second Output Voltage",
    "AC2 Output Frequency": "Second Output Frequency",
    "Output Load Percent": "Load Percent",
    "Output Source Priority": "Output priority",
    "Model": "Operating mode",
    # Both of these are labelled "energy" by the vendor and given in watts, so
    # both are powers: the instantaneous import and the instantaneous export.
    # The lifetime counters they feed are the "Total grid energy" and "Total
    # feed-grid energy" pair below.
    "Grid energy": "Grid Power",
    "Feed-grid energy": "Grid Feed-in Power",
    # Nameplate ratings. The collector labels each with a unit, so each is a
    # reading, and none of them is a control on this devcode.
    "Grid Rating Voltage": "grid rated voltage",
    "Grid Rating Current": "grid rated current",
    "Battery Rating Voltage": "battery rated voltage",
    "AC Output Rating Current": "rated current",
    "AC Output Rating Frequency": "rated frequency",
    "AC Output Rating Apparent Power": "rated apparent power",
    "AC Output Rating Active Power": "rated power",
    # Counters. This collector reports a day, a month, a year and a lifetime
    # figure for each of PV generation, load consumption, battery charge,
    # battery discharge, grid import and grid export - twenty-four counters,
    # every one of them in watt-hours.
    "Today generation": "Energy Today",
    "Month generation": "Energy Month",
    "Annual electricity generation": "Energy Year",
    "Total generation": "Energy Total",
    "Output load energy of day": "Daily Load Energy",
    "Monthly electricity consumption of the load": "Monthly Load Energy",
    "Annual electricity consumption by load": "Yearly Load Energy",
    "Total output load energy": "Accumulated Load Power",
    "Charging energy of day": "Battery Energy Today (Charge)",
    "Monthly battery charge": "Battery Energy Month (Charge)",
    "Annual battery charge": "Battery Energy Year (Charge)",
    "Total charging energy": "accumulated charger power",
    "Discharging energy of day": "Battery Energy Today (Discharge)",
    "Monthly battery discharge": "Battery Energy Month (Discharge)",
    "Annual discharge of the battery": "Battery Energy Year (Discharge)",
    "Total discharging energy": "accumulated discharger power",
    "Grid energy of day": "Grid Energy Today (Import)",
    "Power grid buys electricity every month": "Grid Energy Month (Import)",
    "Grid buys electricity annually": "Grid Energy Year (Import)",
    "Total grid energy": "accumulated buy power",
    "Feed-grid energy of day": "Grid Energy Today (Export)",
    "Power grid sells electricity monthly": "Grid Energy Month (Export)",
    "Grid sells electricity annually": "Grid Energy Year (Export)",
    "Total feed-grid energy": "Accumulated Sell Power",
    # Summary endpoint (webQueryDeviceEs) returns energyToday/energyTotal
    # alongside the lastData-sourced Today/Total generation. Map them to the
    # same canonical names so the coordinator's summary-dedup logic
    # recognises them as duplicates and skips them.
    "energyToday": "Energy Today",
    "energyTotal": "Energy Total",
}

VALUE_TRANSFORMATIONS: dict = {}

# Every counter this collector sends is in watt-hours and every sensor
# publishes kilowatt-hours. The collector says so itself - the committed
# download labels all twenty-four "Wh" - and the registry scales from that
# label, so this only states what the vendor showed in case a payload omits
# the unit.
#
# ``Energy Total`` is in the list because this collector really does report
# the lifetime figure in watt-hours: 610900 Wh against the summary endpoint's
# 610.9 kWh in the same download. Devcode 2452 reports its own in kWh and
# leaves it out, which is why this is declared per devcode rather than
# inferred from the name.
SOURCE_UNITS: dict[str, str] = {
    "Energy Today": "Wh",
    "Energy Month": "Wh",
    "Energy Year": "Wh",
    "Energy Total": "Wh",
    "Daily Load Energy": "Wh",
    "Monthly Load Energy": "Wh",
    "Yearly Load Energy": "Wh",
    "Accumulated Load Power": "Wh",
    "Battery Energy Today (Charge)": "Wh",
    "Battery Energy Month (Charge)": "Wh",
    "Battery Energy Year (Charge)": "Wh",
    "accumulated charger power": "Wh",
    "Battery Energy Today (Discharge)": "Wh",
    "Battery Energy Month (Discharge)": "Wh",
    "Battery Energy Year (Discharge)": "Wh",
    "accumulated discharger power": "Wh",
    "Grid Energy Today (Import)": "Wh",
    "Grid Energy Month (Import)": "Wh",
    "Grid Energy Year (Import)": "Wh",
    "accumulated buy power": "Wh",
    "Grid Energy Today (Export)": "Wh",
    "Grid Energy Month (Export)": "Wh",
    "Grid Energy Year (Export)": "Wh",
    "Accumulated Sell Power": "Wh",
}

PARAMETER_SENSOR_NAMES: set[str] = set()

# Setpoints this collector returns among the telemetry. Each is the value of
# a control the account publishes, named in the committed template as the
# comment beside it says, so a sensor for one would be a second entity for a
# single setting. A setting is not a reading whichever way the vendor
# delivers it.
SETTING_READINGS: set[str] = {
    "AC Input Range",  # bse_ac_input_range
    # Tracks the writable Output Voltage control (gd_bse_input_voltage), as on
    # devcodes 2451 and 2452, rather than describing the hardware: both read
    # 230.0 in this download.
    "AC Output Rating Voltage",
    "Battery Bulk Voltage",  # bat_charging_bulk_voltage
    "Battery Float Voltage",  # bat_charging_float_voltage
    "Battery Re-Charge Voltage",  # bat_battery_charging_voltage
    "Battery Re-Discharge Voltage",  # bat_battery_dischargevoltage
    "Battery Type",  # bat_battery_type
    "Max AC Charging Current",  # bat_ac_charging_current
    "Max Charging Current",  # bat_max_charging_current
}

# Readings this collector sends that reach no entity on purpose. None of them
# carries a unit, so none counts as a missing measurement, and each would
# need a canonical key of its own to publish:
#
#   Machine Type                   "Off Grid", a fact about the hardware
#   AC2 Output Status              "On", the second output's own switch
#   Parallel Max Num               "12", how many units may be stacked
#   Main CPU Firmware Version      "00015.15"
#   Secondary CPU Firmware Version "00077.11"
#
# They are listed here rather than left unexplained so the next reader knows
# they were seen. ``Software version`` is the nearest existing key and there
# are two firmware strings, so neither can have it without the other losing
# out; the two zero-padded figures also stop being versions the moment
# anything reads them as numbers.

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
}
