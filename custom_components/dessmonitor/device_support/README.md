# DessMonitor Device Support

This directory contains device profiles for inverters connected through DessMonitor or ShineMonitor. Profiles map sensor readings and supported configuration fields to Home Assistant entities. Available settings, options, and ranges come from the device's cloud API metadata.

**Note**: The devcode refers to the data collector/gateway device, not the inverter itself. The data collector communicates with one or more inverters and reports their data to the selected platform. A cloud profile does not establish local protocol support or make settings writable locally.

## Currently Supported Collectors

- **devcode 752**: Known to pair with the Kstar KSG 5K DM, a single-phase on-grid string inverter with three trackers, on ShineMonitor behind an IO-71653D-series collector. No battery, charger or priority readings; its state is `Operation mode` ("NORMAL"), which reaches the Inverter Status text sensor. `Total energy` stood at 33057 kWh while the plant summary's `energyTotal` read `0.0000`, so the inverter's own counter feeds Energy Total and the summary's `energyTotal` and `outpower` are mapped onto the readings they duplicate; `energyToday` has no counterpart on this collector and keeps reading the vendor's unset zero. The S and T phases, `NBUS voltage` and `Module temperature` are declared in `ABSENT_READINGS`: the unit is single-phase, `PBUS voltage` reads 375.2 V and so is a whole DC link rather than half of a split one, and a module at 0.0 degrees beside a heatsink at 34.8 is an unfitted sensor. `Grid connected number` stays unmapped - it carries no unit and no report says what it counts. Its five control fields are installer and remote-power settings, so all five stay registered disabled, and `system_time` is declared in `TEMPORAL_CONTROLS`.
- **devcode 2394**: Known to pair with an MPPT24V-60A-5000W 24 V off-grid inverter/charger on DessMonitor; the inverter's brand is not recorded. It reports the smallest vocabulary any committed download carries - ten readings covering the mains input, the AC output, the load, the battery and one temperature - and its spelling is devcode 6513's, down to the bare `temperature`, which is the inverter's own module reading because the collector names no stage. The plant summary's `outpower`, `energyToday` and `energyTotal` read `0.0000` on this account and nothing here can be mapped onto them: unlike devcodes 567 and 659 this collector reports no power or energy figure of its own. Its three control fields are the inverter's AC power switch - turn on, standby, turn off - so all three stay registered disabled.
- **devcode 659**: Known to pair with the Windon LT21HD, a three-phase on-grid string inverter with two trackers, on ShineMonitor behind a Wi-Fi Plug Pro-13. It measures each phase separately - voltage, current, frequency, active power and apparent power - and reports a phase voltage rather than a line-to-line one, so its three voltages reach the Grid L1/L2/L3 keys where devcode 567's reach the line-to-line pair. Like 567 it leaves the plant summary's `outpower`, `energyToday` and `energyTotal` at `0.0000` while reporting the real figures itself, so all three summary titles are mapped onto the device's own readings. Its per-phase apparent power is labelled `W` by the collector and published in volt-amperes, which the magnitudes support. The platform answers `queryDeviceCtrlField` with ERR_FORBIDDEN for the reporting account, so no control template was recorded. The six `Debugging Information` words and the three MCU firmware strings stay unmapped: none carries a unit, no report decodes the debug words, and the single `Software version` key cannot hold three firmware strings.
- **devcode 567**: Three-phase on-grid string inverter with up to four trackers and twenty strings, on ShineMonitor; the reported unit is 10 kW at 400 V and its brand is not yet recorded. No battery, charger or priority readings. This devcode leaves the plant summary's `outpower`, `energyToday` and `energyTotal` at `0.0000` while reporting the real figures itself, so all three summary titles are mapped onto the device's own readings. Its whole AC side is labelled in kW and kVar, which the generic unit scale converts to the watts and volt-amperes its sensors publish. The two clock controls are declared in `TEMPORAL_CONTROLS`. The firmware version strings and the two inverter timestamps stay unmapped: they carry no unit, and the single `Software version` key cannot hold four firmware strings. The 96 control fields this devcode advertises, including shutdown, restart, upgrade and the grid protection setpoints, are the subject of issue #90.
- **devcode 518**: Known to pair with BYD BYD-S-1P5K-2M through Q0025-series collectors on ShineMonitor; local protocol and writes are not verified.
- **devcode 632**: Grid-connected PV inverter with up to three strings and an optional export meter, on ShineMonitor; inverter brand and model not yet confirmed. No battery, charger or priority readings. `DCI`, `GFCI` and `ISO` stay unmapped because the analysis records no unit for them.
- **devcode 684**: Known to pair with the Panther Solar PES-3000TL-SS, a 3 kW single-phase grid-connected PV inverter on ShineMonitor; its nameplate ratings match what the collector reports. No battery, charger or priority readings, and the platform reports no control template for it, so it publishes sensors only. The seven `fault information` words stay unmapped: they are raw bitmasks and no report carries the vendor fault table for this protocol.
- **devcode 2500**: Known to pair with the MUST PH18 5.5KW, a grid-tied hybrid on DessMonitor behind a WI-FI PLUG14 RTU. It speaks the same vocabulary as devcode 697, so twenty-three of its twenty-five readings resolve without a mapping; the profile adds the lifetime array counter and the exported counter attributed to the array. That second one reads the same figure as `Accumulated Sell Power` in the committed download and still gets its own sensor: a system exporting only solar agrees on both whether or not they are one register. `work state` keeps its own key rather than being mapped onto `Operating mode`, which would change a unique id on every installation already running this devcode.
- **devcode 697**: Known to pair with the PV1800 MD PV18-5048 VHM, a 5 kW 48 V off-grid inverter on ShineMonitor (sold as CYMPOWER). Eighteen of its twenty-one readings resolve without a mapping; the profile adds the lifetime PV counter and the battery-side charger current and power, which keep the vendor's names because the collector does not say which source is charging.
- **devcode 4743**: Single-phase grid-connected PV inverter with up to three strings, on ShineMonitor; inverter brand and model not yet confirmed. No battery readings. The R phase is mapped to the grid sensors, and the S and T phases, the S and T load voltages and the unconnected string powers are declared in `ABSENT_READINGS`: the reported hardware is single-phase with one string, so the collector returns those fields at zero and they are not dropped readings. Map them when a three-phase or multi-string unit on this devcode is reported.

- **devcode 2334**: Known to pair with EASUN 6.2KW Hybrid Solar Inverter
- **devcode 2341**: Known to pair with an EASUN hybrid and a PowMr MPS-V plus 3.5 kW, both 24 V units (#72, #73). Shares the Voltronic PI30 title and control vocabulary in `eybond_voltronic.py` with devcode 2477: the same reading spellings, the same nameplate ratings as diagnostic sensors, the same `SETTING_READINGS`, and the same 24 V / 48 V battery-voltage dropdown filtering.
- **devcode 2361**: Known to pair with SRNE SR-EOV24-3.5K-5KWh
- **devcode 2375**: Known to pair with the Enertik IVM-3K-24, a 3 kW 24 V off-grid inverter used with the WatchPower app (#128). Reports its nameplate ratings as diagnostic sensors and its setpoints among the readings. The two back-to-grid and back-to-discharge voltage lists show only the choices for the reported battery rating. Restoring factory defaults is created disabled.
- **devcode 2376**: Known to pair with POW-HVM6.2K-48V-LIP
- **devcode 2449**: Known to pair with EASUN 8/11KWA, SILA MAX 7200MH, WKS Evo MAX II 10kVA 48V. Reports both generation counters in watt-hours; the registry scales them from that label, returns the inverter's eight nameplate ratings as diagnostic sensors, and declares the setpoints it sends among the telemetry as settings. Local PI30 daily PV energy via `QED` is verified on an Axpert MAX 7200 through an Eybond collector (tunnel code 258).
- **devcode 2537**: Known to pair with the PowMr SP5K, whose `Equipment type` reads HFP4850U100-H (#126). The four battery energy counters arrive in watt-hours. Controls have not been reviewed and are created disabled.
- **devcode 2548**: Known to pair with an SPI-12K-H3 12 kW three-phase hybrid whose own `Equipment type` reads ASF48120S260-H (#67). The first three-phase profile: it names phase A by name and the other two with `L2:` / `L3:` prefixes, and reports the inverter's output current separately from the load current. Its four battery energy counters arrive in watt-hours.
- **devcode 6400**: Known to pair with the PIP 12KW MAX (220-240 V, off-grid) (#115). Two AC outputs, and twenty-four counters: a day, a month, a year and a lifetime figure for each of PV generation, load consumption, battery charge, battery discharge, grid import and grid export, all of them in watt-hours and declared in `SOURCE_UNITS`. Shares devcode 2451's reading spellings, so a title resolves to the same sensor on both. Reports its nameplate ratings as diagnostic sensors and its setpoints among the readings; as on devcodes 2451 and 2452 the output rating voltage tracks the writable Output Voltage control and is declared a setting.
- **devcode 2451**: Known to pair with Axpert MKS IV 5600VA, also sold as Mecer (#74). Reports its nameplate ratings as diagnostic sensors and declares the setpoints it returns among the readings in `SETTING_READINGS`; its reading titles and control-field names are not spelled the same. As on devcode 2452, the output rating voltage tracks the writable Output Voltage setting and is declared a setting.
- **devcode 2428**: Known to pair with Hybrid inverter
- **devcode 2452**: Known to pair with Axpert (PI18 protocol, rebranded). Reports its nameplate ratings as diagnostic sensors and declares the setpoints it returns among the readings in `SETTING_READINGS`, five of which the account also publishes as controls. Its four AC charger and AC output schedule boundaries and its Set Date Time field are declared in `TEMPORAL_CONTROLS`, so they are `time` and `text` controls rather than number entities that cannot hold a clock (#53).
- **devcode 2477**: Known to pair with Novopal NP35PEU24 (3500 VA, 24 V, 230 V / 50 Hz), confirmed from the nameplate in #61; also reported as a 48 V / 5 kW unit in #40, whose model is still unconfirmed. Battery-voltage dropdowns use the reported 24 V / 48 V rating. Reports its nameplate ratings as diagnostic sensors and declares the setpoints it returns among the readings in `SETTING_READINGS`; its reading titles and control-field names are not spelled the same. Shares that vocabulary with devcode 2341 through `eybond_voltronic.py`.
- **devcode 6416**: Known to pair with PowMr POW-HVM6.2M-48V-N and an iSolar SMH-III 6.2 kW 48 V unit (#81). Shares the Voltronic PI30 title and control vocabulary in `eybond_voltronic.py` with devcodes 2477 and 2341 - the same reading spellings, the same nameplate ratings as diagnostic sensors and the same `SETTING_READINGS` - and adds the two PV strings only this collector reports. It does not narrow the battery-voltage dropdowns to the reported rating as those two do: that would change the options of selects an installation already publishes.
- **devcode 6422**: Known to pair with Must PH19-6048 EXP
- **devcode 6513**: Known to pair with a ZAMDON all-in-one off-grid inverter with a lithium BMS link (#82). The inverter, the charge controller and the pack's own BMS each report the battery voltage, and each keeps its own sensor. The collector sends `Input frequency` twice, once as an alarm word and once as the measurement; `Mains voltage`, `PV1 low voltage` and `PV2 low voltage` are alarm words throughout and stay unmapped. Its lifetime array yield maps onto PV Cumulative Energy, not onto the Energy Total the summary endpoint already feeds.
- **devcode 6514**: Known to pair with ANENJI 5KW 48V Hybrid Solar Inverter, Aninerel 6.2KW 48V, Aninerel 4.2KW 24V (firmware 8.50.18.3, external Wi-Fi module), and ANENJI 4.2KW 24V. Reports each output leg (L1/L2) alongside the summed output, and declares the setpoints it returns among the readings through the Eybond ESS vocabulary in `eybond_ess.py`, each the value of a control the account publishes. Devcodes 6515 and 6544 share that table.
- **devcode 6515**: Known to pair with ANENJI ANJ-HHS-11KW-48V-WIFI and Maxsky EM11000 11kW 48V, the latter reported with an Eybond WiFi datalogger. Shares the Eybond ESS setpoint vocabulary in `eybond_ess.py` with devcodes 6514 and 6544 (#76).
- **devcode 6544**: Known to pair with ANENJI ANJ-HHS-11KW-48V and ANENJI ANJ-11KW-48V-W-P. Read-only Modbus protocol-number 4 samples are verified for the latter; see the [local guide](../../../docs/LOCAL_MODE.md). Shares the Eybond ESS setpoint vocabulary in `eybond_ess.py` with devcodes 6514 and 6515 (#77).
- **devcode 2507**: Known to pair with ANENJI ANJ-6200W-48PL-WIFI
- **devcode 6489**: Known to pair with a JSD Solar 5.5 kW 48 V hybrid inverter behind a `WFBLE.RTU.Bar` collector on firmware 7.6.5.11, on DessMonitor. This collector leads with a short dashboard block and then repeats the measurements in full sections, so `Output voltage` and the mains frequency each arrive twice and land on one sensor. The BMS reports its own voltage, current, temperature, SOC, capacity and charge limits beside the inverter's measurements of the same pack. Twenty setpoints it returns among the readings are declared in `SETTING_READINGS`, only one of which (`Maximum charging current`) is also a control. `BMS status`, the two BMS code words and `DCDC control status` stay unmapped: they carry no unit and no report says what their values mean. `system time` and `Power generation statistics time` are clock-shaped controls whose read format is still unobserved, so `TEMPORAL_CONTROLS` does not yet classify them.

- **devcode 2490**: Felicity Solar IVEM5048 with a Wi-Fi Plug Pro-03 collector. See the [Felicity telemetry notes](#felicity-solar-ivem5048-devcode-2490).

### Felicity Solar IVEM5048 (devcode 2490)

Read-only DessMonitor cloud telemetry was verified on Home Assistant 2026.12.1 Container with an FLA48250 battery, collector firmware 3.1.1.1, and inverter CPU1 firmware 1.401. SmartESS continued to work. Grid loss and restoration transitions on the live installation remain pending. Inverter controls stay disabled by default.

- **Utility and load:** Grid and output voltage, output active and apparent power, grid status, line and load flow, and load connection permission. The inverter reports utility status independently of its operating mode. `BatteryMode` is displayed as `Battery`, `BypassMode` as `Grid Mode`, and unrecognized modes as `Unknown`. The sampled AC input frequency was zero even in bypass, so a reported zero reads as unknown.
- **Battery and solar:** BMS state of charge, signed battery power and current, battery status and flow, charger stage, PV voltage and power, PV status, and MPPT flow. The charger stage describes what the inverter reports and can read `Bulk charge` while the battery discharges.
- **Energy:** Daily, monthly, and yearly PV generation and load consumption. Daily PV generation uses the existing `energyToday` entity. The detailed `Energy stored function` appears as **Reported Stored Energy Counter**, a diagnostic in kWh without long-term statistics. Its lifetime meaning remains unverified. The summary `energyTotal` and `outpower` entities retain their original sources and units.

For utility monitoring, use fresh grid status and input voltage together. Cloud sampling can miss short outages. The [sanitized evidence](../../../docs/evidence/devcodes/analysis_2490.json) contains the diagnostic telemetry and the additional states observed in the historical export, with device and collector identities removed.

### Device Metadata

Each `devcode_XXXX.py` exposes a `DEVICE_INFO` block that describes the collector. When known, populate the optional `known_inverters` list with inverter model names (e.g., `["POW-HVM6.2K-48V-LIP"]`) so contributors quickly see which hardware has been validated for that devcode.

## Control entities and the review declaration

A control entity is created **disabled** unless the devcode's profile declares
that someone has read its control template. Every field the vendor platform
advertises for an account becomes an entity, and on devcode 567 that is 96 of
them including shutdown, reset, firmware upgrade and the grid protection
setpoints, which used to arrive ready to use (#90).

A profile declares `controls_reviewed` plus a `protected_controls` set of the
fields that stay disabled within a reviewed template - restoring defaults,
clearing a lifetime counter, switching the inverter off, a grid-compliance
setting, or devcode 697's factory calibration coefficients. Devcodes 518 and
567 declare nothing on purpose: both templates are an installer's throughout.

The declaration affects only entities being registered for the first time, so
it never changes what an existing installation publishes. See
[docs/ADDING_DEVCODES.md](../../../docs/ADDING_DEVCODES.md) section 6.2 for how
to decide one, and `tests/test_control_default_enabled.py` for what is
enforced.

## Adding Support for a New Devcode

For the full workflow (CLI analysis, mapping rules, changelog, commit style), see [`docs/ADDING_DEVCODES.md`](../../../docs/ADDING_DEVCODES.md). The short version below is a quick reference.

To add support for a new devcode, follow these steps:

### 1. Create Device Configuration File

1. Copy `devcode_template.py` to `devcode_XXXX.py` (replace XXXX with your devcode)
2. Update all mappings in the new file with values specific to your data collector

### 2. Find Your Collector's Values

To find the correct mappings for your data collector:

1. **Check Home Assistant logs** for your collector's sensor values
2. **Look at diagnostics** in Home Assistant: Settings → Devices → Your Collector → Download Diagnostics

Key sensors to check:
- `Output priority` - for output priority mappings
- `Charger Source Priority` - for charger priority mappings  
- `Operating mode` - for operating mode mappings
- Any sensor titles that have typos or could be clearer

### 3. Update the Registry

Add your new devcode to `device_registry.py`:

```python
# Add this import with the others
from .devcode_XXXX import DEVCODE_CONFIG as config_XXXX
_register_devcode(XXXX, config_XXXX)
```

### 4. Test Your Configuration

1. Restart Home Assistant
2. Check logs for any errors
3. Verify sensor names and values look correct
4. Test that mappings work as expected

### 5. Submit Your Contribution

1. Create a pull request with your new devcode file
2. Include information about your device model
3. Add test data if possible

## File Structure

```
device_support/
├── __init__.py                 # Module exports
├── device_registry.py          # Central registry and mapping functions  
├── devcode_2376.py            # Support for devcode 2376
├── devcode_template.py        # Template for new devcodes
└── README.md                  # This file
```

## Example: Adding devcode 9999

The number below is a placeholder; use your own. Check that no
`devcode_<n>.py` already exists for it first.

1. Copy `devcode_template.py` to `devcode_9999.py`
2. Update device info:
   ```python
   DEVICE_INFO = {
       "name": "Eybond Data Collector (devcode 9999)",
       "description": "Eybond data collector/gateway",
       # ...
   }
   ```
3. Add actual mappings from your device's API responses
4. Register in `device_registry.py`:
   ```python
   from .devcode_9999 import DEVCODE_CONFIG as config_9999
   _register_devcode(9999, config_9999)
   ```
