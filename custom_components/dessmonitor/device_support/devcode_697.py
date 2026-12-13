"""Eybond Data Collector (devcode 697).

A PV1800-family off-grid inverter reported on the ShineMonitor platform.
Evidence is the diagnostics download in
``docs/evidence/devcodes/analysis_697.json``, taken on an MD PV18-5048 VHM
(5000 W / 48 V, sold as CYMPOWER) with two Pylontech US3000C batteries and no
grid connection (#79).

Eighteen of the twenty-one readings already resolved without a profile, which
is why this one is short: the collector uses the ShineMonitor spellings that
``SENSOR_TYPES`` already names, ``PLoad``, ``PGrid``, ``PInverter``,
``Batt Current`` and the ``Accumulated ...`` counters among them. Three
reached no entity and are what this profile adds.

``Charger Current`` and ``Charger Power`` are measured on the battery side,
not the array: the download has 49.0 V battery voltage against 2.2 A and
108 W, and 49.0 x 2.2 = 107.8. The collector does not say which source is
charging, and this inverter can charge from either, so the two keep the
vendor's own names rather than being mapped onto the PV or AC charging keys -
the reporter's unit was off-grid when the download was taken, which says
nothing about the field.

Two windows on the reporter's unit now say they are PV-only (#103).

On 2026-11-14 the generator ran on the AC input from 20:26 to 20:36: work
state Grid-Tie, Grid Voltage 225-232 V, PGrid -1408 to -1802 W and Batt
Current -17/-18 A, so the battery was charging from the generator at night -
and Charger Current and Charger Power stayed at 0.0 A and 0 W throughout.

On 2026-12-07, in daylight, the generator carried the load instead:

    time   state     PGrid  PLoad  PInverter  Batt A  Charger A  Charger W
    10:54  OffGrid      0    830    828        -12      30.7      1572
    10:59  Grid-Tie  -813    814      0        -30      29.7      1543
    11:04  Grid-Tie  -820    819      0        -30      30.0      1563
    11:09  Grid-Tie  -798    794      0        -26      26.7      1380
    11:14  Grid-Tie  -836    838      0         -5       5.5       283
    11:18  OffGrid      0    809    806        -13      30.9      1592

PGrid is about -PLoad with the inverter in bypass, and the battery charged
from the array: charger current tracks the battery's own current while the
inverter is not drawing on the same bus, and runs continuously across both
boundaries into the OffGrid samples either side.

Between them those two rule out the reading that was keeping the vendor's
names: this firmware does fill the two fields while in Grid-Tie, so their
staying at zero on 2026-11-14 was about the *source* and not about the work
state. What is not separable from outside is a PV-only measurement from a
total-charge measurement this firmware leaves unfilled while charging from
AC, and both make PV-only the more useful label.

They are therefore published as ``PV Charger Current`` and
``PV Charger Power`` on this devcode, through ``sensor_display_names``. That
declaration is a display name and nothing else: the canonical keys, the
unique ids and the entity ids are untouched, so an installation already
running devcode 697 keeps its history and its automations and sees the two
sensors relabelled (#106). The keys stay shared - devcode 2500 sends both
titles too, with no such measurement behind it, and keeps the vendor's
names, because no devcode may be relabelled on another's evidence.

A night generator run on this unit is still the cleanest possible third
window, and would measure AC charging directly rather than by elimination.
It is no longer needed to decide the name.

``Batt Current`` is signed on this devcode, negative while charging. It
reaches its sensor as the vendor sends it and no transformation touches it.

Left as it is on purpose:

- ``work state`` reads ``OffGrid`` and reaches the Operating Mode sensor
  through its own canonical key. Mapping the title onto ``Operating mode``, as
  devcode 6422 does, would normalise the label but also change the entity's
  unique id on every installation already running this devcode, so it is not
  done here.
- ``outpower``, ``energyToday`` and ``energyTotal`` come from the plant-summary
  endpoint and all three read 0.0000 on this account while the inverter
  reports 217 W through the inverter and 3920 kWh accumulated from the array.
  That is the defect tracked in #75, which is about whether a summary field the
  vendor leaves unfilled should publish an entity at all, and it is not decided
  per devcode.
- ``id`` and ``Timestamp`` are the record's own identity, and the integration
  already treats them as attributes rather than readings.

The account advertises twenty-four control fields, none of which the telemetry
repeats as a reading, so this profile declares no settings. The charger-source
priority control carries the vendor's ``Soalr first`` misspelling in its option
list; it is the platform's own label and no reading resolves against it.
"""

from __future__ import annotations

DEVICE_INFO = {
    "name": "Eybond Data Collector (devcode 697)",
    "description": (
        "Data collector/gateway for PV1800-family off-grid inverters, "
        "reported through ShineMonitor"
    ),
    "manufacturer": "Eybond",
    "known_inverters": ["PV1800 MD PV18-5048 VHM 5 kW 48 V (CYMPOWER)"],
    "supported_features": [
        "real_time_monitoring",
        "energy_tracking",
        "battery_management",
        "solar_tracking",
        "parameter_control",
    ],
}

# No reading in the download carries an output or charger priority, so there is
# nothing for a value mapping to act on. The control template's own enums reach
# the select entities unchanged.
OUTPUT_PRIORITY_MAPPING: dict[str, str] = {}

CHARGER_PRIORITY_MAPPING: dict[str, str] = {}

# "OffGrid" is the only value the download observed, and the operating-mode
# enum already offers it. A mapping here would widen the enum for every
# devcode without changing what this one publishes, because the value mapping
# is applied to the "Operating mode" title and this collector sends
# "work state".
OPERATING_MODE_MAPPING: dict[str, str] = {}

SENSOR_TITLE_MAPPINGS: dict[str, str] = {
    # Lifetime yield from the array, 3920 kWh in the download. It is the
    # counter the owner wants on the energy dashboard, and it is not the
    # summary endpoint's energyTotal, which this account leaves at 0.0000.
    "Accumulated PV Power": "PV Cumulative Power Generation",
}

CONTROL_FIELD_MAPPINGS: dict[str, str] = {}

TEMPORAL_CONTROLS: dict[str, str] = {}

VALUE_TRANSFORMATIONS: dict = {}

PARAMETER_SENSOR_NAMES: set[str] = set()

SETTING_READINGS: set[str] = set()

# This devcode's control template has been read against the committed
# evidence, so its controls are registered enabled rather than left for the
# owner to find (#90).
#
# The committed template is 24 fields, and unlike its siblings it mixes
# owner settings with the factory calibration coefficients. A coefficient
# does not change the inverter's behaviour, it changes what the inverter
# reports, so a nudged one falsifies every reading downstream of it with
# nothing to say so.
#
# The fields below are registered disabled instead. Each is destructive,
# irreversible or a grid-compliance setting, and none is something to change
# by accident; an owner who wants one enables it once.
CONTROLS_REVIEWED = True

PROTECTED_CONTROLS: frozenset[str] = frozenset(
    {
        "battery_voltage_calibration_coefficient",
        "buf_voltage_calibration_coefficient",
        "control_current_calibration_coefficient",
        "grid_current_calibration_coefficient",
        "grid_voltage_calibration_coefficient",
        "inverter_current_calibration_coefficient",
        "inverter_voltage_calibration_coefficient",
        "load_current_calibration_coefficient",
        # Offgrid Switch
        "shutdown",
        # Ongrid Switch
        "shutdown_work",
        # the grid compliance standard the unit was approved against
        "grid_protect_standard",
        # the inverter's own serial number
        "sn",
    }
)


# Measured on this hardware across the two windows above, and on this
# hardware only. The keys are shared with devcode 2500, which is why this is
# a name rather than a title mapping onto PV-specific keys: a mapping moves
# the entity, and 2500 has no measurement behind it either way.
SENSOR_DISPLAY_NAMES = {
    "Charger Current": "PV Charger Current",
    "Charger Power": "PV Charger Power",
}


DEVCODE_CONFIG = {
    "device_info": DEVICE_INFO,
    "sensor_display_names": SENSOR_DISPLAY_NAMES,
    "output_priority_mapping": OUTPUT_PRIORITY_MAPPING,
    "charger_priority_mapping": CHARGER_PRIORITY_MAPPING,
    "operating_mode_mapping": OPERATING_MODE_MAPPING,
    "sensor_title_mappings": SENSOR_TITLE_MAPPINGS,
    "control_field_mappings": CONTROL_FIELD_MAPPINGS,
    "temporal_controls": TEMPORAL_CONTROLS,
    "value_transformations": VALUE_TRANSFORMATIONS,
    "parameter_sensor_names": PARAMETER_SENSOR_NAMES,
    "setting_readings": SETTING_READINGS,
    "controls_reviewed": CONTROLS_REVIEWED,
    "protected_controls": PROTECTED_CONTROLS,
}
