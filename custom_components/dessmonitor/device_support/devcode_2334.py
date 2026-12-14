"""Eybond Data Collector (devcode 2334).

PI30-family hybrid inverter. The evidence for the local-control pairings below
is ``docs/evidence/devcodes/analysis_2334.json``, the reporter's own
diagnostics download on 3.2.0-rc.4 with local control enabled, the local link
preferred and the cloud still answering (#114). That report is version 7, so
its ``local_control`` section sits inside the device record and is covered by
the record's own checksum - the pairing figures asserted in
``tests/test_devcode_2334.py`` are signed, which the same evidence for devcode
2428 is not.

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
    "name": "Eybond Data Collector (devcode 2334)",
    "description": "Eybond data collector/gateway",
    "manufacturer": "Eybond",
    # One devcode, more than one machine. The 3.5 kW unit is @banyaigabor-web's
    # in #114, which is the account the local-control pairings below were read
    # from and verified on.
    "known_inverters": [
        "EASUN 6.2KW Hybrid Solar Inverter",
        "EASUN 3.5KW 24V Hybrid Solar Inverter",
    ],
    "supported_features": [
        "real_time_monitoring",
        "energy_tracking",
        "battery_management",
        "solar_tracking",
        "parameter_control",
    ],
}

OUTPUT_PRIORITY_MAPPING: dict[str, str] = {
    "Utility first": "Utility First",
    "Solar first": "Solar First",
    "SBU first": "Solar → Battery → Utility",
}

CHARGER_PRIORITY_MAPPING: dict[str, str] = {}

OPERATING_MODE_MAPPING: dict[str, str] = {
    "Line Mode": "Grid Mode",
    "Mains Mode": "Grid Mode",
    "Battery Mode": "Battery Mode",
    "Standby": "Standby",
    "Fault": "Fault",
}

SENSOR_TITLE_MAPPINGS: dict[str, str] = {
    "AC output active power": "Output Active Power",
    "AC output frequency": "Output Frequency",
    "AC output voltage": "Output Voltage",
    "Battery capacity": "State of Charge",
    "Battery charging current": "Battery Charging Current",
    "Battery discharge current": "Battery Discharge Current",
    "Battery voltage": "Battery Voltage",
    "Grid frequency": "Grid Frequency",
    "Grid voltage": "Grid Voltage",
    "Output load percent": "Load Percent",
    "PV Charging power": "PV1 Charger Power",
    "PV Input current for battery": "PV1 Charger Current",
    "PV Input voltage": "PV1 Voltage",
    "PV2 Charging power": "PV2 Charger Power",
    "PV2 Input current": "PV2 Charger Current",
    "PV2 Input voltage": "PV2 Voltage",
}

VALUE_TRANSFORMATIONS: dict = {}

# Which local setting each cloud control writes, where the two names are not
# spelled alike. The hybrid coordinator pairs the rest itself: this devcode's
# "Battery Type", "AC Input Range" and "Battery Cut-off Voltage" normalise to
# the inverter's own names and need no entry.
#
# Every pair below is taken from the committed download, where the cloud
# control and the inverter's own rating reply carry the same value at the same
# moment:
#
#   bse_output_source_priority  "Utility first"  POP    output_source_priority   0
#   grd_output_frequency        50.0             F      output_frequency         50
#   bat_ac_charging_current     30.0             MUCHGC max_ac_charging_current   030
#   bat_charging_bulk_voltage   28.80            PCVV   battery_bulk_voltage      28.8
#   bat_charging_float_voltage  28.60            PBFT   battery_float_voltage     28.6
#
# Without these, every write on this devcode took the cloud path, which is the
# path a local link exists to survive: the reporter in #114 watched
# ``queryDeviceLastData`` refuse for about 25 hours on 12 December 2026 with
# ten settings reading back off the inverter and no write able to reach one.
#
# ``bat_max_charging_current`` - the total charging current, 50.0 A here - is
# deliberately absent. The PI30 command for it is ``MNCHGC`` and this
# inverter's rating reply does not carry it: ``local_control.reported`` has no
# total charging current at all, so there is no local setting to name. The
# same is true of ``charger_source_priority``, which the inverter reports as
# 2 under ``PCP`` while this account's control template has no charger
# priority among its nine fields - the devcode 2428 case again.
#
# ``bat_battery_type`` is paired by name and is deliberately left to the
# label match rather than declared. A declaration replaces label matching
# outright, so declaring this control's vocabulary would withdraw the two
# options that already translate - the platform's "AGM" and "USER" against the
# command's "AGM" and "User" - to gain the one that does not, "FLD" against
# "Flooded". Nobody has asked to write a battery type over the local link, and
# the two anchored labels are worth more than the third inferred one.
LOCAL_CONTROL_SETTINGS: dict[str, str] = {
    "bse_output_source_priority": "output_source_priority",
    "grd_output_frequency": "output_frequency",
    "bat_ac_charging_current": "max_ac_charging_current",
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
# reading "Utility first" while the inverter reported 0. 12338 is "SBU first"
# against "Solar -> Battery -> Utility", which is the same order in two
# vocabularies.
#
# This table stays in the profile rather than in a table shared with the three
# other devcodes on the same control vocabulary, because the vocabulary is not
# the codes: devcode 2452 publishes ``bse_output_source_priority`` too and
# offers it as 0 and 1, not as 12336 and 12337. A shared table would have been
# wrong for it.
#
# The other four controls need no vocabulary. A quantity offered as a list is
# paired on its figure, which is how MUCHGC's "030" meets the platform's
# "30.0" and F's "50" meets "50.0". Where the platform offers a current the
# local command does not - 015, 025 and 090 upwards here, against the
# inverter's own ``QMUCHGCR`` list of 002 to 080 - no local value is produced
# and that write takes the cloud path it always took.
LOCAL_CONTROL_OPTION_VALUES: dict[str, dict[str, str]] = {
    "bse_output_source_priority": {"12336": "0", "12337": "1", "12338": "2"},
}


DEVCODE_CONFIG = {
    "device_info": DEVICE_INFO,
    "output_priority_mapping": OUTPUT_PRIORITY_MAPPING,
    "charger_priority_mapping": CHARGER_PRIORITY_MAPPING,
    "operating_mode_mapping": OPERATING_MODE_MAPPING,
    "sensor_title_mappings": SENSOR_TITLE_MAPPINGS,
    "value_transformations": VALUE_TRANSFORMATIONS,
    "local_control_settings": LOCAL_CONTROL_SETTINGS,
    "local_control_option_values": LOCAL_CONTROL_OPTION_VALUES,
}
