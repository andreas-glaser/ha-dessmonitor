"""Platform for DessMonitor button entities."""

from __future__ import annotations

import logging
from typing import Any, cast

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import DessMonitorDataUpdateCoordinator
from .const import DOMAIN
from .device_support.device_registry import (
    control_enabled_by_default,
    map_control_field,
)
from .entity_loader import async_setup_dynamic_entities
from .support_report import log_unique_id
from .utils import (
    async_migrate_control_unique_ids,
    control_entity_suffix,
    create_device_info,
)

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up DessMonitor button entities based on a config entry."""
    coordinator: DessMonitorDataUpdateCoordinator = hass.data[DOMAIN][
        config_entry.entry_id
    ]
    known_entities: set[str] = set()

    async def _build() -> list[ButtonEntity]:
        entities = await _async_build_button_entities(coordinator, known_entities)
        async_migrate_control_unique_ids(hass, config_entry, "button", entities)
        _disable_replaced_selects(hass, config_entry, entities)
        return list(entities)

    await async_setup_dynamic_entities(
        hass,
        config_entry,
        coordinator,
        async_add_entities,
        _build,
        task_name="dessmonitor_button_discovery",
        # The API exposes control values one field at a time. Discover them in
        # the background so dozens of reads cannot delay integration startup.
        defer_initial=True,
    )


def _disable_replaced_selects(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    buttons: list[DessMonitorButton],
) -> None:
    """Hide legacy one-option selects now represented by action buttons."""
    registry = er.async_get(hass)
    for button in buttons:
        # A select registered before the action became a button may sit under
        # either identity, depending on whether the field has since been renamed.
        for unique_id in (button.unique_id, button.legacy_unique_id):
            if not unique_id:
                continue
            entity_id = registry.async_get_entity_id("select", DOMAIN, unique_id)
            if entity_id is None:
                continue
            entry = registry.async_get(entity_id)
            if entry is None or entry.config_entry_id != config_entry.entry_id:
                continue
            if entry.disabled_by is None:
                registry.async_update_entity(
                    entity_id, disabled_by=er.RegistryEntryDisabler.INTEGRATION
                )
                _LOGGER.info("Disabled replaced legacy entity %s", entity_id)


async def _async_build_button_entities(
    coordinator: DessMonitorDataUpdateCoordinator,
    known_entities: set[str],
) -> list[DessMonitorButton]:
    """Build cloud-backed action buttons not already registered."""

    if not coordinator.data:
        return []

    coordinator_data = cast(dict[str, dict[str, Any]], coordinator.data)
    entities: list[DessMonitorButton] = []

    for device_sn, raw_device_info in coordinator_data.items():
        device_info = cast(dict[str, Any], raw_device_info)
        device_meta = device_info.get("device", {})
        collector_meta = device_info.get("collector", {})
        pn = collector_meta.get("pn")
        devcode = device_meta.get("devcode")
        devaddr = device_meta.get("devaddr")

        if not pn or devcode is None or devaddr is None:
            continue

        controls, _ = await coordinator.async_get_controls_with_values(
            pn, devcode, devaddr, device_sn
        )

        for name, config in controls.items():
            if config.get("type") != "options":
                continue

            options_map = config.get("options", {})
            if len(options_map) != 1:
                continue

            param_id = config.get("id")
            if not param_id:
                continue

            api_value = next(iter(options_map.keys()))
            friendly_name = map_control_field(devcode, name)
            entity_key = f"{device_sn}:{param_id}"
            if entity_key in known_entities:
                continue

            entities.append(
                DessMonitorButton(
                    coordinator,
                    device_sn,
                    device_meta,
                    collector_meta,
                    friendly_name,
                    name,
                    param_id,
                    api_value,
                )
            )
            known_entities.add(entity_key)

    if entities:
        _LOGGER.info("Adding %d button entities", len(entities))
    return entities


class DessMonitorButton(CoordinatorEntity, ButtonEntity):
    """Representation of a DessMonitor button entity."""

    def __init__(
        self,
        coordinator: DessMonitorDataUpdateCoordinator,
        device_sn: str,
        device_meta: dict[str, Any],
        collector_meta: dict[str, Any],
        name: str,
        api_name: str,
        param_id: str,
        api_value: str,
    ) -> None:
        """Initialize the button entity."""
        super().__init__(coordinator)
        self._device_sn = device_sn
        self._param_id = param_id
        self._api_value = api_value

        device_alias = device_meta.get("alias", "DessMonitor")
        self._attr_name = f"{device_alias} {name}"
        self._attr_unique_id = f"{device_sn}_{control_entity_suffix(name)}"
        self._legacy_unique_id = f"{device_sn}_{control_entity_suffix(api_name)}"
        self._attr_device_info = create_device_info(
            device_sn, device_meta, collector_meta
        )
        self._attr_entity_category = EntityCategory.CONFIG
        self._attr_entity_registry_enabled_default = control_enabled_by_default(
            device_meta.get("devcode"), param_id
        )

    @property
    def legacy_unique_id(self) -> str:
        """Return the unique id this control carried before its name changed."""
        return self._legacy_unique_id

    async def async_press(self) -> None:
        """Handle the button press."""
        coordinator = cast(DessMonitorDataUpdateCoordinator, self.coordinator)
        _LOGGER.info(
            "Pressing %s (param %s)",
            log_unique_id(self._attr_unique_id, self._device_sn),
            self._param_id,
        )

        await coordinator.async_set_control_value(
            self._device_sn,
            self._param_id,
            self._api_value,
            control_name=self._param_id,
        )
