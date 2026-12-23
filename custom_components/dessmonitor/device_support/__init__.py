"""Device support module for DessMonitor integration.

This module provides devcode-specific mappings and transformations for different
data collector models. Each supported device type has its own configuration file.

To add support for a new devcode:
1. Create a new file: devcode_XXXX.py (e.g., devcode_2341.py)
2. Follow the template structure in devcode_2376.py
3. Import and register in device_registry.py
"""

from __future__ import annotations

from .device_registry import (
    absent_reading_reason,
    apply_devcode_transformations,
    control_enabled_by_default,
    control_value_reading,
    devcode_has_temporal_controls,
    get_all_charger_priorities,
    get_all_operating_modes,
    get_all_output_priorities,
    get_device_model_name,
    get_parameter_sensor_names,
    get_sensor_display_name_override,
    get_supported_devcodes,
    is_absent_reading,
    is_devcode_supported,
    is_setting_reading,
    local_control_options,
    local_control_setting,
    local_only_settings,
    map_charger_priority,
    map_operating_mode,
    map_output_priority,
    map_sensor_title,
    needs_parameter_fetch,
    temporal_control_kind,
)

__all__ = [
    "absent_reading_reason",
    "apply_devcode_transformations",
    "control_enabled_by_default",
    "devcode_has_temporal_controls",
    "get_all_charger_priorities",
    "get_all_operating_modes",
    "get_all_output_priorities",
    "get_device_model_name",
    "get_parameter_sensor_names",
    "get_supported_devcodes",
    "is_absent_reading",
    "is_devcode_supported",
    "control_value_reading",
    "is_setting_reading",
    "local_control_options",
    "local_control_setting",
    "local_only_settings",
    "map_charger_priority",
    "map_operating_mode",
    "map_output_priority",
    "get_sensor_display_name_override",
    "map_sensor_title",
    "needs_parameter_fetch",
    "temporal_control_kind",
]
