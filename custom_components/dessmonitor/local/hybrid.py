"""Hybrid cloud coordinator with preferred local telemetry and cloud fallback."""

from __future__ import annotations

import asyncio
import copy
import logging
from collections import Counter
from collections.abc import Container, Iterator
from datetime import date, datetime
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .. import DessMonitorDataUpdateCoordinator
from ..api import DessMonitorAPI
from ..const import CONF_LOCAL_COLLECTOR_IP, CONF_LOCAL_COLLECTOR_IPS
from ..control_values import TRANSPORT_CLOUD, TRANSPORT_LOCAL, ControlWriteResult
from ..data_sources import with_data_source
from ..device_support import (
    local_control_options,
    local_control_setting,
    local_only_settings,
    map_sensor_title,
)
from ..device_support.device_registry import (
    apply_devcode_transformations,
    get_devcode_config,
    map_control_field,
)
from ..sensor_titles import (
    cumulative_key_for,
    mapped_reading_title,
    normalize_sensor_title,
    reading_float,
    sensor_display_name,
    sensor_unit,
)
from ..storage import STORE_DAILY_ENERGY, entry_store
from ..support_report import short_identity
from .coordinator import DessMonitorLocalCoordinator
from .driver_memory import DriverMemory
from .drivers import ReadingPolicy, driver_for
from .pi30 import PV_ENERGY_TODAY
from .protocol import ProtocolError
from .settings import (
    SettingNotWritable,
    cloud_option_for,
    local_option_for,
    normalized_name,
)
from .writer import SettingsSnapshot

_LOGGER = logging.getLogger(__name__)

# Keeps a control minted from the inverter apart from every cloud field id and
# every unique id built from a cloud control's name.
_LOCAL_SETTING_PREFIX = "local_setting_"

# A cumulative counter that drops by less than this fraction is two sources
# disagreeing about the same total; a larger drop is a real reset.
_CUMULATIVE_RESET_RATIO = 0.9

# Points a retained snapshot must still speak for when nothing is live. The
# first is this integration's own provenance label and the second is the
# cloud payload's own clock, and a held measurement is neither.
_UNHELD_TITLES = frozenset({"Data Source", "Timestamp"})

# Collectors a sole-device pairing has already been reported for, so the
# override is visible once rather than on every poll.
_REPORTED_SOLE_DEVICE_PAIRINGS: set[tuple[str, str]] = set()

# Collectors an unpaired local device has already been reported for, keyed by
# the addresses involved, so a changed situation is reported again.
_REPORTED_UNPAIRED_LOCAL: set[tuple[str, tuple[Any, ...], tuple[Any, ...]]] = set()


class DessMonitorHybridCoordinator(DessMonitorDataUpdateCoordinator):
    """Combine fresh local readings with cloud metadata, controls, and fallback."""

    is_hybrid = True

    def __init__(
        self,
        hass: HomeAssistant,
        api: DessMonitorAPI,
        update_interval: int,
        local_config: dict[str, Any],
        entry_id: str,
        *,
        config_entry: ConfigEntry | None = None,
    ) -> None:
        # Hybrid owns per-device local/cloud arbitration below, so the base
        # API coordinator must surface failures instead of consuming them as
        # an API-only cached fallback.
        super().__init__(
            hass,
            api,
            update_interval,
            entry_id=entry_id,
            allow_cached_fallback=False,
            config_entry=config_entry,
        )
        collector_ips = _configured_collector_ips(local_config)
        self._driver_memory = DriverMemory(hass, entry_id)
        self.locals = tuple(
            DessMonitorLocalCoordinator(
                hass,
                {**local_config, CONF_LOCAL_COLLECTOR_IP: collector_ip},
                driver_memory=self._driver_memory,
            )
            for collector_ip in collector_ips
        )
        # Kept as a small compatibility surface for entity/tests that inspect
        # the first configured local transport.
        self.local = self.locals[0]
        self._initial_refresh_completed = False
        self._remove_local_listeners = tuple(
            local.async_add_listener(self._handle_local_update) for local in self.locals
        )
        self.local_setup_errors: list[str] = []
        self._shutdown = False
        self._cloud_stale = False
        self._local_push_handle: asyncio.TimerHandle | None = None
        self._confirmed_writes: dict[
            tuple[str, str], tuple[str, DessMonitorLocalCoordinator, str, str, str]
        ] = {}
        # The settings read-back each cloud write superseded, by control.
        self._superseded_readbacks: dict[
            tuple[str, str], tuple[SettingsSnapshot, ...]
        ] = {}
        self._cumulative_high: dict[tuple[str, str], tuple[float, Any]] = {}
        self._qed_readings: dict[str, tuple[str, float]] = {}
        self._legacy_qed_devices: set[str] = set()
        self._qed_unsaved = False
        self._qed_cloud_high: dict[str, tuple[str, float]] = {}
        self._qed_store: Store[dict[str, list[str | float | None]]] = entry_store(
            hass, entry_id, STORE_DAILY_ENERGY
        )

    async def async_setup_local(self) -> None:
        """Start optional local services without weakening cloud availability."""
        # API-only and hybrid modes deliberately share the same snapshot store
        # so enabling or disabling preferred-local mode never loses fallback
        # metadata or canonical device identities.
        await self.async_setup_cloud_cache()
        try:
            stored = await self._qed_store.async_load()
        except Exception as err:  # pylint: disable=broad-except
            _LOGGER.warning("Unable to load cached PI30 daily energy: %s", err)
        else:
            if isinstance(stored, dict):
                # Old stores could save a cloud value as if it came from QED.
                # Keep the device identity, but require a new local reading.
                legacy = {
                    serial: record
                    for serial, record in stored.items()
                    if isinstance(record, list) and len(record) == 2
                }
                self._legacy_qed_devices = set(_load_qed_readings(legacy)) | {
                    serial
                    for serial, record in stored.items()
                    if record == [None, None, "qed_capable"]
                }
                self._qed_readings = _load_qed_readings(
                    {
                        serial: record[:2]
                        for serial, record in stored.items()
                        if isinstance(record, list)
                        and len(record) == 3
                        and record[2] == "local_qed"
                    }
                )
        await self._driver_memory.async_load()
        for local in self.locals:
            try:
                await local.async_setup()
            except OSError as err:
                self.local_setup_errors.append(str(err))
                await local.async_shutdown()
                _LOGGER.error(
                    "One local telemetry route could not start; using cloud fallback: %s",
                    err,
                )

    async def async_shutdown(self) -> None:
        """Stop local services and close the inherited cloud API client."""
        if self._shutdown:
            return
        self._shutdown = True
        if self._local_push_handle is not None:
            self._local_push_handle.cancel()
            self._local_push_handle = None
        for remove_listener in self._remove_local_listeners:
            remove_listener()
        results = await asyncio.gather(
            *(local.async_shutdown() for local in self.locals),
            return_exceptions=True,
        )
        for result in results:
            if isinstance(result, Exception):
                _LOGGER.warning("Local telemetry shutdown failed: %s", result)
        if self._qed_unsaved:
            # Written now, because a save still waiting would bring the file
            # back after a removed entry's files were deleted.
            await self._qed_store.async_save(self._qed_records())
        await super().async_shutdown()

    async def _async_update_data(self) -> dict[str, Any]:
        """Refresh cloud state, then overlay healthy local measurements."""
        previous_cloud_data = self._cached_cloud_data
        try:
            if not self.api.token or not self.api.secret:
                if not await self.api.load_saved_token():
                    await self.api.authenticate()
            cloud_data = await super()._async_update_data()
        except Exception as err:  # pylint: disable=broad-except
            self._cloud_stale = True
            self.stale_cloud_serials = frozenset(self._cached_cloud_data)
            # A collector may finish its callback/discovery while a slow cloud
            # request is in flight. Re-read here so that failure handling uses
            # the freshest local state instead of the pre-request snapshot.
            local_data = self._current_local_data()
            local_available = bool(local_data)
            if local_available or self._cached_cloud_data:
                if _has_live_local_data(local_data):
                    _LOGGER.warning(
                        "DessMonitor cloud refresh failed; continuing with local telemetry: %s",
                        err,
                    )
                else:
                    _LOGGER.warning(
                        "Both live transports are unavailable; using retained readings"
                    )
                self._initial_refresh_completed = True
                return self._merge(
                    self._cached_cloud_data,
                    local_data,
                    local_available=local_available,
                    cloud_source="Cached Cloud",
                )
            if not self._initial_refresh_completed:
                _LOGGER.warning(
                    "Cloud is unavailable during hybrid startup; waiting for local telemetry"
                )
                self._initial_refresh_completed = True
                return self._merge(
                    self._cached_cloud_data,
                    local_data,
                    local_available=local_available,
                )
            raise

        self._cloud_stale = False
        self._initial_refresh_completed = True
        # Discovery/disconnection can finish while the cloud request awaits IO.
        # Do not overwrite a newer local push with the pre-request snapshot.
        local_data = self._current_local_data()
        return self._merge(
            cloud_data,
            local_data,
            local_available=bool(local_data),
            stale_serials=self.stale_cloud_serials,
            previous_cloud_data=previous_cloud_data,
        )

    def _merge(
        self,
        cloud_data: dict[str, Any] | None,
        local_data: dict[str, Any],
        *,
        previous_cloud_data: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Overlay eligible telemetry and preserve the outage hold."""
        merged = merge_cloud_and_local(cloud_data, local_data, **kwargs)
        for serial, payload in merged.items():
            previous = (self.data or {}).get(serial, {})
            route = _collector_route(payload)
            if (
                previous.get("clears_local_on_failure")
                and route is not None
                and _collector_route(previous) == route
                and str(previous.get("device", {}).get("devcode"))
                == str(payload.get("device", {}).get("devcode"))
            ):
                payload["clears_local_on_failure"] = True
            if not payload.get("clears_local_on_failure"):
                continue
            source = next(
                (
                    point.get("val")
                    for point in payload.get("data", [])
                    if point.get("title") == "Data Source"
                ),
                None,
            )
            if source in ("Cloud", "Cached Cloud"):
                points = payload["data"]
                if source == "Cached Cloud" or (
                    previous_cloud_data is not None
                    and _snapshot_timestamp(points)
                    == _snapshot_timestamp(
                        previous_cloud_data.get(serial, {}).get("data", [])
                    )
                ):
                    payload["skip_reading_freshness"] = True
                payload["data"] = _with_cloud_provenance(points, source)
        self._prefer_qed(
            merged,
            cloud_data or {},
            stale_serials=kwargs.get("stale_serials", ()),
            cloud_cached=kwargs.get("cloud_source") == "Cached Cloud",
        )
        merged = self._hold_cumulative_totals(self._overlay_local_settings(merged))
        if kwargs.get("cloud_source") == "Cached Cloud" and not _has_live_local_data(
            local_data
        ):
            return self._hold_published_readings(merged)
        return merged

    def _prefer_qed(
        self,
        merged: dict[str, Any],
        cloud_data: dict[str, Any],
        *,
        stale_serials: Container[str],
        cloud_cached: bool,
    ) -> None:
        """Keep local readings separate from a dated cloud fallback."""
        today = dt_util.now().date().isoformat()
        changed = False
        for serial, payload in merged.items():
            devcode = payload.get("device", {}).get("devcode")
            daily_points = [
                point
                for point in payload.get("data", [])
                if _is_daily_energy(devcode, point.get("title"))
            ]
            if not daily_points:
                continue
            held = self._qed_readings.get(serial)
            local = next(
                (
                    number
                    for point in daily_points
                    if point.get("qed_day") == today
                    and (number := reading_float(point.get("val"))) is not None
                ),
                None,
            )
            if (
                held is None
                and local is None
                and serial not in self._legacy_qed_devices
            ):
                continue

            local_high = held[1] if held is not None and held[0] == today else None
            if (
                local is not None
                and local >= 0
                and (local_high is None or local > local_high)
            ):
                local_high = local
                self._qed_readings[serial] = (today, local)
                self._legacy_qed_devices.discard(serial)
                changed = True

            if local_high is None and not cloud_cached and serial not in stale_serials:
                fallback = _dated_cloud_energy(cloud_data.get(serial, {}), today)
                if fallback is not None:
                    previous = self._qed_cloud_high.get(serial)
                    if (
                        previous is None
                        or previous[0] != today
                        or fallback > previous[1]
                    ):
                        self._qed_cloud_high[serial] = (today, fallback)

            cloud_high = self._qed_cloud_high.get(serial)
            value = local_high
            if cloud_high is not None and cloud_high[0] == today:
                # A published, dated fallback must not manufacture a reset
                # during handover. Never store it as a local measurement.
                value = cloud_high[1] if value is None else max(value, cloud_high[1])

            for point in daily_points:
                point.update(val=value, unit="kWh")
                point.pop("cloud_provenance", None)
        if changed:
            self._qed_unsaved = True
            self._qed_store.async_delay_save(self._qed_records, 10)

    def _qed_records(self) -> dict[str, list[str | float | None]]:
        """Return the daily energy readings as they are stored."""
        self._qed_unsaved = False
        return {
            **{
                serial: [None, None, "qed_capable"]
                for serial in self._legacy_qed_devices
            },
            **{
                serial: [day, value, "local_qed"]
                for serial, (day, value) in self._qed_readings.items()
            },
        }

    def _hold_published_readings(self, merged: dict[str, Any]) -> dict[str, Any]:
        """Keep the published values when neither transport is live.

        With nothing live there is nothing newer to say, and the retained
        cloud payload is the oldest thing in the entry rather than the
        newest: whatever was published last came either from that same
        payload, or from a local reading taken after it. Publishing the
        payload again therefore walks every overlaid reading backwards to
        whenever the cloud last answered.

        A hybrid entry in #99 did that on every brief local reconnect for a
        day. The cloud had been refusing since 06:59 the previous morning
        with ``ERR_SYSTEM_EXCEPTION``, so each reconnect republished that
        morning's State of Charge - 42% against a battery really at 26% -
        for ten to twenty seconds at a time, once for almost two minutes,
        with battery voltage moving with it. The owner's emergency-charge
        automation stops grid charging above 40% for two minutes and came
        within two seconds of stopping on a ten-hour-old figure.

        Only the measurements are held. ``Data Source`` stays as the merge
        labelled it, so an entry with nothing live still reports
        ``Cached Cloud`` and an automation gated on live telemetry still
        sees the outage, and ``Timestamp`` stays the cloud payload's own, so
        the freshness sensor does not advance on a held reading.
        """
        published = self.data
        if not isinstance(published, dict) or not published:
            return merged
        for serial, payload in merged.items():
            previous = published.get(serial)
            if not isinstance(previous, dict):
                continue
            devcode = payload.get("device", {}).get("devcode")
            by_title: dict[str, dict[str, Any]] = {}
            by_sensor: dict[str, dict[str, Any]] = {}
            for point in previous.get("data", []):
                if not isinstance(point, dict) or "title" not in point:
                    continue
                if point["title"] in _UNHELD_TITLES:
                    continue
                by_title[point["title"]] = point
                by_sensor.setdefault(_sensor_key(devcode, point["title"]), point)
            for point in payload.get("data", []):
                if not isinstance(point, dict):
                    continue
                title = point.get("title", "")
                # The overlay publishes a reading under the local driver's
                # title, "State of Charge" where devcode 2449's cloud payload
                # says "Battery Capacity" (#99). The exact title goes first,
                # because two cloud titles can reach one sensor with different
                # values.
                previous_point = by_title.get(title) or by_sensor.get(
                    _sensor_key(devcode, title)
                )
                if (
                    title in _UNHELD_TITLES
                    or previous_point is None
                    or (
                        (
                            serial in self._qed_readings
                            or serial in self._legacy_qed_devices
                        )
                        and _is_daily_energy(devcode, title)
                    )
                    or point.get("sample_source") in ("Local", "Held Local")
                    or point.get("optional_cloud_selected")
                ):
                    continue
                if previous.get("clears_local_on_failure") and previous_point.get(
                    "sample_source"
                ) in ("Local", "Held Local"):
                    continue
                # A value travels with its own title and unit: the two sources
                # may report one quantity on different scales.
                point["title"] = previous_point["title"]
                point["val"] = previous_point.get("val")
                if "unit" in previous_point:
                    point["unit"] = previous_point["unit"]
                for key in ("sample_timestamp", "sample_source", "cloud_provenance"):
                    point.pop(key, None)
                    if key in previous_point:
                        point[key] = previous_point[key]
        return merged

    def _hold_cumulative_totals(self, merged: dict[str, Any]) -> dict[str, Any]:
        """Keep a cumulative counter from stepping back when its source changes.

        The local driver reads the lifetime counter once a minute and the cloud
        reports its own every five, so the two are stale by different amounts
        and whichever is publishing can be behind the other. Home Assistant
        reads a decrease on a ``total_increasing`` sensor as a meter reset. The
        reporter in #53 saw Energy Total step from 10113.896 to 10113.801 kWh
        across a source switch and Home Assistant log the entity for it.

        Only a small step back is held: a drop past
        ``_CUMULATIVE_RESET_RATIO`` is a genuine reset - midnight on Energy
        Today, or replaced hardware - and is published as reported. The value
        held is the earlier source's own, so no reading is ever synthesised.
        """
        for serial, payload in merged.items():
            devcode = payload.get("device", {}).get("devcode")
            for point in payload.get("data", []):
                # QED has an explicit calendar day and its own reset logic.
                if (
                    serial in self._qed_readings or serial in self._legacy_qed_devices
                ) and _is_daily_energy(devcode, point.get("title")):
                    continue
                key = cumulative_key_for(devcode, point.get("title"))
                if key is None:
                    continue
                value = reading_float(point.get("val"))
                if value is None:
                    continue
                mark = (serial, key)
                held = self._cumulative_high.get(mark)
                if held is not None and (
                    held[0] > value >= held[0] * _CUMULATIVE_RESET_RATIO
                ):
                    point["val"] = held[1]
                    point.pop("cloud_provenance", None)
                    continue
                self._cumulative_high[mark] = (value, point["val"])
        return merged

    async def async_set_control_value(
        self, sn: str, param_id: str, value: str, *, control_name: str = ""
    ) -> ControlWriteResult:
        """Write through the local link where it can be proven, else the cloud.

        A cloud control and a local setting are two different names for the
        same register, and nothing in either payload says they are the same
        one. The pairing is therefore made only on evidence: a declaration in
        the devcode profile, or names that normalise to the same string. Where
        neither holds, the write takes the cloud path it has always taken.

        A local failure is never the end of the attempt. The owner asked for a
        setting to change, so an unverified or refused local write falls back
        to the cloud, which is what this installation did before local control
        existed.
        """
        if param_id.startswith(_LOCAL_SETTING_PREFIX):
            only = self._local_only_route(sn, param_id)
            if only is None:
                raise SettingNotWritable(
                    f"{control_name or param_id} can only be written over the local "
                    "link, which is not available"
                )
            local, local_serial, _, key = only
            return await local.async_set_control_value(
                local_serial, key, value, control_name=control_name or key
            )
        self._confirmed_writes.pop((sn, param_id), None)
        route = self._local_control_route(sn, param_id, value)
        if route is not None:
            local, local_serial, key, local_value = route
            try:
                result = await local.async_set_control_value(
                    local_serial, key, local_value, control_name=control_name or key
                )
            except (
                SettingNotWritable,
                ProtocolError,
                TimeoutError,
                ConnectionError,
                OSError,
            ) as err:
                _LOGGER.warning(
                    "Local write of %s on %s did not succeed, so it is being "
                    "written through the cloud instead: %s",
                    control_name or param_id,
                    short_identity(sn),
                    err,
                )
            else:
                # The inverter has confirmed the new setting, but the cloud
                # still holds whatever it stored before the write and will
                # answer the next refresh with it. Recording the write against
                # the cloud control too - in the cloud's own vocabulary, which
                # is what ``value`` is - is what keeps the entity on the option
                # the owner chose instead of the one the inverter has just
                # left (#96). The local value is recorded separately, by the
                # local coordinator, under the local command's own name.
                self.record_control_write(sn, param_id, value)
                self._confirmed_writes[(sn, param_id)] = (
                    value,
                    local,
                    local_serial,
                    key,
                    result.value,
                )
                self._superseded_readbacks.pop((sn, param_id), None)
                return result
        elif any(local.control_enabled for local in self.locals):
            # The pairing report in a diagnostics download is where a missing
            # declaration is read off (#87).
            _LOGGER.debug(
                "Cloud control %s has no local equivalent for %r, so this write "
                "takes the cloud path",
                param_id,
                value,
            )
        written = await super().async_set_control_value(
            sn, param_id, value, control_name=control_name
        )
        # What the inverter reported before this write no longer describes it.
        payload = (self.data or {}).get(sn)
        if isinstance(payload, dict):
            self._superseded_readbacks[(sn, param_id)] = tuple(
                snapshot
                for _, _, snapshot, _ in self._paired_local_settings(
                    sn, payload, param_id, payload.get("device", {}).get("devcode")
                )
            )
        return written

    @property
    def control_discovery_revision(self) -> tuple[int, ...]:
        """Advance when either transport may offer a control it did not before."""
        return (self.cloud_revision, *(local.cloud_revision for local in self.locals))

    async def async_get_controls_with_values(
        self, pn: str, devcode: int, devaddr: int, sn: str
    ) -> tuple[dict[str, Any], dict[str, str]]:
        """Add the settings only the inverter offers to the cloud's controls."""
        controls, values = await super().async_get_controls_with_values(
            pn, devcode, devaddr, sn
        )
        added = self.local_only_controls(sn)
        if not added:
            return controls, values
        return (
            {**controls, **{name: config for name, (config, _) in added.items()}},
            {**values, **{config["id"]: value for config, value in added.values()}},
        )

    def local_only_controls(self, sn: str) -> dict[str, tuple[dict[str, Any], str]]:
        """Return declared settings the cloud has no control for, by name.

        Nothing is offered until the cloud's template is known, and a setting
        any cloud control pairs with is left to that control, so one setting
        never gets two entities (#105).
        """
        payload = (self.data or {}).get(sn)
        if not isinstance(payload, dict) or sn not in self.ctrl_field_cache:
            return {}
        devcode = payload.get("device", {}).get("devcode")
        declared = local_only_settings(devcode)
        if not declared:
            return {}
        paired = {
            key
            for config in self.ctrl_field_cache[sn].values()
            for _, _, _, key in self._paired_local_settings(
                sn, payload, str(config.get("id") or ""), devcode
            )
        }
        for _local, _serial, snapshot in self._local_snapshots(sn, payload):
            template, values = snapshot.template()
            return {
                name: (
                    {
                        **config,
                        "id": f"{_LOCAL_SETTING_PREFIX}{config['id']}",
                        "unique_id_suffix": f"{_LOCAL_SETTING_PREFIX}{config['id']}",
                    },
                    values[config["id"]],
                )
                for name, config in template.items()
                if config["id"] in declared and config["id"] not in paired
            }
        return {}

    def control_available(self, sn: str, param_id: str) -> bool:
        """Return whether a control only the inverter offers can be used now."""
        if not param_id.startswith(_LOCAL_SETTING_PREFIX):
            return True
        return self._local_only_route(sn, param_id) is not None

    def _local_only_route(
        self, sn: str, param_id: str
    ) -> tuple[DessMonitorLocalCoordinator, str, SettingsSnapshot, str] | None:
        payload = (self.data or {}).get(sn)
        if not isinstance(payload, dict):
            return None
        key = param_id.removeprefix(_LOCAL_SETTING_PREFIX)
        for local, serial, snapshot in self._local_snapshots(sn, payload):
            if local.last_update_success and key in snapshot.values:
                return local, serial, snapshot, key
        return None

    def write_transport(self, sn: str, param_id: str, value: str | None) -> str:
        """Return the transport a write of this value would try first."""
        if param_id.startswith(_LOCAL_SETTING_PREFIX):
            return TRANSPORT_LOCAL
        if value is None:
            return TRANSPORT_CLOUD
        route = self._local_control_route(sn, param_id, value)
        if route is None or not route[0].last_update_success:
            return TRANSPORT_CLOUD
        return TRANSPORT_LOCAL

    def confirmed_write(self, sn: str, param_id: str) -> str | None:
        """Return a verified local write the inverter has not since left.

        A cloud snapshot can predate the write and arrive after it, so it is
        not evidence that the setting changed back (#111). Only the inverter
        reporting something else ends the hold; a silent collector does not.
        """
        write = self._confirmed_writes.get((sn, param_id))
        if write is None:
            return None
        value, local, local_serial, key, reported = write
        snapshot = local.settings_snapshot(local_serial)
        current = None if snapshot is None else snapshot.values.get(key)
        if local.last_update_success and current not in (None, reported):
            del self._confirmed_writes[(sn, param_id)]
            return None
        return value

    def _sync_control_values_from_cloud(self, sn: str) -> None:
        """Refresh settings from the cloud without undoing a verified write."""
        super()._sync_control_values_from_cloud(sn)
        for serial, param_id in list(self._confirmed_writes):
            if serial != sn:
                continue
            value = self.confirmed_write(serial, param_id)
            if value is not None:
                self.ctrl_value_cache.setdefault(serial, {})[param_id] = value

    def _local_control_route(
        self, sn: str, param_id: str, value: str
    ) -> tuple[DessMonitorLocalCoordinator, str, str, str] | None:
        """Return the local transport that can write this value, if any.

        The value is part of the route, not an afterthought: a control whose
        local setting is known but whose option this inverter's own command
        has no equivalent for has no local route for *that* write, and takes
        the cloud path (#87).
        """
        cloud_payload = (self.data or {}).get(sn)
        if not isinstance(cloud_payload, dict):
            return None
        devcode = cloud_payload.get("device", {}).get("devcode")
        for pairing in self._paired_local_settings(
            sn, cloud_payload, param_id, devcode
        ):
            local, local_serial, snapshot, key = pairing
            local_value = self._local_value_for(
                sn, param_id, devcode, snapshot, key, value
            )
            if local_value is None:
                continue
            return local, local_serial, key, local_value
        return None

    def _local_snapshots(
        self, sn: str, cloud_payload: dict[str, Any]
    ) -> Iterator[tuple[DessMonitorLocalCoordinator, str, SettingsSnapshot]]:
        """Yield what each writable local transport last read for a device."""
        for local in self.locals:
            if not local.control_enabled:
                continue
            data = local.data if isinstance(local.data, dict) else {}
            match = _find_local_match(sn, cloud_payload, data, set())
            if match is None:
                continue
            snapshot = local.settings_snapshot(match[0])
            if snapshot is not None:
                yield local, match[0], snapshot

    def _paired_local_settings(
        self, sn: str, cloud_payload: dict[str, Any], param_id: str, devcode: Any
    ) -> Iterator[tuple[DessMonitorLocalCoordinator, str, SettingsSnapshot, str]]:
        """Yield every local setting this cloud control is the same register as.

        The pairing is made only on evidence: a declaration in the devcode
        profile, or names that normalise to the same string. Where neither
        holds nothing is yielded, and the caller keeps doing what it did
        before local control existed.

        There is normally one, but a transport is not filtered on health here
        because the two callers want different things from an unhealthy one: a
        write may still be worth attempting, while reading a setting back off
        a collector that has stopped answering would publish a stale figure
        over a live cloud one for as long as it stayed down.
        """
        if not param_id:
            return
        declared = local_control_setting(devcode, param_id)
        candidates = self._control_names(sn, param_id, devcode)
        for local, local_serial, snapshot in self._local_snapshots(sn, cloud_payload):
            key = (
                declared
                if declared and declared in snapshot.values
                else _setting_named(snapshot, candidates)
            )
            if key is None:
                continue
            yield local, local_serial, snapshot, key

    def _current_readbacks(
        self, sn: str, cloud_payload: dict[str, Any], param_id: str, devcode: Any
    ) -> Iterator[tuple[SettingsSnapshot, str]]:
        """Yield the paired read-backs that still describe the inverter."""
        superseded = self._superseded_readbacks.get((sn, param_id), ())
        for local, _serial, snapshot, key in self._paired_local_settings(
            sn, cloud_payload, param_id, devcode
        ):
            if local.last_update_success and not any(
                snapshot is old for old in superseded
            ):
                yield snapshot, key

    def _local_value_for(
        self,
        sn: str,
        param_id: str,
        devcode: Any,
        snapshot: SettingsSnapshot,
        key: str,
        value: str,
    ) -> str | None:
        """Translate a cloud control's value into the local command's own."""
        setting = next(
            (item for item in snapshot.settings if item.key == key),
            None,
        )
        if setting is None:
            return None
        return local_option_for(
            setting,
            value,
            self._cloud_control_options(sn, param_id),
            snapshot.enumerations,
            local_control_options(devcode, param_id),
        )

    def _overlay_local_settings(self, merged: dict[str, Any]) -> dict[str, Any]:
        """Publish the inverter's own reading of a setting it reports locally.

        A setting the collector returns among the telemetry is as stale as the
        cloud refresh that carried it, and that refresh is minutes apart: the
        account in #93 polls the cloud every ten minutes because it times out
        at anything shorter, so Output Priority showed a mode the inverter had
        left eight minutes earlier while the local link had the new value in
        two and a half seconds. An automation reading that sensor to decide
        whether to switch sends the same command again.

        Nothing here is inferred. The reading is rewritten only where all of
        these hold, and a sensor is left on the cloud's own figure otherwise:

        * The owner turned local control on for this entry, which is off by
          default, and the collector is answering right now.
        * The cloud control and the local setting are the same register on
          this devcode's evidence - a declaration, or one name.
        * Exactly one of the platform's option codes translates to the value
          the inverter reported, through the same table a write uses.
        * The reading currently carries one of that control's own option
          labels, and no other control on the device offers that label. A
          reading that is not the read-back of this control is never touched,
          and the label written is the platform's own word for the setting, so
          an automation comparing against the old string still matches.

        This publishes no new entity and changes no unit, and a reading the
        chain cannot close is published exactly as the cloud sent it.
        """
        if not any(local.control_enabled for local in self.locals):
            # The default for every entry, and the only cost this merge then
            # carries. The checks below are cheap but they run on every local
            # push, which is seconds apart.
            return merged
        for sn, payload in merged.items():
            if not isinstance(payload, dict):
                continue
            controls = self.ctrl_field_cache.get(sn) or {}
            points = payload.get("data")
            if not controls or not isinstance(points, list):
                continue
            owners = _controls_by_option_label(controls)
            if not owners:
                continue
            devcode = payload.get("device", {}).get("devcode")
            for point in points:
                if not isinstance(point, dict):
                    continue
                param_id = owners.get(normalized_name(str(point.get("val", ""))))
                if param_id is None:
                    continue
                label = self._reported_option_label(sn, payload, param_id, devcode)
                if label is None or label == point.get("val"):
                    continue
                _LOGGER.debug(
                    "%s on %s reads %r from the cloud and %r from the "
                    "inverter itself; publishing the inverter's",
                    point.get("title"),
                    short_identity(sn),
                    point.get("val"),
                    label,
                )
                point["val"] = label
                point.pop("cloud_provenance", None)
        return merged

    def control_readback(self, sn: str, param_id: str) -> str | None:
        """Return the inverter's own value for a cloud control, or None.

        A control entity reads the cloud's value cache, which three things
        fill: telemetry that happens to carry a setpoint, the explicit
        ``queryDeviceCtrlValue`` reads, and a write Home Assistant has just
        made. None of those is the inverter, so on an entry whose cloud has
        not answered since it loaded - ``cloud_revision`` 0 - every control
        could read blank while the local link reported all of its settings
        and writes to them worked (#111).

        The inverter's own answer is shown ahead of the cloud's, which can be
        a whole refresh older: after a restart a select showed the option from
        before the last change until the cloud caught up (#123).

        What it answers is deliberately **not** written into
        ``ctrl_value_cache``. That cache is also where ``control_reads``
        counts what the cloud still owes: filling it from the local link
        would end the cloud's own retry budget early and leave a diagnostics
        download unable to tell "the cloud never answered" from "the cloud
        answered".

        The gates are the same ones ``_overlay_local_settings`` publishes a
        sensor behind: local control on for the entry, the collector
        answering now, no cloud write since that read-back, a pairing this
        devcode's evidence supports, and for an
        option-backed control exactly one platform code translating to the
        reported value. A quantity the platform offers no options for is
        answered with the inverter's own figure, since there is no
        vocabulary to translate and the figure is what a number entity
        shows.
        """
        if not any(local.control_enabled for local in self.locals):
            return None
        if param_id.startswith(_LOCAL_SETTING_PREFIX):
            only = self._local_only_route(sn, param_id)
            return None if only is None else only[2].values[only[3]]
        payload = (self.data or {}).get(sn)
        if not isinstance(payload, dict):
            return None
        devcode = payload.get("device", {}).get("devcode")
        if self._cloud_control_options(sn, param_id):
            return self._reported_option_label(sn, payload, param_id, devcode)
        for snapshot, key in self._current_readbacks(sn, payload, param_id, devcode):
            reported = snapshot.values.get(key)
            if reported is None:
                continue
            return str(reported)
        return None

    def _reported_option_label(
        self, sn: str, cloud_payload: dict[str, Any], param_id: str, devcode: Any
    ) -> str | None:
        """Return the platform's label for the value the inverter reports."""
        cloud_options = self._cloud_control_options(sn, param_id)
        if not cloud_options:
            return None
        for snapshot, key in self._current_readbacks(
            sn, cloud_payload, param_id, devcode
        ):
            setting = snapshot.setting(key)
            reported = snapshot.values.get(key)
            if setting is None or reported is None:
                continue
            code = cloud_option_for(
                setting,
                reported,
                cloud_options,
                snapshot.enumerations,
                local_control_options(devcode, param_id),
            )
            if code is None:
                continue
            return cloud_options[code]
        return None

    def _cloud_control_options(self, sn: str, param_id: str) -> dict[str, str]:
        """Return the options the platform offers for one cloud control."""
        for config in self.ctrl_field_cache.get(sn, {}).values():
            if config.get("id") != param_id:
                continue
            options = config.get("options")
            if isinstance(options, dict):
                return {str(code): str(label) for code, label in options.items()}
        return {}

    def _control_names(self, sn: str, param_id: str, devcode: Any) -> frozenset[str]:
        """Return the names this cloud control is known by, normalised.

        Both are compared: the platform's own field name, and the name the
        devcode profile renames it to. A vendor spells the field either way,
        and a local setting carries the vendor's documented name for it.
        """
        names: set[str] = set()
        for name, config in self.ctrl_field_cache.get(sn, {}).items():
            if config.get("id") != param_id:
                continue
            names.add(name)
            names.add(map_control_field(devcode, name))
        return frozenset(normalized_name(name) for name in names if name)

    def _handle_local_update(self) -> None:
        """Coalesce near-simultaneous collector polls into one HA update."""
        if (
            not self._initial_refresh_completed
            or self._shutdown
            or self._local_push_handle is not None
        ):
            return
        self._local_push_handle = asyncio.get_running_loop().call_later(
            0.1, self._publish_local_update
        )

    def _publish_local_update(self) -> None:
        """Publish local data without postponing the independent cloud refresh."""
        self._local_push_handle = None
        if self._shutdown:
            return
        local_data = self._current_local_data()
        merged = self._merge(
            self._cached_cloud_data,
            local_data,
            local_available=bool(local_data),
            cloud_source="Cached Cloud" if self._cloud_stale else "Cloud",
            stale_serials=self.stale_cloud_serials,
            previous_cloud_data=self._cached_cloud_data,
        )
        if not merged:
            # A local failure also notifies this listener. With no cloud
            # snapshot to fall back on, publishing an empty one as a success
            # would clear the cloud failure and claim a working coordinator
            # while neither transport has ever delivered a device.
            return
        self.data = merged
        self.last_exception = None
        self.last_update_success = True
        # DataUpdateCoordinator.async_set_updated_data() resets its refresh
        # timer. Local pushes arrive much faster than the API interval, so using
        # it here would postpone cloud refreshes forever. Notify listeners
        # directly and leave the existing cloud schedule untouched.
        self.async_update_listeners()

    @property
    def local_overlay_active(self) -> bool:
        """Whether a live local snapshot is eligible for overlay."""
        return _has_live_local_data(self._current_local_data())

    def _current_local_data(self) -> dict[str, Any]:
        """Combine eligible local readings without losing duplicate serials."""
        combined: dict[str, Any] = {}
        for local in self.locals:
            for serial, payload in local.hybrid_data().items():
                key = serial
                if key in combined:
                    collector_pn = str(payload.get("collector", {}).get("pn", "local"))
                    key = f"{serial}@{collector_pn}"
                combined[key] = payload
        return combined


def _has_live_local_data(local_data: dict[str, Any]) -> bool:
    """Distinguish live readings from still-eligible retained measurements."""
    return any(not payload.get("retained_only") for payload in local_data.values())


def _controls_by_option_label(controls: dict[str, Any]) -> dict[str, str]:
    """Index one device's control options by label, dropping shared labels.

    A reading is taken to be the read-back of the control whose option list
    carries its current value, because it is the only link the two payloads
    offer: devcode 2449 reports "Charger Source Priority" while the control
    it reads back is called "Charging Source Priority", one letter apart, so
    the names do not pair even though the register is one (#88).

    A label two controls both offer says nothing about which of them a
    reading belongs to, so it is dropped rather than guessed at. A bare
    figure says nothing either, because any measurement can sit at it:
    devcode 2428 offers "25.0" on its AC charging limit alone, and a
    25-degree heat sink was published as that limit.
    """
    owners: dict[str, str | None] = {}
    for config in controls.values():
        param_id = config.get("id")
        options = config.get("options")
        if not param_id or not isinstance(options, dict):
            continue
        for label in options.values():
            name = normalized_name(str(label))
            if not name or reading_float(name) is not None:
                continue
            owners[name] = None if name in owners else str(param_id)
    return {label: owner for label, owner in owners.items() if owner is not None}


def _setting_named(
    snapshot: SettingsSnapshot, candidates: Container[str]
) -> str | None:
    """Return the reported setting whose own name is one of these names."""
    for setting in snapshot.settings:
        if setting.key not in snapshot.values:
            continue
        if normalized_name(setting.name) in candidates:
            return setting.key
    return None


def _configured_collector_ips(local_config: dict[str, Any]) -> tuple[str, ...]:
    """Read the multi-collector option with legacy single-IP compatibility."""
    configured = local_config.get(CONF_LOCAL_COLLECTOR_IPS)
    if isinstance(configured, list):
        values = configured
    elif isinstance(configured, str):
        values = configured.replace("\n", ",").split(",")
    else:
        values = [local_config.get(CONF_LOCAL_COLLECTOR_IP, "")]
    result = tuple(
        dict.fromkeys(str(value).strip() for value in values if str(value).strip())
    )
    if not result:
        raise ValueError("hybrid mode requires at least one collector IP")
    return result


def _load_qed_readings(stored: Any) -> dict[str, tuple[str, float]]:
    """Accept only dated, nonnegative readings from the JSON store."""
    readings: dict[str, tuple[str, float]] = {}
    if not isinstance(stored, dict):
        return readings
    for serial, record in stored.items():
        if not isinstance(record, list) or len(record) != 2:
            continue
        day, value = record
        if not isinstance(day, str) or type(value) not in (int, float):
            continue
        try:
            if date.fromisoformat(day).isoformat() != day:
                continue
            number = reading_float(value)
        except (ValueError, OverflowError):
            continue
        if number is not None and number >= 0:
            readings[serial] = (day, number)
    return readings


def _dated_cloud_energy(payload: dict[str, Any], today: str) -> float | None:
    """Read energy reported in a detailed snapshot with a trustworthy date."""
    points = payload.get("data", [])
    stamp = next(
        (point.get("val") for point in points if point.get("title") == "Timestamp"),
        None,
    )
    if not isinstance(stamp, str):
        return None
    timestamp = dt_util.parse_datetime(stamp)
    # A naive timestamp gives no reliable local day around midnight. The
    # plant summary is fetched separately and never inherits this timestamp.
    if timestamp is None or timestamp.tzinfo is None:
        return None
    if (
        dt_util.as_local(timestamp).date().isoformat() != today
        or timestamp.date().isoformat() != today
        or timestamp > dt_util.as_utc(dt_util.now())
    ):
        return None
    return _cloud_energy(payload, include_summary=False)


def _cloud_energy(
    payload: dict[str, Any], *, include_summary: bool = True
) -> float | None:
    """Get the existing cloud counter in canonical kWh."""
    try:
        devcode = int(payload.get("device", {}).get("devcode"))
    except (TypeError, ValueError):
        return None
    for point in payload.get("data", []):
        title = point.get("title")
        if (not include_summary and title == "energyToday") or not _is_daily_energy(
            devcode, title
        ):
            continue
        normalized = apply_devcode_transformations(devcode, point.copy())
        value = reading_float(normalized.get("val"))
        if value is not None and value >= 0 and normalized.get("unit") == "kWh":
            return value
    return None


def _is_daily_energy(raw_device_code: Any, title: Any) -> bool:
    """Match both the summary key and a profile's detailed daily counter."""
    mapped = mapped_reading_title(raw_device_code, title)
    # Both sides resolve under the same devcode, so a display-name override
    # cannot make a counter stop matching itself (#106).
    return mapped is not None and sensor_display_name(
        mapped, raw_device_code
    ) == sensor_display_name(PV_ENERGY_TODAY, raw_device_code)


def _snapshot_timestamp(points: list[dict[str, Any]]) -> Any:
    """Return the aggregate measurement timestamp carried by a snapshot."""
    return next(
        (point.get("val") for point in points if point.get("title") == "Timestamp"),
        None,
    )


def _with_cloud_provenance(
    points: list[dict[str, Any]], source: str
) -> list[dict[str, Any]]:
    """Supply the cloud snapshot's metadata where it has no per-point metadata."""
    timestamp = _snapshot_timestamp(points)
    return [
        {
            **point,
            "sample_source": point.get("sample_source", source),
            "sample_timestamp": point.get("sample_timestamp", timestamp),
        }
        for point in points
    ]


def _original_cloud_sample_time(point: dict[str, Any]) -> datetime | None:
    stamp = point.get("sample_timestamp")
    if not isinstance(stamp, str):
        return None
    try:
        measured = datetime.fromisoformat(stamp)
    except ValueError:
        return None
    return measured if measured.tzinfo is not None else None


def _hold_optional_cloud_points(
    points: list[dict[str, Any]], held: dict[str, Any], devcode: Any
) -> list[dict[str, Any]]:
    """Resolve each expired optional key against original cloud candidates."""
    if not held:
        return points
    devcode = int(devcode)
    profile = get_devcode_config(devcode) or {}
    aliases = profile.get("sensor_source_aliases", {})
    titles = {
        normalize_sensor_title(alias): title
        for title in held
        for alias in (title, *aliases.get(title, ()))
    }
    now = dt_util.utcnow()
    newest = {
        title: datetime.fromisoformat(stamp) for title, (_, stamp) in held.items()
    }
    selected = {
        title: {
            "title": title,
            "val": value,
            "unit": sensor_unit(title),
            "sample_timestamp": stamp,
            "sample_source": "Held Local",
        }
        for title, (value, stamp) in held.items()
    }
    result = []
    for point in points:
        raw_title = point.get("title")
        title = (
            titles.get(normalize_sensor_title(raw_title))
            if isinstance(raw_title, str)
            else None
        )
        if title is None:
            result.append(point)
            continue
        measured = _original_cloud_sample_time(point)
        if measured is None or not newest[title] < measured <= now:
            continue
        normalized = apply_devcode_transformations(devcode, {**point, "title": title})
        if reading_float(normalized.get("val")) is None:
            continue
        newest[title] = measured
        selected[title] = {**point, "title": title, "optional_cloud_selected": True}
    return result + list(selected.values())


def merge_cloud_and_local(
    cloud_data: dict[str, Any] | None,
    local_data: dict[str, Any] | None,
    *,
    local_available: bool,
    cloud_source: str = "Cloud",
    stale_serials: Container[str] = (),
) -> dict[str, Any]:
    """Overlay local values onto the matching cloud device without mutating inputs.

    ``stale_serials`` names the devices whose cloud payload the coordinator
    retained from an earlier cycle. A local overlay still makes such a device
    live, but without one it keeps the cached label rather than claiming the
    cloud answered for it.
    """
    merged = copy.deepcopy(cloud_data or {})
    local_devices = local_data or {}
    matched_local: set[str] = set()
    cloud_per_collector = _devices_per_collector(merged)
    local_per_collector = _devices_per_collector(local_devices, skip_unverified=True)

    def source_for(cloud_serial: str) -> str:
        return "Cached Cloud" if cloud_serial in stale_serials else cloud_source

    if local_available:
        cloud_routes = Counter(_collector_route(payload) for payload in merged.values())
        for cloud_serial, cloud_payload in merged.items():
            local_match = _find_local_match(
                cloud_serial,
                cloud_payload,
                local_devices,
                matched_local,
                cloud_per_collector,
                local_per_collector,
                cloud_routes=cloud_routes,
            )
            if local_match is None:
                cloud_payload["data"] = with_data_source(
                    cloud_payload.get("data", []), source_for(cloud_serial)
                )
                continue
            local_serial, local_payload = local_match
            cloud_points = cloud_payload.get("data", [])
            local_points = local_payload.get("data", [])
            policy = _local_reading_policy(local_payload)
            if policy.sample_provenance:
                # The local side dates every point it returns, so the cloud's
                # own points are dated too: a merge of dated and undated
                # readings could not say which transport an entity is holding.
                cloud_points = _hold_optional_cloud_points(
                    cloud_points,
                    local_payload.get("held_optional", {}),
                    cloud_payload.get("device", {}).get("devcode"),
                )
                cloud_points = _with_cloud_provenance(
                    cloud_points, source_for(cloud_serial)
                )
            if policy.clears_on_failure and policy.sample_provenance:
                cloud_payload["clears_local_on_failure"] = True
            if policy.omits_undetermined_readings:
                # A register this driver could not determine is absent rather
                # than empty, so the cloud's own figure shows through.
                local_points = [
                    point
                    for point in local_points
                    if point.get("val") not in (None, "", "Unknown")
                ]
            device_source = "Local"
            if local_payload.get("retained_only"):
                # Retained optional values keep their own source and timestamp.
                # The device-level indicators describe the cloud snapshot.
                local_points = [
                    point for point in local_points if point.get("title") != "Timestamp"
                ]
                device_source = source_for(cloud_serial)
            matched_local.add(local_serial)
            cloud_payload["data"] = _merge_data_points(
                cloud_points,
                local_points,
                cloud_payload.get("device", {}).get("devcode"),
                device_source=device_source,
            )

        _report_unpaired_local(merged, local_devices, matched_local)

    else:
        for cloud_serial, cloud_payload in merged.items():
            cloud_payload["data"] = with_data_source(
                cloud_payload.get("data", []), source_for(cloud_serial)
            )

    return merged


def _report_unpaired_local(
    cloud_devices: dict[str, Any],
    local_devices: dict[str, Any],
    matched_local: set[str],
) -> None:
    """Say once that a collector answered for a device nothing could be paired to.

    The refusal used to be entirely silent: in #61 local telemetry was flowing
    and ``Data Source`` stayed on ``Cloud``, and the owner found the fix by
    setting **Inverter address** on a hunch. Where one device sits behind the
    collector the overlay now pairs it regardless of the address; where several
    do, pairing on anything weaker than an address would risk attributing one
    inverter's readings to another, so this reports what it saw instead (#65).
    """
    for collector, addresses in _unpaired_addresses(local_devices, matched_local):
        cloud_addresses = tuple(
            sorted(
                str(payload.get("device", {}).get("devaddr"))
                for payload in cloud_devices.values()
                if str(payload.get("collector", {}).get("pn", "")) == collector
            )
        )
        if not cloud_addresses:
            # The cloud does not list this collector at all, which is not an
            # address problem and has nothing for the owner to set.
            continue
        seen = (collector, addresses, cloud_addresses)
        if seen in _REPORTED_UNPAIRED_LOCAL:
            continue
        _REPORTED_UNPAIRED_LOCAL.add(seen)
        _LOGGER.warning(
            "Collector %s answered locally for RS485 address(es) %s, which match "
            "none of the addresses the cloud records for it (%s), so that local "
            "telemetry is not published. Set the integration's Inverter address "
            "option to the address the collector answers on",
            short_identity(collector),
            ", ".join(addresses),
            ", ".join(cloud_addresses),
        )


def _unpaired_addresses(
    local_devices: dict[str, Any], matched_local: set[str]
) -> list[tuple[str, tuple[str, ...]]]:
    """Group the local devices nothing was paired with by their collector."""
    by_collector: dict[str, list[str]] = {}
    for local_serial, payload in local_devices.items():
        if local_serial in matched_local:
            continue
        device = payload.get("device", {})
        if device.get("local_address_verified") is False:
            continue
        collector = str(payload.get("collector", {}).get("pn", ""))
        if not collector:
            continue
        by_collector.setdefault(collector, []).append(str(device.get("devaddr")))
    return [
        (collector, tuple(sorted(addresses)))
        for collector, addresses in sorted(by_collector.items())
    ]


def _devices_per_collector(
    devices: dict[str, Any], *, skip_unverified: bool = False
) -> dict[str, int]:
    """Count how many devices each collector product number carries."""
    counts: dict[str, int] = {}
    for payload in devices.values():
        if (
            skip_unverified
            and payload.get("device", {}).get("local_address_verified") is False
        ):
            continue
        collector = str(payload.get("collector", {}).get("pn", ""))
        if collector:
            counts[collector] = counts.get(collector, 0) + 1
    return counts


def _local_reading_policy(local_payload: dict[str, Any]) -> ReadingPolicy:
    """Return the policy declared by the driver that produced a local payload.

    The payload carries its driver's key under ``local_protocol``, which is
    what the local coordinator publishes. An unknown key answers with the
    defaults, so a payload from a driver this build does not have is merged
    the way every driver but one wants.
    """
    driver = driver_for(local_payload.get("device", {}).get("local_protocol"))
    return driver.policy if driver is not None else ReadingPolicy()


def _collector_route(payload: dict[str, Any]) -> tuple[str, str] | None:
    collector = payload.get("collector", {}).get("pn")
    address = payload.get("device", {}).get("devaddr")
    if not collector or address is None or address == "":
        return None
    return str(collector), str(address)


def _find_local_match(
    cloud_serial: str,
    cloud_payload: dict[str, Any],
    local_devices: dict[str, Any],
    already_matched: set[str],
    cloud_per_collector: dict[str, int] | None = None,
    local_per_collector: dict[str, int] | None = None,
    *,
    cloud_routes: Counter[tuple[str, str] | None] | None = None,
) -> tuple[str, dict[str, Any]] | None:
    """Match a verified Felicity route or use the legacy rules for other drivers."""
    cloud_route = _collector_route(cloud_payload)

    def compatible(local_payload: dict[str, Any]) -> bool:
        device = local_payload.get("device", {})
        if not _local_reading_policy(local_payload).matches_cloud_by_verified_route:
            return True
        return (
            device.get("devcode") is not None
            and str(cloud_payload.get("device", {}).get("devcode"))
            == str(device["devcode"])
            and device.get("local_address_verified") is True
            and cloud_route is not None
            and _collector_route(local_payload) == cloud_route
            and (cloud_routes is None or cloud_routes[cloud_route] == 1)
            and sum(_collector_route(p) == cloud_route for p in local_devices.values())
            == 1
        )

    if cloud_serial in local_devices and cloud_serial not in already_matched:
        if compatible(local_devices[cloud_serial]):
            return cloud_serial, local_devices[cloud_serial]

    cloud_collector = str(cloud_payload.get("collector", {}).get("pn", ""))
    cloud_address = cloud_payload.get("device", {}).get("devaddr")
    candidates: list[tuple[str, dict[str, Any]]] = []
    for local_serial, local_payload in local_devices.items():
        if local_serial in already_matched or not compatible(local_payload):
            continue
        local_collector = str(local_payload.get("collector", {}).get("pn", ""))
        if local_payload.get("device", {}).get("local_address_verified") is False:
            continue
        if not cloud_collector or cloud_collector != local_collector:
            continue
        local_address = local_payload.get("device", {}).get("devaddr")
        if _local_reading_policy(local_payload).matches_cloud_by_verified_route or (
            cloud_address is not None and cloud_address == local_address
        ):
            return local_serial, local_payload
        candidates.append((local_serial, local_payload))

    return _sole_device_match(
        cloud_serial,
        cloud_collector,
        cloud_address,
        candidates,
        cloud_per_collector or {},
        local_per_collector or {},
    )


def _sole_device_match(
    cloud_serial: str,
    cloud_collector: str,
    cloud_address: Any,
    candidates: list[tuple[str, dict[str, Any]]],
    cloud_per_collector: dict[str, int],
    local_per_collector: dict[str, int],
) -> tuple[str, dict[str, Any]] | None:
    """Pair the one device behind a collector with the one the cloud lists for it.

    Automatic discovery pairs on whichever RS485 address answers first, and the
    cloud's record of that address can differ: the collector in #61 answered on
    address 5 against a different cloud record, so local telemetry was flowing
    and the overlay declined it in silence, leaving ``Data Source`` on ``Cloud``
    in ``prefer_local`` mode until the owner set **Inverter address** by hand.

    Where one collector carries exactly one cloud device and answers for
    exactly one local device, there is nothing the pairing could get wrong and
    the addresses need not agree. Anything less certain than that still
    refuses: a wrong pairing publishes one inverter's telemetry on another's
    entities, and the owner has no way to tell (#61, #65).
    """
    if not cloud_collector or len(candidates) != 1:
        return None
    if cloud_per_collector.get(cloud_collector) != 1:
        return None
    if local_per_collector.get(cloud_collector) != 1:
        return None

    local_serial, local_payload = candidates[0]
    seen = (cloud_collector, cloud_serial)
    if seen not in _REPORTED_SOLE_DEVICE_PAIRINGS:
        _REPORTED_SOLE_DEVICE_PAIRINGS.add(seen)
        _LOGGER.info(
            "Collector %s carries one inverter locally and one in the cloud, so "
            "local telemetry is paired with %s although the RS485 addresses "
            "differ (local %s, cloud %s). Set the inverter address to the local "
            "one to pair on the address instead",
            short_identity(cloud_collector),
            short_identity(cloud_serial),
            local_payload.get("device", {}).get("devaddr"),
            cloud_address,
        )
    return local_serial, local_payload


def _sensor_key(raw_device_code: Any, title: Any) -> str:
    """Return what a reading is matched on when two sources name it differently."""
    text = str(title).strip()
    try:
        device_code = int(raw_device_code)
    except (TypeError, ValueError):
        device_code = 0
    return (map_sensor_title(device_code, text) if device_code else text).casefold()


def _merge_data_points(
    cloud_points: list[dict[str, Any]],
    local_points: list[dict[str, Any]],
    raw_device_code: Any,
    *,
    device_source: str = "Local",
) -> list[dict[str, Any]]:
    """Prefer normalized local values while retaining cloud-only measurements."""

    def key_for(point: dict[str, Any]) -> str:
        return _sensor_key(raw_device_code, point.get("title", ""))

    today = dt_util.now().date().isoformat()
    qed = next((point for point in local_points if point.get("qed_day") == today), None)
    local_by_key: dict[str, dict[str, Any]] = {}
    for point in local_points:
        if "qed_day" in point or (
            qed is not None and _is_daily_energy(raw_device_code, point.get("title"))
        ):
            continue
        key = key_for(point)
        if key and key != "data source":
            local_by_key[key] = point

    # A hybrid QED reply replaces an existing cloud title only; it is never
    # appended as an additional entity. Local-only mode still receives QED.
    result: list[dict[str, Any]] = []
    overlaid: set[str] = set()
    for point in cloud_points:
        if qed is not None and _is_daily_energy(raw_device_code, point.get("title")):
            result.append({**qed, "title": point["title"]})
            continue
        key = key_for(point)
        if not key or key == "data source":
            continue
        if key not in local_by_key:
            # Main and Current priority can map to the same sensor key but
            # are distinct cloud controls. Retain both raw fields and order.
            result.append(copy.deepcopy(point))
        elif key not in overlaid:
            result.append(copy.deepcopy(local_by_key[key]))
            overlaid.add(key)
    result.extend(
        copy.deepcopy(point)
        for key, point in local_by_key.items()
        if key not in overlaid
    )
    return result + [{"title": "Data Source", "val": device_source, "unit": ""}]
