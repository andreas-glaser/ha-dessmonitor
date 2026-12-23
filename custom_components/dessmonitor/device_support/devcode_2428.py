"""Eybond Data Collector (devcode 2428).

PI30-family hybrid inverter. The evidence for the local-control pairings below
is ``docs/evidence/devcodes/analysis_2428.json``, the reporter's own
diagnostics download on 3.2.0-rc.2 with local control enabled and the cloud
answering (#99).

``Model`` is reported and deliberately not mapped. It carries the running
state - "Battery Mode", "Line Mode" - and so does ``Operating mode``, which
this collector sends in the same payload as "Battery" or "Line" and which
resolves to the canonical reading on its own. Routing ``Model`` there as well
would give one key two readings, so one of the two is dropped in silence and
whichever wins decides the state every installation of this devcode publishes
(#116). Devcode 6400 maps it because that collector sends no ``Operating
mode`` title at all. The title carries no unit, so it holds no support card
open and costs an owner nothing where it is.
"""

from __future__ import annotations

DEVICE_INFO = {
    "name": "Eybond Data Collector (devcode 2428)",
    "description": "Eybond data collector/gateway",
    "manufacturer": "Eybond",
    "known_inverters": ["Hybrid inverter"],
    "supported_features": [
        "real_time_monitoring",
        "battery_management",
        "solar_tracking",
        "parameter_control",
    ],
}

OUTPUT_PRIORITY_MAPPING: dict[str, str] = {}

CHARGER_PRIORITY_MAPPING: dict[str, str] = {}

OPERATING_MODE_MAPPING: dict[str, str] = {}

SENSOR_TITLE_MAPPINGS: dict[str, str] = {
    "AC output active power": "Output Active Power",
    "AC output frequency": "Output Frequency",
    "AC output voltage": "Output Voltage",
    "Battery capacity": "State of Charge",
    "Battery charging current": "Battery Charging Current",
    "Battery discharge current": "Battery Discharge Current",
    "Battery voltage": "Battery Voltage",
    "Grid voltage": "Grid Voltage",
    "Output load percent": "Load Percent",
    "PV Charging power": "PV Charge Power",
    "PV Input current for battery": "PV Charging Current",
    "PV Input voltage": "PV Voltage",
}

VALUE_TRANSFORMATIONS: dict = {}

PARAMETER_SENSOR_NAMES: set[str] = set()

# Which local setting each cloud control writes, where the two names are not
# spelled alike. The hybrid coordinator pairs the rest itself: this devcode's
# "Battery Type" and "AC Input Range" normalise to the inverter's own names
# and need no entry.
#
# Every pair below is taken from the committed download, where the cloud
# control and the inverter's own rating reply carry the same value at the same
# moment:
#
#   bse_output_source_priority  "Utility first"  POP  output_source_priority 0
#   grd_output_frequency        50.0             F    output_frequency       50
#   bat_ac_charging_current     60.0             MUCHGC max_ac_charging_current 060
#   bat_charging_bulk_voltage   13.80            PCVV battery_bulk_voltage   13.8
#   bat_charging_float_voltage  13.50            PBFT battery_float_voltage  13.5
#
# Without these, every write on this devcode took the cloud path, which is the
# path a local link exists to survive: the reporter in #99 had eleven settings
# reading back off the inverter and could not write one while the platform was
# refusing requests.
#
# Four of the five names differ only in punctuation or word order, and the
# pairing report still named no candidate for three of them, because a
# selection or a quantity offered as a list is not paired by its figure there.
# The figures are what this declaration rests on, so they are written out
# above and asserted against the download in tests/test_devcode_2428.py.
#
# ``bat_max_charging_current`` is read and not written: the local setting has
# no established command. A probe on this devcode carried "080" in the rating
# reply (#111) against the 80.0 the platform shows here (#123).
#
# ``charger_source_priority`` and ``battery_recharge_voltage`` are absent
# because none of the ten fields in this template is either of them. They are
# in LOCAL_ONLY_SETTINGS instead.
LOCAL_CONTROL_SETTINGS: dict[str, str] = {
    "bse_output_source_priority": "output_source_priority",
    "grd_output_frequency": "output_frequency",
    "bat_ac_charging_current": "max_ac_charging_current",
    "bat_max_charging_current": "max_charging_current",
    "bat_charging_bulk_voltage": "battery_bulk_voltage",
    "bat_charging_float_voltage": "battery_float_voltage",
}

# Which local PI30 option each of this platform's option codes means, for the
# one control whose options are a selection rather than a quantity.
#
# The codes are the two ASCII digits of the inverter's own PI30 parameter read
# as a big-endian 16-bit integer, the rule devcode 2449 documents: "00" is
# 0x3030 = 12336, "01" is 12337, "02" is 12338. Two of the three are anchored
# by their labels in this download rather than by the rule - 12336 is spelled
# "Utility first" against POP00's "Utility first", and 12337 "Solar first"
# against POP01's "Solar first" - and the download was taken with the control
# reading "Utility first" while the inverter reported 0.
#
# 12338 is the one the labels do not settle: the platform spells it "SBU
# first" and the command "Solar -> Battery -> Utility", which is the same
# order in two vocabularies. It is declared because the other two anchor the
# sequence and the rule decodes all three, and the cost of being wrong is
# bounded - the inverter refuses a value its own list does not offer, and a
# local write is reported only once the inverter has read the new value back.
#
# The other four controls need no vocabulary. A quantity offered as a list is
# paired on its figure, which is how MUCHGC's "060" meets the platform's
# "60.0", and the two voltages are figures in both vocabularies. Where the
# platform offers a current the local command does not - 015, 025, 090 and
# above here - no local value is produced and that write takes the cloud path
# it always took.
LOCAL_CONTROL_OPTION_VALUES: dict[str, dict[str, str]] = {
    "bse_output_source_priority": {"12336": "0", "12337": "1", "12338": "2"},
}

# Settings the inverter reports and accepts that the platform offers no
# control for, so a hybrid entry publishes them from the inverter (#105).
LOCAL_ONLY_SETTINGS = ("charger_source_priority", "battery_recharge_voltage")


DEVCODE_CONFIG = {
    "device_info": DEVICE_INFO,
    "output_priority_mapping": OUTPUT_PRIORITY_MAPPING,
    "charger_priority_mapping": CHARGER_PRIORITY_MAPPING,
    "operating_mode_mapping": OPERATING_MODE_MAPPING,
    "sensor_title_mappings": SENSOR_TITLE_MAPPINGS,
    "value_transformations": VALUE_TRANSFORMATIONS,
    "parameter_sensor_names": PARAMETER_SENSOR_NAMES,
    "local_control_settings": LOCAL_CONTROL_SETTINGS,
    "local_only_settings": LOCAL_ONLY_SETTINGS,
    "local_control_option_values": LOCAL_CONTROL_OPTION_VALUES,
}
