"""Constants for the DessMonitor integration."""

from collections.abc import Mapping
from typing import Any, Final

DOMAIN: Final = "dessmonitor"
VERSION: Final = "3.2.0-rc.12"

CONF_USERNAME: Final = "username"
CONF_PASSWORD: Final = "password"
CONF_COMPANY_KEY: Final = "company_key"
CONF_UPDATE_INTERVAL: Final = "update_interval"
CONF_CONNECTION_TYPE: Final = "connection_type"
CONF_LOCAL_LISTEN_IP: Final = "local_listen_ip"
CONF_LOCAL_COLLECTOR_IP: Final = "local_collector_ip"
CONF_LOCAL_COLLECTOR_IPS: Final = "local_collector_ips"
CONF_LOCAL_TCP_PORT: Final = "local_tcp_port"
CONF_LOCAL_UDP_PORT: Final = "local_udp_port"
CONF_LOCAL_DEVICE_ADDRESS: Final = "local_device_address"
CONF_LOCAL_DEVICE_CODE: Final = "local_device_code"
CONF_LOCAL_POLL_INTERVAL: Final = "local_poll_interval"
CONF_LOCAL_EXPECTED_PN: Final = "local_expected_product_number"
CONF_LOCAL_REDIRECT_CONFIRMED: Final = "local_redirect_confirmed"
CONF_LOCAL_MODE: Final = "local_mode"
CONF_LOCAL_CONTROL: Final = "local_control"

CONNECTION_TYPE_CLOUD: Final = "cloud"
CONNECTION_TYPE_LOCAL: Final = "local"
CONNECTION_TYPE_HYBRID: Final = "hybrid"
LOCAL_MODE_DISABLED: Final = "disabled"
LOCAL_MODE_PREFER_LOCAL: Final = "prefer_local"
LOCAL_MODE_OPTIONS: Final = {
    LOCAL_MODE_DISABLED: "Cloud only",
    LOCAL_MODE_PREFER_LOCAL: "Prefer local, fall back to cloud",
}

# Writing settings over the local link is opt-in. Local mode was read-only for
# its whole life, so an upgrade must not start accepting writes on an
# installation whose owner chose it for telemetry alone.
LOCAL_CONTROL_DISABLED: Final = "disabled"
LOCAL_CONTROL_ENABLED: Final = "enabled"
LOCAL_CONTROL_OPTIONS: Final = {
    LOCAL_CONTROL_DISABLED: "Read settings only (default)",
    LOCAL_CONTROL_ENABLED: "Write settings over the local link",
}
DEFAULT_LOCAL_CONTROL: Final = LOCAL_CONTROL_DISABLED

DEFAULT_COMPANY_KEY: Final = "bnrl_frRFjEz8Mkn"
DEFAULT_UPDATE_INTERVAL: Final = 300
DEFAULT_LOCAL_TCP_PORT: Final = 8899
DEFAULT_LOCAL_UDP_PORT: Final = 58899
DEFAULT_LOCAL_DEVICE_ADDRESS: Final = 0
DEFAULT_LOCAL_DEVICE_CODE: Final = 0
DEFAULT_LOCAL_POLL_INTERVAL: Final = 5
# Poll cycles between two reads of the settings block. A setting changed on the
# inverter's own panel or in the vendor app should appear without a reload,
# and each read costs frames on a link that carries one transaction at a time,
# so it is deliberately much slower than telemetry.
LOCAL_SETTINGS_REFRESH_CYCLES: Final = 24
LOCAL_POLL_INTERVAL_OPTIONS: Final = {
    2: "2 seconds (fast)",
    5: "5 seconds (recommended)",
    10: "10 seconds",
    30: "30 seconds",
    60: "1 minute",
}
MIN_UPDATE_INTERVAL: Final = 60
MAX_UPDATE_INTERVAL: Final = 3600

UPDATE_INTERVAL_OPTIONS: Final = {
    60: "1 minute (Collection Acceleration)",
    300: "5 minutes (Standard)",
    600: "10 minutes (Reduced API usage)",
    1800: "30 minutes (Low usage)",
    3600: "1 hour (Minimal usage)",
}

API_BASE_URL: Final = "https://api.dessmonitor.com/public/"
API_REQUEST_TIMEOUT_SECONDS: Final = 30


# The backend host, auth action and source identify a platform, not an account
# privilege. Entries without a profile retain the original storage backend.
CONF_API_PROFILE: Final = "api_profile"
API_PROFILE_DESSMONITOR_ESS: Final = "dessmonitor_ess"
API_PROFILE_SHINEMONITOR_SOLAR: Final = "shinemonitor_solar"
DEFAULT_API_PROFILE: Final = API_PROFILE_DESSMONITOR_ESS

# Preserve the backend for installations using the prerelease selector.
LEGACY_CONF_ACCOUNT_MODE: Final = "account_mode"
LEGACY_ACCOUNT_MODE_MAP: Final = {
    "distributor": API_PROFILE_DESSMONITOR_ESS,
    "end_user": API_PROFILE_SHINEMONITOR_SOLAR,
}

API_PROFILE_OPTIONS: Final = {
    API_PROFILE_DESSMONITOR_ESS: "DessMonitor (default)",
    API_PROFILE_SHINEMONITOR_SOLAR: "ShineMonitor",
}

# Both backends accept the integration's own application identity.
API_PROFILES: Final = {
    API_PROFILE_DESSMONITOR_ESS: {
        "base_url": API_BASE_URL,
        "auth_action": "authSource",
        "source": "1",
        "app_client": "web",
        "app_id": "ha-dessmonitor",
    },
    API_PROFILE_SHINEMONITOR_SOLAR: {
        "base_url": "https://ios.shinemonitor.com/public/",
        "auth_action": "auth",
        "source": "0",
        "app_client": "web",
        "app_id": "ha-dessmonitor",
    },
}


def resolve_api_profile(data: Mapping[str, Any]) -> str:
    """Resolve a stored platform without sending credentials to a guessed host."""
    if CONF_API_PROFILE in data:
        profile = data[CONF_API_PROFILE]
        if isinstance(profile, str) and profile in API_PROFILES:
            return profile
        raise ValueError("Unsupported API profile")
    if LEGACY_CONF_ACCOUNT_MODE in data:
        legacy = data[LEGACY_CONF_ACCOUNT_MODE]
        if isinstance(legacy, str) and legacy in LEGACY_ACCOUNT_MODE_MAP:
            return LEGACY_ACCOUNT_MODE_MAP[legacy]
        raise ValueError("Unsupported legacy account mode")
    return DEFAULT_API_PROFILE


UNITS: Final = {
    "POWER": "W",
    "POWER_KW": "kW",
    "APPARENT_POWER": "VA",
    "ENERGY": "kWh",
    "VOLTAGE": "V",
    "CURRENT": "A",
    "FREQUENCY": "Hz",
    "TEMPERATURE": "°C",
    "PERCENTAGE": "%",
}

OUTPUT_PRIORITIES = [
    "SBU",
    "SUB",
    "UTI",
    "SOL",
]

CHARGER_PRIORITIES = [
    "Utility First",
    "PV First",
    "PV Is At The Same Level As Utility",
    "Only PV",
    "Only PV charging is allowed",
]

BATTERY_TYPES = ["AGM", "FLD", "USER", "Li1", "Li2", "Li3", "Li4"]

OPERATING_MODES = [
    "Power On",
    "Standby",
    "Line",
    "Battery",
    "Fault",
    "Shutdown Approaching",
    "Off-Grid Mode",
    "Grid Mode",
    "Hybrid Mode",
    "Power Saving",
    "Unknown",
]

# Dynamic operating modes - automatically populated from devcode mappings
# This list is extended at runtime with transformed values


SENSOR_TYPES = {
    "Data Source": {
        "name": "Data Source",
        "unit": "",
        "device_class": "enum",
        "options": ["Cloud", "Cached Cloud", "Local"],
        "icon": "mdi:source-branch",
    },
    "Output Active Power": {
        "name": "Output Power",
        "unit": UNITS["POWER"],
        "device_class": "power",
        "state_class": "measurement",
        "icon": "mdi:flash",
    },
    "Battery Power": {
        "name": "Battery Power",
        "unit": UNITS["POWER"],
        "device_class": "power",
        "state_class": "measurement",
        "icon": "mdi:battery",
    },
    "PV Power": {
        "name": "Solar Power",
        "unit": UNITS["POWER"],
        "device_class": "power",
        "state_class": "measurement",
        "icon": "mdi:solar-power",
    },
    "Grid Power": {
        "name": "Grid Power",
        "unit": UNITS["POWER"],
        "device_class": "power",
        "state_class": "measurement",
        "icon": "mdi:transmission-tower",
    },
    # What the inverter is pushing back to the grid, where a collector
    # reports import and export as two figures rather than as one signed
    # one. Devcode 6400 labels both "energy" and gives both in watts, which
    # is a power whatever the label says (#115).
    "Grid Feed-in Power": {
        "name": "Grid Feed-in Power",
        "unit": UNITS["POWER"],
        "device_class": "power",
        "state_class": "measurement",
        "icon": "mdi:transmission-tower-export",
    },
    "Output Voltage": {
        "name": "Output Voltage",
        "unit": UNITS["VOLTAGE"],
        "device_class": "voltage",
        "state_class": "measurement",
        "icon": "mdi:flash",
    },
    "Battery Voltage": {
        "name": "Battery Voltage",
        "unit": UNITS["VOLTAGE"],
        "device_class": "voltage",
        "state_class": "measurement",
        "icon": "mdi:battery",
    },
    "Output Current": {
        "name": "Output Current",
        "unit": UNITS["CURRENT"],
        "device_class": "current",
        "state_class": "measurement",
        "icon": "mdi:current-ac",
    },
    "Battery Current": {
        "name": "Battery Current",
        "unit": UNITS["CURRENT"],
        "device_class": "current",
        "state_class": "measurement",
        "icon": "mdi:battery",
    },
    "Battery Charging Current": {
        "name": "Battery Charging Current",
        "unit": UNITS["CURRENT"],
        "device_class": "current",
        "state_class": "measurement",
        "icon": "mdi:battery-charging",
    },
    "Battery Discharge Current": {
        "name": "Battery Discharge Current",
        "unit": UNITS["CURRENT"],
        "device_class": "current",
        "state_class": "measurement",
        "icon": "mdi:battery-arrow-down",
    },
    "Batt Current": {
        "name": "Battery Current",
        "unit": UNITS["CURRENT"],
        "device_class": "current",
        "state_class": "measurement",
        "icon": "mdi:battery",
    },
    "Inverter Current": {
        "name": "Inverter Current",
        "unit": UNITS["CURRENT"],
        "device_class": "current",
        "state_class": "measurement",
        "icon": "mdi:current-dc",
    },
    "BMS battery current": {
        "name": "BMS Battery Current",
        "unit": UNITS["CURRENT"],
        "device_class": "current",
        "state_class": "measurement",
        "icon": "mdi:battery",
    },
    "BMS battery voltage": {
        "name": "BMS Battery Voltage",
        "unit": UNITS["VOLTAGE"],
        "device_class": "voltage",
        "state_class": "measurement",
        "icon": "mdi:battery",
    },
    "PV Current": {
        "name": "Solar Current",
        "unit": UNITS["CURRENT"],
        "device_class": "current",
        "state_class": "measurement",
        "icon": "mdi:solar-power",
    },
    "PV1 Charger Current": {
        "name": "PV1 Charger Current",
        "unit": UNITS["CURRENT"],
        "device_class": "current",
        "state_class": "measurement",
        "icon": "mdi:current-dc",
    },
    "PV2 Charger Current": {
        "name": "PV2 Charger Current",
        "unit": UNITS["CURRENT"],
        "device_class": "current",
        "state_class": "measurement",
        "icon": "mdi:current-dc",
    },
    # Grid-tie inverters report a per-string current with no charger behind it.
    "PV1 Current": {
        "name": "PV1 Current",
        "unit": UNITS["CURRENT"],
        "device_class": "current",
        "state_class": "measurement",
        "icon": "mdi:current-dc",
    },
    "PV2 Current": {
        "name": "PV2 Current",
        "unit": UNITS["CURRENT"],
        "device_class": "current",
        "state_class": "measurement",
        "icon": "mdi:current-dc",
    },
    "PV3 Current": {
        "name": "PV3 Current",
        "unit": UNITS["CURRENT"],
        "device_class": "current",
        "state_class": "measurement",
        "icon": "mdi:current-dc",
    },
    "PV4 Current": {
        "name": "PV4 Current",
        "unit": UNITS["CURRENT"],
        "device_class": "current",
        "state_class": "measurement",
        "icon": "mdi:current-dc",
    },
    "grid current": {
        "name": "Grid Current",
        "unit": UNITS["CURRENT"],
        "device_class": "current",
        "state_class": "measurement",
        "icon": "mdi:current-ac",
    },
    "load current": {
        "name": "Load Current",
        "unit": UNITS["CURRENT"],
        "device_class": "current",
        "state_class": "measurement",
        "icon": "mdi:current-ac",
    },
    "Output Frequency": {
        "name": "Output Frequency",
        "unit": UNITS["FREQUENCY"],
        "device_class": "frequency",
        "state_class": "measurement",
        "icon": "mdi:sine-wave",
    },
    "Inverter frequency": {
        "name": "Inverter Frequency",
        "unit": UNITS["FREQUENCY"],
        "device_class": "frequency",
        "state_class": "measurement",
        "icon": "mdi:sine-wave",
    },
    "Grid Frequency": {
        "name": "Grid Frequency",
        "unit": UNITS["FREQUENCY"],
        "device_class": "frequency",
        "state_class": "measurement",
        "icon": "mdi:sine-wave",
    },
    "Second Output Frequency": {
        "name": "Second Output Frequency",
        "unit": UNITS["FREQUENCY"],
        "device_class": "frequency",
        "state_class": "measurement",
        "icon": "mdi:sine-wave",
    },
    "Second Output Voltage": {
        "name": "Second Output Voltage",
        "unit": UNITS["VOLTAGE"],
        "device_class": "voltage",
        "state_class": "measurement",
        "icon": "mdi:flash",
    },
    "Load Percent": {
        "name": "Load Percentage",
        "unit": UNITS["PERCENTAGE"],
        "state_class": "measurement",
        "icon": "mdi:gauge",
    },
    "SOC": {
        "name": "State of Charge",
        "unit": UNITS["PERCENTAGE"],
        "state_class": "measurement",
        "icon": "mdi:battery-high",
    },
    "State of Charge": {
        "name": "State of Charge",
        "unit": UNITS["PERCENTAGE"],
        "state_class": "measurement",
        "icon": "mdi:battery-high",
    },
    "BMS State of Charge": {
        "name": "BMS State of Charge",
        "unit": UNITS["PERCENTAGE"],
        "device_class": "battery",
        "state_class": "measurement",
        "icon": "mdi:battery-high",
    },
    "INV Module Termperature": {
        "name": "Inverter Temperature",
        "unit": UNITS["TEMPERATURE"],
        "device_class": "temperature",
        "state_class": "measurement",
        "icon": "mdi:thermometer",
    },
    "DC Module Termperature": {
        "name": "DC Module Temperature",
        "unit": UNITS["TEMPERATURE"],
        "device_class": "temperature",
        "state_class": "measurement",
        "icon": "mdi:thermometer",
    },
    "AC radiator temperature": {
        "name": "AC Radiator Temperature",
        "unit": UNITS["TEMPERATURE"],
        "device_class": "temperature",
        "state_class": "measurement",
        "icon": "mdi:thermometer",
    },
    "DC radiator temperature": {
        "name": "DC Radiator Temperature",
        "unit": UNITS["TEMPERATURE"],
        "device_class": "temperature",
        "state_class": "measurement",
        "icon": "mdi:thermometer",
    },
    "PV Radiator Temperature": {
        "name": "PV Radiator Temperature",
        "unit": UNITS["TEMPERATURE"],
        "device_class": "temperature",
        "state_class": "measurement",
        "icon": "mdi:thermometer",
    },
    "PV Temperature": {
        "name": "PV Temperature",
        "unit": UNITS["TEMPERATURE"],
        "device_class": "temperature",
        "state_class": "measurement",
        "icon": "mdi:thermometer",
    },
    "Inverter Heat Sink Temperature": {
        "name": "Inverter Heat Sink Temperature",
        "unit": UNITS["TEMPERATURE"],
        "device_class": "temperature",
        "state_class": "measurement",
        "icon": "mdi:thermometer",
    },
    "Inverter Radiator Temperature": {
        "name": "Inverter Radiator Temperature",
        "unit": UNITS["TEMPERATURE"],
        "device_class": "temperature",
        "state_class": "measurement",
        "icon": "mdi:thermometer",
    },
    "Ambient Temperature": {
        "name": "Ambient Temperature",
        "unit": UNITS["TEMPERATURE"],
        "device_class": "temperature",
        "state_class": "measurement",
        "icon": "mdi:thermometer",
    },
    "Transformer temperature": {
        "name": "Transformer Temperature",
        "unit": UNITS["TEMPERATURE"],
        "device_class": "temperature",
        "state_class": "measurement",
        "icon": "mdi:thermometer",
    },
    # Reported beside the radiator and transformer readings by the grid-tie
    # collectors (devcode 684, #62).
    "Inductor Temperature": {
        "name": "Inductor Temperature",
        "unit": UNITS["TEMPERATURE"],
        "device_class": "temperature",
        "state_class": "measurement",
        "icon": "mdi:thermometer",
    },
    "Inside Temperature": {
        "name": "Inside Temperature",
        "unit": UNITS["TEMPERATURE"],
        "device_class": "temperature",
        "state_class": "measurement",
        "icon": "mdi:thermometer",
    },
    "BMS battery temperature": {
        "name": "BMS Battery Temperature",
        "unit": UNITS["TEMPERATURE"],
        "device_class": "temperature",
        "state_class": "measurement",
        "icon": "mdi:thermometer",
    },
    "Operating mode": {
        "name": "Operating Mode",
        "unit": "",
        "device_class": "enum",
        "icon": "mdi:power-settings",
    },
    "work state": {
        "name": "Operating Mode",
        "unit": "",
        "device_class": "enum",
        "icon": "mdi:power-settings",
    },
    "Grid Voltage": {
        "name": "Grid Voltage",
        "unit": UNITS["VOLTAGE"],
        "device_class": "voltage",
        "state_class": "measurement",
        "icon": "mdi:transmission-tower",
    },
    "Inverter Voltage": {
        "name": "Inverter Voltage",
        "unit": UNITS["VOLTAGE"],
        "device_class": "voltage",
        "state_class": "measurement",
        "icon": "mdi:flash",
    },
    "PV Voltage": {
        "name": "Solar Voltage",
        "unit": UNITS["VOLTAGE"],
        "device_class": "voltage",
        "state_class": "measurement",
        "icon": "mdi:solar-power",
    },
    "PV1 Voltage": {
        "name": "PV1 Voltage",
        "unit": UNITS["VOLTAGE"],
        "device_class": "voltage",
        "state_class": "measurement",
        "icon": "mdi:solar-power",
    },
    "PV2 Voltage": {
        "name": "PV2 Voltage",
        "unit": UNITS["VOLTAGE"],
        "device_class": "voltage",
        "state_class": "measurement",
        "icon": "mdi:solar-power",
    },
    "PV3 Voltage": {
        "name": "PV3 Voltage",
        "unit": UNITS["VOLTAGE"],
        "device_class": "voltage",
        "state_class": "measurement",
        "icon": "mdi:solar-power",
    },
    "PV4 Voltage": {
        "name": "PV4 Voltage",
        "unit": UNITS["VOLTAGE"],
        "device_class": "voltage",
        "state_class": "measurement",
        "icon": "mdi:solar-power",
    },
    # The DC bus sits between the strings and the inverter bridge. Collectors
    # report it as one voltage, or split into its positive and negative rails.
    "Bus Voltage": {
        "name": "Bus Voltage",
        "unit": UNITS["VOLTAGE"],
        "device_class": "voltage",
        "state_class": "measurement",
        "icon": "mdi:current-dc",
    },
    "Positive Bus Voltage": {
        "name": "Positive Bus Voltage",
        "unit": UNITS["VOLTAGE"],
        "device_class": "voltage",
        "state_class": "measurement",
        "icon": "mdi:current-dc",
    },
    "Negative Bus Voltage": {
        "name": "Negative Bus Voltage",
        "unit": UNITS["VOLTAGE"],
        "device_class": "voltage",
        "state_class": "measurement",
        "icon": "mdi:current-dc",
    },
    # A grid-tie inverter with a split bus reports the midpoint as well. It is
    # kept as its own reading rather than mapped onto the positive rail above:
    # the BYD-S-1P5K-2M in docs/evidence/devcodes/analysis_518.json reported
    # 203.2 V against a 329.2 V bus, which is neither half of it nor a rail
    # the vendor names, and a guess here would publish a wrong label (#83).
    "Bus Half Voltage": {
        "name": "Bus Half Voltage",
        "unit": UNITS["VOLTAGE"],
        "device_class": "voltage",
        "state_class": "measurement",
        "icon": "mdi:current-dc",
    },
    "AC charging power": {
        "name": "AC Charging Power",
        "unit": UNITS["POWER"],
        "device_class": "power",
        "state_class": "measurement",
        "icon": "mdi:battery-charging",
    },
    "Output Apparent Power": {
        "name": "Output Apparent Power",
        "unit": UNITS["APPARENT_POWER"],
        "state_class": "measurement",
        "icon": "mdi:flash",
    },
    "Load Apparent Power": {
        "name": "Load Apparent Power",
        "unit": UNITS["APPARENT_POWER"],
        "state_class": "measurement",
        "icon": "mdi:flash",
    },
    # Grid-tie inverters report reactive power in the unit their apparent power
    # uses, so it is kept in VA rather than converted to var.
    "Output Reactive Power": {
        "name": "Output Reactive Power",
        "unit": UNITS["APPARENT_POWER"],
        "state_class": "measurement",
        "icon": "mdi:flash",
    },
    "Power Factor": {
        "name": "Power Factor",
        "unit": "",
        "state_class": "measurement",
        "icon": "mdi:angle-acute",
    },
    # An external meter the inverter reads for export limiting.
    "Meter Power": {
        "name": "Meter Power",
        "unit": UNITS["POWER"],
        "device_class": "power",
        "state_class": "measurement",
        "icon": "mdi:gauge",
    },
    # Split-phase collectors report each output leg alongside the totals.
    "Output L1 Active Power": {
        "name": "Output L1 Power",
        "unit": UNITS["POWER"],
        "device_class": "power",
        "state_class": "measurement",
        "icon": "mdi:flash",
    },
    "Output L2 Active Power": {
        "name": "Output L2 Power",
        "unit": UNITS["POWER"],
        "device_class": "power",
        "state_class": "measurement",
        "icon": "mdi:flash",
    },
    "Output L1 Apparent Power": {
        "name": "Output L1 Apparent Power",
        "unit": UNITS["APPARENT_POWER"],
        "state_class": "measurement",
        "icon": "mdi:flash",
    },
    "Output L2 Apparent Power": {
        "name": "Output L2 Apparent Power",
        "unit": UNITS["APPARENT_POWER"],
        "state_class": "measurement",
        "icon": "mdi:flash",
    },
    "Output L1 Voltage": {
        "name": "Output L1 Voltage",
        "unit": UNITS["VOLTAGE"],
        "device_class": "voltage",
        "state_class": "measurement",
        "icon": "mdi:flash",
    },
    "Output L2 Voltage": {
        "name": "Output L2 Voltage",
        "unit": UNITS["VOLTAGE"],
        "device_class": "voltage",
        "state_class": "measurement",
        "icon": "mdi:flash",
    },
    "Output L1 Current": {
        "name": "Output L1 Current",
        "unit": UNITS["CURRENT"],
        "device_class": "current",
        "state_class": "measurement",
        "icon": "mdi:current-ac",
    },
    "Output L2 Current": {
        "name": "Output L2 Current",
        "unit": UNITS["CURRENT"],
        "device_class": "current",
        "state_class": "measurement",
        "icon": "mdi:current-ac",
    },
    "Load L1 Percentage": {
        "name": "Load L1 Percentage",
        "unit": UNITS["PERCENTAGE"],
        "state_class": "measurement",
        "icon": "mdi:gauge",
    },
    "Load L2 Percentage": {
        "name": "Load L2 Percentage",
        "unit": UNITS["PERCENTAGE"],
        "state_class": "measurement",
        "icon": "mdi:gauge",
    },
    # The third phase, and the per-phase readings a three-phase hybrid
    # separates that a single- or split-phase one does not. Devcode 2548 (an
    # SPI-12K-H3, #67) reports its mains, its inverter output and its load
    # per phase, and reports the inverter's own output current separately from
    # what the load draws, which differ whenever the unit runs on bypass.
    "Output L3 Active Power": {
        "name": "Output L3 Power",
        "unit": UNITS["POWER"],
        "device_class": "power",
        "state_class": "measurement",
        "icon": "mdi:flash",
    },
    "Output L3 Apparent Power": {
        "name": "Output L3 Apparent Power",
        "unit": UNITS["APPARENT_POWER"],
        "state_class": "measurement",
        "icon": "mdi:flash",
    },
    "Output L3 Voltage": {
        "name": "Output L3 Voltage",
        "unit": UNITS["VOLTAGE"],
        "device_class": "voltage",
        "state_class": "measurement",
        "icon": "mdi:flash",
    },
    "Output L3 Current": {
        "name": "Output L3 Current",
        "unit": UNITS["CURRENT"],
        "device_class": "current",
        "state_class": "measurement",
        "icon": "mdi:current-ac",
    },
    "Load L3 Percentage": {
        "name": "Load L3 Percentage",
        "unit": UNITS["PERCENTAGE"],
        "state_class": "measurement",
        "icon": "mdi:gauge",
    },
    "Load L1 Current": {
        "name": "Load L1 Current",
        "unit": UNITS["CURRENT"],
        "device_class": "current",
        "state_class": "measurement",
        "icon": "mdi:current-ac",
    },
    "Load L2 Current": {
        "name": "Load L2 Current",
        "unit": UNITS["CURRENT"],
        "device_class": "current",
        "state_class": "measurement",
        "icon": "mdi:current-ac",
    },
    "Load L3 Current": {
        "name": "Load L3 Current",
        "unit": UNITS["CURRENT"],
        "device_class": "current",
        "state_class": "measurement",
        "icon": "mdi:current-ac",
    },
    "Grid L1 Voltage": {
        "name": "Grid L1 Voltage",
        "unit": UNITS["VOLTAGE"],
        "device_class": "voltage",
        "state_class": "measurement",
        "icon": "mdi:transmission-tower",
    },
    "Grid L2 Voltage": {
        "name": "Grid L2 Voltage",
        "unit": UNITS["VOLTAGE"],
        "device_class": "voltage",
        "state_class": "measurement",
        "icon": "mdi:transmission-tower",
    },
    "Grid L3 Voltage": {
        "name": "Grid L3 Voltage",
        "unit": UNITS["VOLTAGE"],
        "device_class": "voltage",
        "state_class": "measurement",
        "icon": "mdi:transmission-tower",
    },
    # The battery-side charging figures a PV1800-family collector reports as
    # "Charger Current" and "Charger Power" (#79). The vendor does not say
    # which source is charging and the hardware can use either, so the names
    # stay as the collector sends them rather than claiming the array or the
    # mains.
    "Charger Current": {
        "name": "Charger Current",
        "unit": UNITS["CURRENT"],
        "device_class": "current",
        "state_class": "measurement",
        "icon": "mdi:battery-charging",
    },
    "Charger Power": {
        "name": "Charger Power",
        "unit": UNITS["POWER"],
        "device_class": "power",
        "state_class": "measurement",
        "icon": "mdi:battery-charging",
    },
    "Battery Charging Power": {
        "name": "Battery Charging Power",
        "unit": UNITS["POWER"],
        "device_class": "power",
        "state_class": "measurement",
        "icon": "mdi:battery-charging",
    },
    # The counterpart of the one above, reported beside it rather than as a
    # sign on one figure: devcode 6400 sends both, and on that capture the
    # charge power read 0 W while the discharge power read 526 W (#115).
    "Battery Discharge Power": {
        "name": "Battery Discharge Power",
        "unit": UNITS["POWER"],
        "device_class": "power",
        "state_class": "measurement",
        "icon": "mdi:battery-arrow-down",
    },
    "Daily Mains Charge Ah": {
        "name": "Daily Mains Charge Ah",
        "unit": "Ah",
        "state_class": "total_increasing",
        "icon": "mdi:battery-charging",
    },
    "Accumulated Mains Charge Ah": {
        "name": "Accumulated Mains Charge Ah",
        "unit": "Ah",
        "state_class": "total_increasing",
        "icon": "mdi:battery-charging",
    },
    # The sum of the three output phase voltages, which is what devcode 2548
    # reports beside them: 690.1 V against 230.0, 230.0 and 230.1. It is not
    # an output voltage, so it is diagnostic rather than a measurement anyone
    # should read as one.
    "Total Output Voltage": {
        "name": "Total Output Voltage",
        "unit": UNITS["VOLTAGE"],
        "device_class": "voltage",
        "state_class": "measurement",
        "entity_category": "diagnostic",
        "icon": "mdi:flash",
    },
    "PV Charge Power": {
        "name": "PV Charge Power",
        "unit": UNITS["POWER"],
        "device_class": "power",
        "state_class": "measurement",
        "icon": "mdi:solar-power",
    },
    "PV Total Charger Power": {
        "name": "PV Total Charger Power",
        "unit": UNITS["POWER"],
        "device_class": "power",
        "state_class": "measurement",
        "icon": "mdi:solar-power",
    },
    "PV1 Charger Power": {
        "name": "PV1 Charger Power",
        "unit": UNITS["POWER"],
        "device_class": "power",
        "state_class": "measurement",
        "icon": "mdi:solar-power",
    },
    "PV2 Charger Power": {
        "name": "PV2 Charger Power",
        "unit": UNITS["POWER"],
        "device_class": "power",
        "state_class": "measurement",
        "icon": "mdi:solar-power",
    },
    "PGrid": {
        "name": "Grid Active Power",
        "unit": UNITS["POWER"],
        "device_class": "power",
        "state_class": "measurement",
        "icon": "mdi:transmission-tower",
    },
    "PLoad": {
        "name": "Load Power",
        "unit": UNITS["POWER"],
        "device_class": "power",
        "state_class": "measurement",
        "icon": "mdi:flash",
    },
    "PInverter": {
        "name": "Inverter Power",
        "unit": UNITS["POWER"],
        "device_class": "power",
        "state_class": "measurement",
        "icon": "mdi:flash",
    },
    "batt power": {
        "name": "Battery Power",
        "unit": UNITS["POWER"],
        "device_class": "power",
        "state_class": "measurement",
        "icon": "mdi:battery",
    },
    "AC charging current": {
        "name": "AC Charging Current",
        "unit": UNITS["CURRENT"],
        "device_class": "current",
        "state_class": "measurement",
        "icon": "mdi:current-ac",
    },
    "PV charging current": {
        "name": "PV Charging Current",
        "unit": UNITS["CURRENT"],
        "device_class": "current",
        "state_class": "measurement",
        "icon": "mdi:current-ac",
    },
    "Output Voltage Setting": {
        "name": "Output Voltage Setting",
        "unit": UNITS["VOLTAGE"],
        "device_class": "voltage",
        "state_class": "measurement",
        "icon": "mdi:cog",
        "entity_category": "diagnostic",
    },
    # The plant-summary endpoint's own figure for the inverter's AC output,
    # which is not the array's production: a Maxsky EM11000 reported it at
    # 1.878 kW at night, charging from the grid, with both strings at 0 W and
    # the vendor's own load_active_power at 1.786 kW (#75). It was published
    # as "Total PV Power" until 3.0.0.
    "outpower": {
        "name": "Inverter Output Power",
        "unit": UNITS["POWER_KW"],
        "device_class": "power",
        "state_class": "measurement",
        "icon": "mdi:flash",
    },
    "energyToday": {
        "name": "Energy Today",
        "unit": UNITS["ENERGY"],
        "device_class": "energy",
        "state_class": "total_increasing",
        "icon": "mdi:flash",
    },
    "energyTotal": {
        "name": "Energy Total",
        "unit": UNITS["ENERGY"],
        "device_class": "energy",
        "state_class": "total_increasing",
        "icon": "mdi:flash",
    },
    "Energy Today": {
        "name": "Energy Today",
        "unit": UNITS["ENERGY"],
        "device_class": "energy",
        "state_class": "total_increasing",
        "icon": "mdi:solar-power",
    },
    "Energy Total": {
        "name": "Energy Total",
        "unit": UNITS["ENERGY"],
        "device_class": "energy",
        "state_class": "total_increasing",
        "icon": "mdi:solar-power",
    },
    "Energy Month": {
        "name": "Energy Month",
        "unit": UNITS["ENERGY"],
        "device_class": "energy",
        "state_class": "total_increasing",
        "icon": "mdi:solar-power",
    },
    "Energy Year": {
        "name": "Energy Year",
        "unit": UNITS["ENERGY"],
        "device_class": "energy",
        "state_class": "total_increasing",
        "icon": "mdi:solar-power",
    },
    "Battery Energy Today (Charge)": {
        "name": "Battery Energy Today (Charge)",
        "unit": UNITS["ENERGY"],
        "device_class": "energy",
        "state_class": "total_increasing",
        "icon": "mdi:battery-plus",
    },
    "Battery Energy Today (Discharge)": {
        "name": "Battery Energy Today (Discharge)",
        "unit": UNITS["ENERGY"],
        "device_class": "energy",
        "state_class": "total_increasing",
        "icon": "mdi:battery-minus",
    },
    "Battery Energy Total (Charge)": {
        "name": "Battery Energy Total (Charge)",
        "unit": UNITS["ENERGY"],
        "device_class": "energy",
        # Devices such as SRNE SR-EOV24 report occasional decreases,
        # so treat as measurement to avoid HA Recorder warnings (issue #3).
        "state_class": "measurement",
        "icon": "mdi:battery-plus",
    },
    "Battery Energy Total (Discharge)": {
        "name": "Battery Energy Total (Discharge)",
        "unit": UNITS["ENERGY"],
        "device_class": "energy",
        "state_class": "measurement",
        "icon": "mdi:battery-minus",
    },
    "PV Cumulative Power Generation": {
        "name": "PV Cumulative Energy",
        "unit": UNITS["ENERGY"],
        "device_class": "energy",
        "state_class": "total_increasing",
        "icon": "mdi:solar-power",
    },
    "Accumulated Load Power": {
        "name": "Accumulated Load Energy",
        "unit": UNITS["ENERGY"],
        "device_class": "energy",
        "state_class": "total_increasing",
        "icon": "mdi:home-lightning-bolt",
    },
    "Accumulated Mains Load Energy": {
        "name": "Accumulated Mains Load Energy",
        "unit": UNITS["ENERGY"],
        "device_class": "energy",
        "state_class": "total_increasing",
        "icon": "mdi:transmission-tower-import",
    },
    "Accumulated Self_Use Power": {
        "name": "Accumulated Self-Use Energy",
        "unit": UNITS["ENERGY"],
        "device_class": "energy",
        "state_class": "total_increasing",
        "icon": "mdi:solar-power",
    },
    "Accumulated Sell Power": {
        "name": "Accumulated Sell Energy",
        "unit": UNITS["ENERGY"],
        "device_class": "energy",
        "state_class": "total_increasing",
        "icon": "mdi:transmission-tower-export",
    },
    # The share of the exported lifetime counter that came from the array,
    # which devcode 2500 reports beside "Accumulated Sell Power" (#91). Both
    # read 58 kWh in the committed download, so they may well be the same
    # register under two spellings, but one capture of an equal figure cannot
    # show that: on a system exporting only solar they agree whether or not
    # they are the same counter. It gets its own sensor rather than being
    # mapped onto the one beside it, because a mapping would silently publish
    # whichever of the two the merge preferred if they ever diverged.
    "Accumulated PV Sell Power": {
        "name": "Accumulated PV Sell Energy",
        "unit": UNITS["ENERGY"],
        "device_class": "energy",
        "state_class": "total_increasing",
        "icon": "mdi:transmission-tower-export",
    },
    "accumulated buy power": {
        "name": "Accumulated Buy Energy",
        "unit": UNITS["ENERGY"],
        "device_class": "energy",
        "state_class": "total_increasing",
        "icon": "mdi:transmission-tower-import",
    },
    "accumulated charger power": {
        "name": "Accumulated Charge Energy",
        "unit": UNITS["ENERGY"],
        "device_class": "energy",
        "state_class": "total_increasing",
        "icon": "mdi:battery-charging",
    },
    "accumulated discharger power": {
        "name": "Accumulated Discharge Energy",
        "unit": UNITS["ENERGY"],
        "device_class": "energy",
        "state_class": "total_increasing",
        "icon": "mdi:battery-arrow-down",
    },
    "Accumulated Battery Charge Ah": {
        "name": "Accumulated Battery Charge Ah",
        "unit": "Ah",
        "state_class": "total_increasing",
        "icon": "mdi:battery-plus",
    },
    "Accumulated Battery Discharge Ah": {
        "name": "Accumulated Battery Discharge Ah",
        "unit": "Ah",
        "state_class": "total_increasing",
        "icon": "mdi:battery-minus",
    },
    "Daily Battery Charge Ah": {
        "name": "Daily Battery Charge Ah",
        "unit": "Ah",
        "state_class": "total_increasing",
        "icon": "mdi:battery-plus",
    },
    "Daily Battery Discharge Ah": {
        "name": "Daily Battery Discharge Ah",
        "unit": "Ah",
        "state_class": "total_increasing",
        "icon": "mdi:battery-minus",
    },
    # Our own clock, not the vendor's. The platform answers
    # queryDeviceLastData with the reading it stored before a collector went
    # quiet, so a successful refresh is no evidence that the numbers are
    # current, and the only thing in the payload that moves is its own
    # Timestamp - whose timezone this integration deliberately does not assume
    # (#78). This sensor therefore carries when the integration first saw the
    # reading the device is reporting now, measured here, so an automation can
    # gate on an age of its own choosing without any existing entity's
    # availability being touched. Confirmed on hardware: a collector taken off
    # the network held its stored Timestamp for the whole outage and advanced
    # it on reconnect.
    "Last Reading Received": {
        "name": "Last Reading Received",
        "unit": "",
        "device_class": "timestamp",
        "icon": "mdi:clock-check-outline",
        "entity_category": "diagnostic",
    },
    "Software version": {
        "name": "Software Version",
        "unit": "",
        "icon": "mdi:chip",
        "entity_category": "diagnostic",
    },
    # A grid-tie inverter reports its own status text rather than the operating
    # mode enum the battery inverters use, so it is not an enum sensor.
    "Inverter Status": {
        "name": "Inverter Status",
        "unit": "",
        "icon": "mdi:information-outline",
    },
    # Per-subsystem status texts, first reported on devcode 2477 (#61). A
    # collector sends them without a unit and each names a state rather than
    # measuring one ("PV Undervoltage", "Load On (Normal)"), so they are plain
    # text sensors like Inverter Status above: no report carries a vendor's
    # full set of strings for a field, and an enum would mark the rest invalid.
    # A devcode whose own spelling differs maps onto these in its own profile,
    # as 2477 maps its "Mains Status" onto Grid Status.
    "Battery Status": {
        "name": "Battery Status",
        "unit": "",
        "icon": "mdi:battery-heart-variant",
    },
    "PV Status": {
        "name": "PV Status",
        "unit": "",
        "icon": "mdi:solar-power-variant",
    },
    "Grid Status": {
        "name": "Grid Status",
        "unit": "",
        "icon": "mdi:transmission-tower",
    },
    "Load Status": {
        "name": "Load Status",
        "unit": "",
        "icon": "mdi:power-plug",
    },
    "Line Flow": {
        "name": "Line Flow",
        "unit": "",
        "icon": "mdi:transmission-tower",
    },
    "Battery Flow": {
        "name": "Battery Flow",
        "unit": "",
        "icon": "mdi:battery",
    },
    "Load Connection Permission": {
        "name": "Load Connection Permission",
        "unit": "",
        "icon": "mdi:power-plug",
    },
    "PV MPPT Flow": {
        "name": "PV MPPT Flow",
        "unit": "",
        "icon": "mdi:solar-power-variant",
    },
    "Grid Reconnect Waiting Time": {
        "name": "Grid Reconnect Waiting Time",
        "unit": "s",
        "device_class": "duration",
        "state_class": "measurement",
        "icon": "mdi:timer-sand",
        "entity_category": "diagnostic",
    },
    "Operating Time": {
        "name": "Operating Time",
        "unit": "h",
        "device_class": "duration",
        "state_class": "total_increasing",
        "icon": "mdi:clock-outline",
    },
    "rated power": {
        "name": "Rated Power",
        "unit": UNITS["POWER"],
        "device_class": "power",
        "state_class": "measurement",
        "icon": "mdi:flash",
        "entity_category": "diagnostic",
    },
    # Nameplate ratings devcode 2452 reports beside its telemetry (#53). They
    # are facts about the hardware rather than settings, so they are sensors,
    # and diagnostic ones because they never change.
    "rated current": {
        "name": "Rated Current",
        "unit": UNITS["CURRENT"],
        "device_class": "current",
        "state_class": "measurement",
        "icon": "mdi:flash",
        "entity_category": "diagnostic",
    },
    "rated frequency": {
        "name": "Rated Frequency",
        "unit": UNITS["FREQUENCY"],
        "device_class": "frequency",
        "state_class": "measurement",
        "icon": "mdi:flash",
        "entity_category": "diagnostic",
    },
    "rated apparent power": {
        "name": "Rated Apparent Power",
        "unit": UNITS["APPARENT_POWER"],
        "state_class": "measurement",
        "icon": "mdi:flash",
        "entity_category": "diagnostic",
    },
    "battery rated voltage": {
        "name": "Battery Rated Voltage",
        "unit": UNITS["VOLTAGE"],
        "device_class": "voltage",
        "state_class": "measurement",
        "icon": "mdi:battery",
        "entity_category": "diagnostic",
    },
    "grid rated current": {
        "name": "Grid Rated Current",
        "unit": UNITS["CURRENT"],
        "device_class": "current",
        "state_class": "measurement",
        "icon": "mdi:transmission-tower",
        "entity_category": "diagnostic",
    },
    "grid rated voltage": {
        "name": "Grid Rated Voltage",
        "unit": UNITS["VOLTAGE"],
        "device_class": "voltage",
        "state_class": "measurement",
        "icon": "mdi:transmission-tower",
        "entity_category": "diagnostic",
    },
    "rated voltage": {
        "name": "Rated Voltage",
        "unit": UNITS["VOLTAGE"],
        "device_class": "voltage",
        "state_class": "measurement",
        "icon": "mdi:flash",
        "entity_category": "diagnostic",
    },
    "charger work enable": {
        "name": "Charger Work Enable",
        "unit": "",
        "device_class": "enum",
        "options": ["ON", "OFF"],
        "icon": "mdi:toggle-switch",
        "entity_category": "diagnostic",
    },
    "Output priority": {
        "name": "Output Priority",
        "unit": "",
        "device_class": "enum",
        "options": OUTPUT_PRIORITIES,
        "icon": "mdi:electric-switch",
        "entity_category": "diagnostic",
    },
    "Charger Source Priority": {
        "name": "Charger Source Priority",
        "unit": "",
        "device_class": "enum",
        "options": CHARGER_PRIORITIES,
        "icon": "mdi:battery-charging",
        "entity_category": "diagnostic",
    },
    # Readings first reported on devcode 6489, a JSD Solar hybrid behind an
    # Eybond collector (#66). Each is live telemetry the collector labels with
    # a unit and none of them had a canonical key, so every one of them was
    # being dropped in silence.
    "Output Current Percentage": {
        "name": "Output Current Percentage",
        "unit": UNITS["PERCENTAGE"],
        "state_class": "measurement",
        "icon": "mdi:gauge",
    },
    # What the solar charge controller measures the battery at, which Axpert
    # hardware reports beside the inverter's own battery voltage and which can
    # differ from it while charging (devcode 2451, #74).
    "Battery Voltage From SCC": {
        "name": "Battery Voltage From SCC",
        "unit": UNITS["VOLTAGE"],
        "device_class": "voltage",
        "state_class": "measurement",
        "icon": "mdi:solar-power",
    },
    "Battery Charging Voltage": {
        "name": "Battery Charging Voltage",
        "unit": UNITS["VOLTAGE"],
        "device_class": "voltage",
        "state_class": "measurement",
        "icon": "mdi:battery-charging",
    },
    "Output Half Wave Apparent Power": {
        "name": "Output Half Wave Apparent Power",
        "unit": UNITS["APPARENT_POWER"],
        "state_class": "measurement",
        "icon": "mdi:sine-wave",
        "entity_category": "diagnostic",
    },
    "Fan Speed": {
        "name": "Fan Speed",
        "unit": UNITS["PERCENTAGE"],
        "state_class": "measurement",
        "icon": "mdi:fan",
        "entity_category": "diagnostic",
    },
    # The daily counterparts of Accumulated Mains Load Energy and Accumulated
    # Load Energy above, as Daily Battery Charge Ah is of the accumulated one.
    "Daily Mains Load Energy": {
        "name": "Daily Mains Load Energy",
        "unit": UNITS["ENERGY"],
        "device_class": "energy",
        "state_class": "total_increasing",
        "icon": "mdi:transmission-tower-import",
    },
    "Daily Load Energy": {
        "name": "Daily Load Energy",
        "unit": UNITS["ENERGY"],
        "device_class": "energy",
        "state_class": "total_increasing",
        "icon": "mdi:home-lightning-bolt",
    },
    "Monthly Load Energy": {
        "name": "Monthly Load Energy",
        "unit": UNITS["ENERGY"],
        "device_class": "energy",
        "state_class": "total_increasing",
        "icon": "mdi:home-lightning-bolt",
    },
    "Yearly Load Energy": {
        "name": "Yearly Load Energy",
        "unit": UNITS["ENERGY"],
        "device_class": "energy",
        "state_class": "total_increasing",
        "icon": "mdi:home-lightning-bolt",
    },
    # The monthly and yearly counterparts of the battery pair above, and the
    # four grid counters, all reported by devcode 6400 beside the lifetime
    # keys they roll into (#115). A period counter and a lifetime counter are
    # separate registers on this collector - the day's figure is not the
    # lifetime figure since midnight - so each gets its own sensor rather than
    # being derived from another.
    "Battery Energy Month (Charge)": {
        "name": "Battery Energy Month (Charge)",
        "unit": UNITS["ENERGY"],
        "device_class": "energy",
        "state_class": "total_increasing",
        "icon": "mdi:battery-plus",
    },
    "Battery Energy Year (Charge)": {
        "name": "Battery Energy Year (Charge)",
        "unit": UNITS["ENERGY"],
        "device_class": "energy",
        "state_class": "total_increasing",
        "icon": "mdi:battery-plus",
    },
    "Battery Energy Month (Discharge)": {
        "name": "Battery Energy Month (Discharge)",
        "unit": UNITS["ENERGY"],
        "device_class": "energy",
        "state_class": "total_increasing",
        "icon": "mdi:battery-minus",
    },
    "Battery Energy Year (Discharge)": {
        "name": "Battery Energy Year (Discharge)",
        "unit": UNITS["ENERGY"],
        "device_class": "energy",
        "state_class": "total_increasing",
        "icon": "mdi:battery-minus",
    },
    "Grid Energy Today (Import)": {
        "name": "Grid Energy Today (Import)",
        "unit": UNITS["ENERGY"],
        "device_class": "energy",
        "state_class": "total_increasing",
        "icon": "mdi:transmission-tower-import",
    },
    "Grid Energy Month (Import)": {
        "name": "Grid Energy Month (Import)",
        "unit": UNITS["ENERGY"],
        "device_class": "energy",
        "state_class": "total_increasing",
        "icon": "mdi:transmission-tower-import",
    },
    "Grid Energy Year (Import)": {
        "name": "Grid Energy Year (Import)",
        "unit": UNITS["ENERGY"],
        "device_class": "energy",
        "state_class": "total_increasing",
        "icon": "mdi:transmission-tower-import",
    },
    "Grid Energy Today (Export)": {
        "name": "Grid Energy Today (Export)",
        "unit": UNITS["ENERGY"],
        "device_class": "energy",
        "state_class": "total_increasing",
        "icon": "mdi:transmission-tower-export",
    },
    "Grid Energy Month (Export)": {
        "name": "Grid Energy Month (Export)",
        "unit": UNITS["ENERGY"],
        "device_class": "energy",
        "state_class": "total_increasing",
        "icon": "mdi:transmission-tower-export",
    },
    "Grid Energy Year (Export)": {
        "name": "Grid Energy Year (Export)",
        "unit": UNITS["ENERGY"],
        "device_class": "energy",
        "state_class": "total_increasing",
        "icon": "mdi:transmission-tower-export",
    },
    "Reported Stored Energy Counter": {
        "name": "Reported Stored Energy Counter",
        "unit": UNITS["ENERGY"],
        "device_class": "energy",
        "entity_category": "diagnostic",
        "icon": "mdi:counter",
    },
    # A text sensor for the same reason as the status readings above: the
    # charger names its stage ("Stop charging", "Discharge soft start") and no
    # report carries the vendor's full set of strings, which an enum would
    # need in order not to mark the rest invalid.
    "Charge Mode": {
        "name": "Charge Mode",
        "unit": "",
        "icon": "mdi:battery-charging-medium",
    },
    # What a battery's own BMS reports about itself, beside the inverter's
    # measurements of the same pack. The two limits are the BMS telling the
    # inverter what it will accept, not inverter settings, so they are
    # diagnostic sensors rather than controls.
    "BMS Remaining Capacity": {
        "name": "BMS Remaining Capacity",
        "unit": "Ah",
        "state_class": "measurement",
        "icon": "mdi:battery-70",
    },
    "BMS Rated Capacity": {
        "name": "BMS Rated Capacity",
        "unit": "Ah",
        "state_class": "measurement",
        "icon": "mdi:battery",
        "entity_category": "diagnostic",
    },
    "BMS Max Charge Current": {
        "name": "BMS Max Charge Current",
        "unit": UNITS["CURRENT"],
        "device_class": "current",
        "state_class": "measurement",
        "icon": "mdi:battery-charging",
        "entity_category": "diagnostic",
    },
    "BMS CV Point Voltage": {
        "name": "BMS CV Point Voltage",
        "unit": UNITS["VOLTAGE"],
        "device_class": "voltage",
        "state_class": "measurement",
        "icon": "mdi:battery-charging",
        "entity_category": "diagnostic",
    },
    "BMS State of Health": {
        "name": "BMS State of Health",
        "unit": UNITS["PERCENTAGE"],
        "state_class": "measurement",
        "icon": "mdi:battery-heart-variant",
        "entity_category": "diagnostic",
    },
    # What the charge controller reports about itself, beside the inverter's
    # own measurements. On an all-in-one the two can disagree, so neither is
    # published as the other (#82).
    "MPPT Battery Voltage": {
        "name": "MPPT Battery Voltage",
        "unit": UNITS["VOLTAGE"],
        "device_class": "voltage",
        "state_class": "measurement",
        "icon": "mdi:solar-power",
        "entity_category": "diagnostic",
    },
    "MPPT Discharge Current": {
        "name": "MPPT Discharge Current",
        "unit": UNITS["CURRENT"],
        "device_class": "current",
        "state_class": "measurement",
        "icon": "mdi:solar-power",
    },
    "Controller Max Charging Current": {
        "name": "Controller Max Charging Current",
        "unit": UNITS["CURRENT"],
        "device_class": "current",
        "state_class": "measurement",
        "icon": "mdi:battery-charging",
        "entity_category": "diagnostic",
    },
    # Readings first reported on devcode 567, a 10 kW three-phase on-grid
    # inverter with four trackers and twenty strings, reported through
    # ShineMonitor (#89). Each carries a unit and none of them had a canonical
    # key, so all of them were being dropped in silence.
    #
    # A line-to-line voltage is not a phase voltage: this unit reports 404 V
    # between phases on a 400 V system, and mapping that onto one of the
    # Grid L1/L2/L3 Voltage sensors would publish it under a name that means
    # something else.
    "Grid L1-L2 Voltage": {
        "name": "Grid L1-L2 Voltage",
        "unit": UNITS["VOLTAGE"],
        "device_class": "voltage",
        "state_class": "measurement",
        "icon": "mdi:transmission-tower",
    },
    "Grid L2-L3 Voltage": {
        "name": "Grid L2-L3 Voltage",
        "unit": UNITS["VOLTAGE"],
        "device_class": "voltage",
        "state_class": "measurement",
        "icon": "mdi:transmission-tower",
    },
    "Grid L3-L1 Voltage": {
        "name": "Grid L3-L1 Voltage",
        "unit": UNITS["VOLTAGE"],
        "device_class": "voltage",
        "state_class": "measurement",
        "icon": "mdi:transmission-tower",
    },
    # The current each phase exports. Grid L1/L2/L3 Voltage existed with no
    # current beside it, and the generic "grid current" is one figure.
    "Grid L1 Current": {
        "name": "Grid L1 Current",
        "unit": UNITS["CURRENT"],
        "device_class": "current",
        "state_class": "measurement",
        "icon": "mdi:transmission-tower",
    },
    "Grid L2 Current": {
        "name": "Grid L2 Current",
        "unit": UNITS["CURRENT"],
        "device_class": "current",
        "state_class": "measurement",
        "icon": "mdi:transmission-tower",
    },
    "Grid L3 Current": {
        "name": "Grid L3 Current",
        "unit": UNITS["CURRENT"],
        "device_class": "current",
        "state_class": "measurement",
        "icon": "mdi:transmission-tower",
    },
    # Readings first reported on devcode 659, a three-phase on-grid inverter
    # with two trackers that measures each phase separately (#92). Devcode
    # 567 is three-phase too and reports one frequency and one total, so
    # these had no key: it is the per-phase breakdown that is new, not the
    # quantities.
    #
    # A frequency per phase, which this collector reports as 50.00, 49.98 and
    # 49.95 against the single "Grid Frequency" key everything else sends.
    "Grid L1 Frequency": {
        "name": "Grid L1 Frequency",
        "unit": UNITS["FREQUENCY"],
        "device_class": "frequency",
        "state_class": "measurement",
        "icon": "mdi:sine-wave",
    },
    "Grid L2 Frequency": {
        "name": "Grid L2 Frequency",
        "unit": UNITS["FREQUENCY"],
        "device_class": "frequency",
        "state_class": "measurement",
        "icon": "mdi:sine-wave",
    },
    "Grid L3 Frequency": {
        "name": "Grid L3 Frequency",
        "unit": UNITS["FREQUENCY"],
        "device_class": "frequency",
        "state_class": "measurement",
        "icon": "mdi:sine-wave",
    },
    # The active power each phase exports, which sums to the figure that
    # reaches Output Power: 333 + 332 + 319 against a reported total of 984.
    "Grid L1 Active Power": {
        "name": "Grid L1 Active Power",
        "unit": UNITS["POWER"],
        "device_class": "power",
        "state_class": "measurement",
        "icon": "mdi:transmission-tower",
    },
    "Grid L2 Active Power": {
        "name": "Grid L2 Active Power",
        "unit": UNITS["POWER"],
        "device_class": "power",
        "state_class": "measurement",
        "icon": "mdi:transmission-tower",
    },
    "Grid L3 Active Power": {
        "name": "Grid L3 Active Power",
        "unit": UNITS["POWER"],
        "device_class": "power",
        "state_class": "measurement",
        "icon": "mdi:transmission-tower",
    },
    # Apparent power per phase, published in volt-amperes although devcode
    # 659 labels it "W". The label is the vendor's mistake and the magnitude
    # is right: 366 VA against 333 W of active power on the same phase, which
    # is the order apparent and active power come in. No unit pair converts
    # W to VA, so the figure is published as it arrives rather than scaled.
    "Grid L1 Apparent Power": {
        "name": "Grid L1 Apparent Power",
        "unit": UNITS["APPARENT_POWER"],
        "device_class": "apparent_power",
        "state_class": "measurement",
        "icon": "mdi:transmission-tower",
    },
    "Grid L2 Apparent Power": {
        "name": "Grid L2 Apparent Power",
        "unit": UNITS["APPARENT_POWER"],
        "device_class": "apparent_power",
        "state_class": "measurement",
        "icon": "mdi:transmission-tower",
    },
    "Grid L3 Apparent Power": {
        "name": "Grid L3 Apparent Power",
        "unit": UNITS["APPARENT_POWER"],
        "device_class": "apparent_power",
        "state_class": "measurement",
        "icon": "mdi:transmission-tower",
    },
    # Insulation to earth measured per tracker rather than once for the
    # array, which is what the single "Insulation Resistance" key from #89
    # holds. Same unit, and no device class covers resistance.
    "PV1 Insulation Resistance": {
        "name": "PV1 Insulation Resistance",
        "unit": "kΩ",
        "state_class": "measurement",
        "icon": "mdi:omega",
        "entity_category": "diagnostic",
    },
    "PV2 Insulation Resistance": {
        "name": "PV2 Insulation Resistance",
        "unit": "kΩ",
        "state_class": "measurement",
        "icon": "mdi:omega",
        "entity_category": "diagnostic",
    },
    # Two heatsinks, reported separately and 11 degrees apart in the
    # download, so neither is the "Inside Temperature" the single-sensor
    # devcodes send.
    "Radiator 1 Temperature": {
        "name": "Radiator 1 Temperature",
        "unit": UNITS["TEMPERATURE"],
        "device_class": "temperature",
        "state_class": "measurement",
        "icon": "mdi:thermometer",
        "entity_category": "diagnostic",
    },
    "Radiator 2 Temperature": {
        "name": "Radiator 2 Temperature",
        "unit": UNITS["TEMPERATURE"],
        "device_class": "temperature",
        "state_class": "measurement",
        "icon": "mdi:thermometer",
        "entity_category": "diagnostic",
    },
    # Whether the inverter restarts itself once its fault clears. Devcode 659
    # answers "Automatically Boot", which is a word and not a fixed set
    # anything here knows, so it is text.
    "Automatic Startup": {
        "name": "Automatic Startup",
        "unit": "",
        "icon": "mdi:restart",
        "entity_category": "diagnostic",
    },
    # Per-tracker DC power. The PV1 and PV2 charger-power sensors are a
    # hybrid's, and a grid-tie inverter has nothing to charge; there was
    # nothing at all for a third and fourth tracker.
    #
    # Named for the tracker rather than "PV1 Power", which is a title devcodes
    # 4743 and 6544 already send: 4743 declares its three in ABSENT_READINGS
    # because the collector reports 0 while the string produces, and a key of
    # that name would have given those installations three sensors reading
    # zero in daylight. The test suite caught it; the lesson is that a new
    # canonical key has to be checked against every committed title before it
    # is named.
    "MPPT1 Power": {
        "name": "MPPT1 Power",
        "unit": UNITS["POWER"],
        "device_class": "power",
        "state_class": "measurement",
        "icon": "mdi:solar-power",
    },
    "MPPT2 Power": {
        "name": "MPPT2 Power",
        "unit": UNITS["POWER"],
        "device_class": "power",
        "state_class": "measurement",
        "icon": "mdi:solar-power",
    },
    "MPPT3 Power": {
        "name": "MPPT3 Power",
        "unit": UNITS["POWER"],
        "device_class": "power",
        "state_class": "measurement",
        "icon": "mdi:solar-power",
    },
    "MPPT4 Power": {
        "name": "MPPT4 Power",
        "unit": UNITS["POWER"],
        "device_class": "power",
        "state_class": "measurement",
        "icon": "mdi:solar-power",
    },
    "Inverter Efficiency": {
        "name": "Inverter Efficiency",
        "unit": UNITS["PERCENTAGE"],
        "state_class": "measurement",
        "icon": "mdi:gauge",
        "entity_category": "diagnostic",
    },
    # The array's insulation to earth, which a grid-tie inverter measures
    # before it connects. Its own unit: no device class covers resistance.
    "Insulation Resistance": {
        "name": "Insulation Resistance",
        "unit": "kΩ",
        "state_class": "measurement",
        "icon": "mdi:omega",
        "entity_category": "diagnostic",
    },
    # Hours generating today, beside the lifetime figure that reaches
    # "Operating Time". The vendor labels both "Hour".
    "Daily Running Time": {
        "name": "Daily Running Time",
        "unit": "h",
        "device_class": "duration",
        "state_class": "total_increasing",
        "icon": "mdi:clock-outline",
    },
    # The inverter's own switch, reported beside the operating state: this
    # unit answers "Stop state" and "On-grid operation", which are words and
    # not a fixed set anything here knows, so it is text.
    "Inverter Switch Status": {
        "name": "Inverter Switch Status",
        "unit": "",
        "icon": "mdi:electric-switch",
        "entity_category": "diagnostic",
    },
    # The vendor's own carbon figure, which it computes from the lifetime
    # generation counter rather than measuring. The unit is read from the
    # arithmetic rather than from the label: devcode 567 labels it "kg" and
    # reported 24.02 in two captures whose lifetime totals were 24095.64 and
    # 24096.62 kWh, and 24096.62 x 0.997 / 1000 = 24.02, so the collector is
    # computing tonnes at the 0.997 kg/kWh factor and labelling them kg. The
    # owner confirmed it against the vendor app, which showed 24024.3 kg of
    # cumulative reduction against 24096.6 kWh generated for that same
    # moment (#89).
    # Published without a state class, so an inferred unit cannot reach
    # long-term statistics; it is derived from a counter already published.
    "CO2 Reduction": {
        "name": "CO2 Reduction",
        "unit": "t",
        "icon": "mdi:molecule-co2",
        "entity_category": "diagnostic",
    },
    # Whether the anti-PID module is running, which is a word too ("Not
    # running").
    "PID Status": {
        "name": "PID Status",
        "unit": "",
        "icon": "mdi:shield-sun",
        "entity_category": "diagnostic",
    },
    # The highest output power reached since midnight, which devcode 752
    # reports beside the live figure: 2232 W against 486 W live (#95). It is
    # the inverter's own daily high-water mark, so nothing already here holds
    # it - Output Power is the instantaneous figure and no counter is a
    # maximum. No other committed download sends a title that normalises to
    # this key.
    #
    # Published without a state class: it steps down to the day's first
    # reading at midnight, which is neither a measurement Home Assistant
    # should average over the day nor a total it may treat as resetting.
    "Today Peak Power": {
        "name": "Today Peak Power",
        "unit": UNITS["POWER"],
        "device_class": "power",
        "icon": "mdi:chart-bell-curve",
    },
}

# Per-string input current, which a multi-tracker grid-tie inverter reports one
# figure at a time: the unit in #89 has twenty strings across four trackers.
# Written as a loop because twenty literal blocks differing in one digit are
# twenty chances to mistype one, and this is the only place in SENSOR_TYPES
# where a reading is numbered that far.
for _string in range(1, 21):
    SENSOR_TYPES[f"String{_string:02d} Current"] = {
        "name": f"String {_string:02d} Current",
        "unit": UNITS["CURRENT"],
        "device_class": "current",
        "state_class": "measurement",
        "icon": "mdi:solar-panel",
    }
del _string

# Binary sensor types from API data points
# Currently empty but structure is in place for future binary sensors
BINARY_SENSOR_TYPES: dict = {}

# Reserved for future diagnostic sensor types
# Not currently used but maintained for future expansion
DIAGNOSTIC_SENSOR_TYPES: dict = {}
