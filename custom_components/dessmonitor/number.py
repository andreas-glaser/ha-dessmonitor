"""Platform for DessMonitor number entities."""

from __future__ import annotations

import logging
import math
import re
from typing import Any, cast

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import DessMonitorDataUpdateCoordinator
from .const import DOMAIN
from .control_values import (
    cloud_control_snapshot,
    control_available,
    control_value,
    find_control_value,
    inverter_value,
    next_write_transport,
)
from .device_support.device_registry import (
    control_enabled_by_default,
    map_control_field,
    temporal_control_kind,
)
from .entity_loader import async_setup_dynamic_entities
from .number_range import compute_range_and_step, is_hint_range_usable
from .support_report import log_unique_id, short_identity
from .utils import (
    async_migrate_control_unique_ids,
    control_entity_suffix,
    create_device_info,
)

_LOGGER = logging.getLogger(__name__)

_NUMBER_WITH_OPTIONAL_UNIT_RE = re.compile(
    r"^\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*[^\d]*$"
)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up DessMonitor number entities based on a config entry."""
    _LOGGER.debug(
        "Setting up DessMonitor number entities for config entry: %s",
        config_entry.entry_id,
    )
    coordinator: DessMonitorDataUpdateCoordinator = hass.data[DOMAIN][
        config_entry.entry_id
    ]
    known_entities: set[str] = set()

    async def _build() -> list[NumberEntity]:
        entities = await _async_build_number_entities(coordinator, known_entities)
        async_migrate_control_unique_ids(hass, config_entry, "number", entities)
        return entities

    await async_setup_dynamic_entities(
        hass,
        config_entry,
        coordinator,
        async_add_entities,
        _build,
        task_name="dessmonitor_number_discovery",
        # The API exposes control values one field at a time. Discover them in
        # the background so dozens of reads cannot delay integration startup.
        defer_initial=True,
    )


async def _async_build_number_entities(
    coordinator: DessMonitorDataUpdateCoordinator,
    known_entities: set[str],
) -> list[NumberEntity]:
    """Build cloud-backed numeric controls not already registered."""

    if not coordinator.data:
        _LOGGER.debug("No coordinator data available; skipping number setup")
        return []

    coordinator_data = cast(dict[str, dict[str, Any]], coordinator.data)
    entities: list[NumberEntity] = []

    for device_sn, raw_device_info in coordinator_data.items():
        device_info = cast(dict[str, Any], raw_device_info)
        device_meta = device_info.get("device", {})
        collector_meta = device_info.get("collector", {})
        pn = collector_meta.get("pn")
        devcode = device_meta.get("devcode")
        devaddr = device_meta.get("devaddr")

        if not pn or devcode is None or devaddr is None:
            _LOGGER.debug(
                "Missing device identity info for %s; skipping controls",
                short_identity(device_sn),
            )
            continue

        controls, current_values = await coordinator.async_get_controls_with_values(
            pn, devcode, devaddr, device_sn
        )

        for name, config in controls.items():
            if config.get("type") != "value":
                continue

            param_id = config.get("id")
            if not param_id:
                continue
            if temporal_control_kind(devcode, param_id) is not None:
                continue
            if _is_non_numeric_setting(current_values.get(param_id)):
                _LOGGER.debug(
                    "Skipping control %s on device %s: it reports %r, which is "
                    "not a number",
                    param_id,
                    short_identity(device_sn),
                    current_values.get(param_id),
                )
                continue

            friendly_name = map_control_field(devcode, name)
            entity_key = f"{device_sn}:{param_id}"
            if entity_key in known_entities:
                continue

            entities.append(
                DessMonitorNumber(
                    coordinator,
                    device_sn,
                    device_meta,
                    collector_meta,
                    friendly_name,
                    name,
                    param_id,
                    current_values.get(param_id),
                    config.get("unit"),
                    config.get("hint"),
                    unique_id_suffix=config.get("unique_id_suffix"),
                )
            )
            known_entities.add(entity_key)

    if entities:
        _LOGGER.info("Adding %d number entities", len(entities))
    return entities


def _is_non_numeric_setting(raw: str | float | None) -> bool:
    """Return True when a value control reports something that is not a number.

    A schedule boundary such as ``"16:32"`` or a calendar string is a real
    setting, but not one a number entity can carry: with no API hint it would
    be published with Home Assistant's default 0-100 range, and a write would
    send ``"50"`` into a field that expects a clock. A devcode whose temporal
    fields are classified routes them to the time and text platforms instead;
    this is the guard for every devcode that is not, including the ones nobody
    has reported yet. An absent or placeholder value is not evidence either
    way, so the control is still published and the write guard covers it.
    """
    return (
        control_value(raw) is not None and DessMonitorNumber._coerce_value(raw) is None
    )


def _format_control_value(value: float) -> str:
    """Serialize a control value the way the official clients send it.

    Home Assistant always hands a float to a number entity, so an integral
    setting would otherwise be written as "30.0". Integer-typed fields such as
    the SOC percentages reject that form while accepting "30" (#49). Genuinely
    fractional values are unchanged.
    """
    number = float(value)
    return str(int(number)) if number.is_integer() else str(number)


class DessMonitorNumber(CoordinatorEntity, NumberEntity):
    """Representation of a DessMonitor number entity."""

    def __init__(
        self,
        coordinator: DessMonitorDataUpdateCoordinator,
        device_sn: str,
        device_meta: dict[str, Any],
        collector_meta: dict[str, Any],
        name: str,
        api_name: str,
        param_id: str,
        initial_value: str | float | None,
        unit: str | None,
        hint: str | None,
        *,
        unique_id_suffix: str | None = None,
    ) -> None:
        """Initialize the number entity."""
        super().__init__(coordinator)
        self._device_sn = device_sn
        self._device_meta = device_meta
        self._collector_meta = collector_meta
        self._param_name = name
        self._api_name = api_name
        self._param_id = param_id
        self._hint = hint
        self._written_through: str | None = None
        self._last_cloud_sample: object = None
        self._last_raw_value = initial_value
        self._value_is_readback = False
        self._attr_native_unit_of_measurement = unit

        # Initialize identity
        device_alias = device_meta.get("alias", "DessMonitor")
        self._attr_name = f"{device_alias} {name}"
        self._attr_unique_id = (
            f"{device_sn}_{unique_id_suffix or control_entity_suffix(name)}"
        )
        self._legacy_unique_id = (
            f"{device_sn}_{unique_id_suffix or control_entity_suffix(api_name)}"
        )
        self._attr_device_info = create_device_info(
            device_sn, device_meta, collector_meta
        )
        self._attr_entity_category = EntityCategory.CONFIG
        self._attr_entity_registry_enabled_default = control_enabled_by_default(
            device_meta.get("devcode"), param_id
        )

        # Parse the current value before evaluating the API range hint.
        current_value = self._coerce_value(initial_value)
        if not is_hint_range_usable(hint, current_value):
            # An uncertain or broad fallback is much easier and safer to use as
            # a text box than as a large slider.
            self._attr_mode = NumberMode.BOX

        if current_value is not None:
            self._attr_native_value = current_value
        elif initial_value is not None:
            _LOGGER.warning(
                "Could not convert initial value '%s' to float for %s",
                initial_value,
                log_unique_id(self._attr_unique_id, self._device_sn),
            )

        self._apply_range_and_step(hint, current_value)

    @property
    def legacy_unique_id(self) -> str:
        """Return the unique id this control carried before its name changed."""
        return self._legacy_unique_id

    @property
    def available(self) -> bool:
        """Follow the local link where it is this control's only transport."""
        return super().available and control_available(
            self.coordinator, self._device_sn, self._param_id
        )

    @property
    def extra_state_attributes(self) -> dict[str, str]:
        status = "last_known"
        if self.native_value is None:
            status = (
                "unsupported_format"
                if control_value(self._last_raw_value) is not None
                else "not_loaded"
            )
        return {
            "control_transport": self._written_through
            or next_write_transport(
                self.coordinator,
                self._device_sn,
                self._param_id,
                None if self.native_value is None else str(self.native_value),
            ),
            "value_status": status,
        }

    @staticmethod
    def _coerce_value(raw: str | float | None) -> float | None:
        """Parse a control value (e.g. '57.6V') into a float, or None."""
        if raw is None:
            return None
        match = _NUMBER_WITH_OPTIONAL_UNIT_RE.match(str(raw))
        if not match:
            return None
        try:
            value = float(match.group(1))
        except (ValueError, TypeError):
            return None
        return value if math.isfinite(value) else None

    def _apply_range_and_step(self, hint: str | None, value: float | None) -> None:
        """Set min/max/step from the API hint, unit, and current value."""
        lo, hi, step = compute_range_and_step(
            self._attr_native_unit_of_measurement,
            hint,
            value,
        )
        if lo is not None:
            self._attr_native_min_value = lo
        if hi is not None:
            self._attr_native_max_value = hi
        self._attr_native_step = step

    def _value_from_coordinator(self) -> float | None:
        """Read this control from the regular polled device payload when present."""
        held = self._value_is_readback
        self._value_is_readback = False
        coordinator = cast(DessMonitorDataUpdateCoordinator, self.coordinator)
        stamp, points = cloud_control_snapshot(coordinator, self._device_sn)
        confirmed = getattr(coordinator, "confirmed_write", None)
        if confirmed is not None:
            written = control_value(confirmed(self._device_sn, self._param_id))
            if written is not None:
                self._last_cloud_sample = stamp
                self._last_raw_value = written
                return self._coerce_value(written)
        # The inverter's own read-back is ahead of the cloud's value and is
        # deliberately not cached - see ``control_readback``. When the local
        # link drops, it stands until the cloud has something newer.
        readback = inverter_value(coordinator, self._device_sn, self._param_id)
        if readback is not None or (held and stamp == self._last_cloud_sample):
            self._last_cloud_sample = stamp
            self._value_is_readback = True
            if readback is not None:
                self._last_raw_value = readback
            return self._coerce_value(readback)
        if stamp != self._last_cloud_sample:
            self._last_cloud_sample = stamp
            raw = find_control_value(points, self._api_name, self._param_name)
            if raw is not None:
                self._last_raw_value = raw
            value = self._coerce_value(raw)
            if value is not None:
                return value
        raw = control_value(
            coordinator.ctrl_value_cache.get(self._device_sn, {}).get(self._param_id)
        )
        if raw is not None:
            self._last_raw_value = raw
        return self._coerce_value(raw)

    def _expand_range_to_include(self, value: float) -> None:
        """Expand a heuristic range when a newly polled value falls outside it."""
        current_min = getattr(self, "_attr_native_min_value", None)
        current_max = getattr(self, "_attr_native_max_value", None)
        if (current_min is None or value >= current_min) and (
            current_max is None or value <= current_max
        ):
            return

        new_min, new_max, _ = compute_range_and_step(
            self._attr_native_unit_of_measurement, self._hint, value
        )
        if new_min is not None:
            self._attr_native_min_value = (
                new_min if current_min is None else min(current_min, new_min)
            )
        if new_max is not None:
            self._attr_native_max_value = (
                new_max if current_max is None else max(current_max, new_max)
            )

    @callback
    def _handle_coordinator_update(self) -> None:
        """Refresh controls also exposed in the normal polled payload."""
        value = self._value_from_coordinator()
        if value is not None:
            self._attr_native_value = value
            if not is_hint_range_usable(self._hint, value):
                self._attr_mode = NumberMode.BOX
            self._expand_range_to_include(value)

            coordinator = cast(DessMonitorDataUpdateCoordinator, self.coordinator)
            if (
                not self._value_is_readback
                and self._device_sn in coordinator.ctrl_value_cache
            ):
                cached = coordinator.ctrl_value_cache[self._device_sn]
                if self._coerce_value(cached.get(self._param_id)) != value:
                    cached[self._param_id] = _format_control_value(value)

        super()._handle_coordinator_update()

    async def async_set_native_value(self, value: float) -> None:
        """Update the current value."""
        if not math.isfinite(value):
            raise ValueError("Control value must be a finite number")
        if _is_non_numeric_setting(self._last_raw_value):
            # Reached when the value arrived after this entity was built. The
            # API accepts a malformed setting silently (#49), so refuse here.
            raise ValueError(
                f"{self._param_name} reports {self._last_raw_value!r}, which is "
                "not a number; this control cannot be written as one"
            )

        _LOGGER.debug(
            "Setting %s to %s",
            log_unique_id(self._attr_unique_id, self._device_sn),
            value,
        )

        coordinator = cast(DessMonitorDataUpdateCoordinator, self.coordinator)
        serialized = _format_control_value(value)

        try:
            result = await coordinator.async_set_control_value(
                self._device_sn,
                self._param_id,
                serialized,
                control_name=self._param_name,
            )
            # A verified write reports what the device now says the setting
            # is, which is the value to show; an unverified one can only
            # report what was sent.
            written = self._coerce_value(result.value)
            self._attr_native_value = written if written is not None else value
            self._written_through = result.transport
            self._value_is_readback = False
            self._last_cloud_sample = cloud_control_snapshot(
                coordinator, self._device_sn
            )[0]
            self.async_write_ha_state()
        except Exception as err:
            _LOGGER.error(
                "Failed to set value for %s: %s",
                log_unique_id(self._attr_unique_id, self._device_sn),
                err,
            )
            raise
