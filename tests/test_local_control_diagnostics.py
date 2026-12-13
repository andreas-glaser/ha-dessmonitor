"""What a diagnostics download says about local control.

This section is the evidence two different jobs depend on. A failed write is
diagnosed from the recorded outcomes, and a devcode profile's
``local_control_settings`` is declared from the pairing report - which is the
only thing that connects a cloud control's field id to the local setting that
writes the same register.
"""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntry

from custom_components.dessmonitor import diagnostics as diagnostics_platform
from custom_components.dessmonitor.const import (
    CONF_CONNECTION_TYPE,
    CONF_LOCAL_CONTROL,
    CONNECTION_TYPE_LOCAL,
    DOMAIN,
    LOCAL_CONTROL_ENABLED,
)
from custom_components.dessmonitor.local.settings import pairing_candidates
from custom_components.dessmonitor.local.writer import SettingsSnapshot, WriteOutcome

SERIAL = "SN-LOCAL"


def _snapshot(values: dict[str, str] | None = None) -> SettingsSnapshot:
    """Build a PI18 snapshot the way the backend builds one."""
    from custom_components.dessmonitor.local.p17_settings import settings_for

    ratings = (
        "2300,217,2300,500,217,5000,5000,480,500,540,450,560,540,2,010,060,1,1,1,"
        "9,1,0,0,0,1,00"
    ).split(",")
    enumerations = {"MCHGCR": ("010", "060"), "MUCHGCR": ("002", "010")}
    settings = settings_for(tuple(ratings))
    reported = {
        setting.key: decoded
        for setting in settings
        if (decoded := setting.decode(ratings[setting.index], enumerations)) is not None
    }
    reported.update(values or {})
    return SettingsSnapshot(settings, reported, enumerations, ("battery_type",))


def _local_coordinator(snapshot: SettingsSnapshot | None = None) -> MagicMock:
    """A local coordinator surface, as the diagnostics builder reads it."""
    coordinator = MagicMock()
    coordinator.is_local = True
    coordinator.is_hybrid = False
    coordinator.control_enabled = True
    coordinator.driver_key = "p17"
    # What the entry download reads off the coordinator itself. A local entry
    # is its own single transport, so the same object answers for both.
    coordinator.last_update_success = True
    coordinator.update_interval = None
    coordinator.cloud_revision = 3
    coordinator.connected = True
    coordinator.device_code = 258
    coordinator.local_setup_errors = ()
    coordinator.data = {
        SERIAL: {
            "collector": {"pn": "PN-LOCAL", "fireware": "Local"},
            "device": {
                "devcode": 2452,
                "devaddr": 1,
                "alias": "Local Inverter 1",
                "connection_type": "local",
            },
            "data": [{"title": "Battery Voltage", "val": 54.4, "unit": "V"}],
        }
    }
    coordinator.settings_snapshot = lambda serial: (
        snapshot if serial == SERIAL else None
    )
    coordinator.settings_error = lambda _serial: None
    coordinator.write_history = lambda _serial: [
        WriteOutcome(
            key="battery_bulk_voltage",
            command="MCHGV",
            requested="57.0",
            acknowledged=True,
            verified=True,
            reported="57.0",
            elapsed_ms=120,
        ).as_dict()
    ]
    # A local entry keeps no cloud summary bookkeeping at all.
    del coordinator.summary_points_not_merged
    return coordinator


def _entry() -> MagicMock:
    entry = MagicMock()
    entry.entry_id = "entry-local"
    entry.data = {CONF_CONNECTION_TYPE: CONNECTION_TYPE_LOCAL}
    entry.options = {CONF_LOCAL_CONTROL: LOCAL_CONTROL_ENABLED}
    return entry


async def test_a_local_entry_can_download_diagnostics_at_all(
    hass: HomeAssistant,
) -> None:
    """The regression that made the button fail on exactly the wrong entries.

    Both diagnostics hooks reached for the cloud summary bookkeeping without
    checking, and a local-only entry has none, so "Download diagnostics"
    raised - on the entries whose owners are asked for a download most often.
    """
    coordinator = _local_coordinator(_snapshot())
    hass.data[DOMAIN] = {"entry-local": coordinator}

    report = await diagnostics_platform.async_get_device_diagnostics(
        hass, _entry(), DeviceEntry(identifiers={(DOMAIN, SERIAL)})
    )

    assert report["device_info"]["device_code"] == 2452
    assert report["raw_data_points"] == 1


async def test_the_download_reports_what_the_inverter_says_it_can_write(
    hass: HomeAssistant,
) -> None:
    """Reported settings, accepted limits, and the ones it did not report."""
    coordinator = _local_coordinator(_snapshot())
    hass.data[DOMAIN] = {"entry-local": coordinator}

    report = await diagnostics_platform.async_get_device_diagnostics(
        hass, _entry(), DeviceEntry(identifiers={(DOMAIN, SERIAL)})
    )
    local = report["local_control"]

    assert local["enabled"] is True
    assert local["protocol"] == "p17"
    assert local["reported"]["battery_bulk_voltage"] == "56.0"
    assert local["not_reported"] == ["battery_type"]
    assert local["accepted_values"]["MCHGCR"] == ["010", "060"]
    assert local["writes"][-1]["verified"] is True
    assert local["writes"][-1]["command"] == "MCHGV"
    # Nothing identifying is added by this section.
    assert SERIAL not in json.dumps(report)


async def test_a_read_only_entry_says_so_and_nothing_more(
    hass: HomeAssistant,
) -> None:
    """With the option off there is no settings block to report."""
    coordinator = _local_coordinator(None)
    coordinator.control_enabled = False
    hass.data[DOMAIN] = {"entry-local": coordinator}

    report = await diagnostics_platform.async_get_device_diagnostics(
        hass, _entry(), DeviceEntry(identifiers={(DOMAIN, SERIAL)})
    )

    assert report["local_control"] == {"enabled": False}


async def test_a_failed_settings_read_is_reported_as_the_reason(
    hass: HomeAssistant,
) -> None:
    """An inverter that did not answer is distinguished from one turned off."""
    coordinator = _local_coordinator(None)
    coordinator.settings_error = lambda _serial: "PIRI timed out"
    hass.data[DOMAIN] = {"entry-local": coordinator}

    report = await diagnostics_platform.async_get_device_diagnostics(
        hass, _entry(), DeviceEntry(identifiers={(DOMAIN, SERIAL)})
    )

    assert report["local_control"] == {"enabled": True, "error": "PIRI timed out"}


async def test_a_cloud_entry_has_no_local_control_section(
    hass: HomeAssistant,
) -> None:
    """A cloud-only entry's download is unchanged by any of this."""
    coordinator = MagicMock()
    coordinator.is_local = False
    coordinator.summary_points_not_merged = {}
    coordinator.data = {
        "SN-CLOUD": {
            "collector": {"pn": "PN-1"},
            "device": {"devcode": 6544, "devaddr": 1, "alias": "Inverter"},
            "data": [{"title": "Battery Voltage", "val": "53.1", "unit": "V"}],
        }
    }
    coordinator.api.get_device_control_fields = AsyncMock(return_value={})
    coordinator.api.get_device_parameters = AsyncMock(return_value={})
    entry = MagicMock(entry_id="entry-cloud", data={}, options={})
    hass.data[DOMAIN] = {"entry-cloud": coordinator}

    report = await diagnostics_platform.async_get_device_diagnostics(
        hass, entry, DeviceEntry(identifiers={(DOMAIN, "SN-CLOUD")})
    )

    assert "local_control" not in report


def test_the_pairing_report_names_the_control_a_setting_matches() -> None:
    """A name that normalises to the same string is reported as the pairing.

    This is what the hybrid coordinator pairs on, so the download shows an
    owner's maintainer exactly which controls will take the local link.
    """
    snapshot = _snapshot()
    controls = {
        "Battery Bulk Voltage": {"id": "bse_bulk", "type": "value"},
        "Bulk Charging Voltage": {"id": "vendor_bulk", "type": "value"},
    }
    values = {"bse_bulk": "56.0", "vendor_bulk": "56.0"}

    report = {
        item["setting"]: item
        for item in pairing_candidates(
            snapshot.settings, snapshot.values, controls, values
        )
    }

    bulk = report["battery_bulk_voltage"]
    assert bulk["paired_by_name"] == "bse_bulk"
    assert bulk["reported"] == "56.0"
    assert bulk["command"] == "MCHGV"
    # The vendor's own spelling is a candidate, because the figures agree, and
    # a candidate is not a declaration.
    candidates = {item["control"]: item for item in bulk["candidates"]}
    assert candidates["Bulk Charging Voltage"]["name_matches"] is False
    assert candidates["Battery Bulk Voltage"]["name_matches"] is True


def test_the_pairing_report_does_not_pair_a_selection_by_its_code() -> None:
    """Every one of these selections reads 0, 1 or 2, so agreement proves nothing."""
    snapshot = _snapshot()
    controls = {"Some Other Control": {"id": "other", "type": "options"}}

    report = {
        item["setting"]: item
        for item in pairing_candidates(
            snapshot.settings, snapshot.values, controls, {"other": "1"}
        )
    }

    assert report["output_source_priority"]["reported"] == "1"
    assert report["output_source_priority"]["candidates"] == []


def test_a_setting_with_no_cloud_counterpart_is_still_listed() -> None:
    """The report covers every setting, so a missing pairing is visible."""
    snapshot = _snapshot()

    report = pairing_candidates(snapshot.settings, snapshot.values, {}, {})

    assert {item["setting"] for item in report} >= set(snapshot.values)
    assert all(item["candidates"] == [] for item in report)


async def test_a_hybrid_entry_reports_the_paired_local_inverter(
    hass: HomeAssistant,
) -> None:
    """The section describes the inverter the readings are coming from.

    A hybrid entry's cloud serial and local serial are usually different
    strings, and the pairing reuses the telemetry overlay's own matching, so
    the settings reported here belong to the inverter whose measurements are
    published under this device.
    """
    from unittest.mock import patch

    from custom_components.dessmonitor.const import (
        CONF_LOCAL_COLLECTOR_IP,
        CONF_LOCAL_LISTEN_IP,
        CONF_LOCAL_TCP_PORT,
        CONF_LOCAL_UDP_PORT,
    )
    from custom_components.dessmonitor.local.hybrid import DessMonitorHybridCoordinator

    api = MagicMock(token="token", secret="secret", close=AsyncMock())
    api.get_device_control_fields = AsyncMock(
        return_value={"Battery Bulk Voltage": {"id": "bse_bulk", "type": "value"}}
    )
    api.get_device_parameters = AsyncMock(return_value={})
    coordinator = DessMonitorHybridCoordinator(
        hass,
        api,
        300,
        {
            CONF_LOCAL_LISTEN_IP: "127.0.0.1",
            CONF_LOCAL_COLLECTOR_IP: "127.0.0.2",
            CONF_LOCAL_TCP_PORT: 0,
            CONF_LOCAL_UDP_PORT: 9,
            CONF_LOCAL_CONTROL: LOCAL_CONTROL_ENABLED,
        },
        "entry-hybrid",
    )
    coordinator.data = {
        "CLOUD-SN": {
            "collector": {"pn": "PN-1"},
            "device": {"devcode": 2452, "devaddr": 1, "alias": "Main"},
            "data": [{"title": "Battery Voltage", "val": 54.4, "unit": "V"}],
        }
    }
    local = coordinator.locals[0]
    local.async_set_updated_data(
        {
            "LOCAL-SN": {
                "collector": {"pn": "PN-1"},
                "device": {"devcode": 2452, "devaddr": 1},
                "data": [],
            }
        }
    )
    local._settings["LOCAL-SN"] = _snapshot()
    hass.data[DOMAIN] = {"entry-hybrid": coordinator}
    entry = MagicMock(entry_id="entry-hybrid", data={}, options={})

    try:
        report = await diagnostics_platform.async_get_device_diagnostics(
            hass, entry, DeviceEntry(identifiers={(DOMAIN, "CLOUD-SN")})
        )
    finally:
        await coordinator.async_shutdown()

    local_control = report["local_control"]
    assert local_control["enabled"] is True
    assert local_control["reported"]["battery_bulk_voltage"] == "56.0"
    # The cloud control that will take the local link is named here, which is
    # what a maintainer declares in the devcode profile.
    pairing = {item["setting"]: item for item in local_control["cloud_pairing"]}
    assert pairing["battery_bulk_voltage"]["paired_by_name"] == "bse_bulk"


async def test_the_entry_download_carries_the_local_control_section(
    hass: HomeAssistant,
) -> None:
    """Only the device button produced this evidence (#87).

    The support guide names the entry download first, and an owner who
    attached it sent nothing about the settings their inverter reports, the
    writes it refused, or which cloud control each setting pairs with - which
    is what a local-control report needs to be answered from one file.
    """
    coordinator = _local_coordinator(_snapshot())
    hass.data[DOMAIN] = {"entry-local": coordinator}

    report = await diagnostics_platform.async_get_config_entry_diagnostics(
        hass, _entry()
    )

    (device,) = report["devices"]
    assert device["local_control"]["enabled"] is True
    assert device["local_control"]["reported"]["battery_bulk_voltage"] == "56.0"
    assert json.loads(json.dumps(report))["devices"][0]["local_control"][
        "protocol"
    ] == ("p17")


def test_the_download_reads_the_declarations_off_the_devcode_profile() -> None:
    """The section is built for one device, so it reports that devcode's own.

    The profile is reached through the devcode the download already carries
    for the device; devcode 2449 is the one whose charger priority is paired
    by declaration (#88).
    """
    from custom_components.dessmonitor import _local_control_diagnostics

    coordinator = _local_coordinator(_snapshot())
    controls = {
        "Charging Source Priority": {"id": "bat_charging_source", "value": "12339"},
        "Battery Bulk Voltage": {"id": "bse_bulk", "value": "56.0"},
    }

    report = _local_control_diagnostics(coordinator, SERIAL, controls, 2449)
    pairing = {item["setting"]: item for item in report["cloud_pairing"]}

    assert pairing["charger_source_priority"]["declared_by_profile"] == (
        "bat_charging_source"
    )
    assert pairing["charger_source_priority"]["declared_option_values"] == {
        "12337": "1",
        "12338": "2",
        "12339": "3",
    }
    assert pairing["battery_bulk_voltage"]["declared_by_profile"] is None


def test_the_pairing_report_names_what_the_profile_already_declares() -> None:
    """A declared pairing read as an absence until it was reported (#88).

    Devcode 2449's charger priority is paired by declaration, because the
    cloud spells it "Charging Source Priority" against the command's "Charger
    Source Priority". Its entry carried ``paired_by_name`` null and no
    candidates - indistinguishable from a setting nothing pairs with, which
    is what the maintainer reading this section is looking for.
    """
    snapshot = _snapshot()
    controls = {"Charging Source Priority": {"id": "bat_charging_source"}}

    report = {
        item["setting"]: item
        for item in pairing_candidates(
            snapshot.settings,
            snapshot.values,
            controls,
            {"bat_charging_source": "12339"},
            snapshot.enumerations,
            {"bat_charging_source": "charger_source_priority"},
            {"bat_charging_source": {"12339": "3"}},
        )
    }

    charger = report["charger_source_priority"]
    assert charger["paired_by_name"] is None
    assert charger["declared_by_profile"] == "bat_charging_source"
    # The vocabulary is the second declaration, and a pairing without it
    # still sends the selection over the cloud (#87).
    assert charger["declared_option_values"] == {"12339": "3"}
    # A setting the profile says nothing about reports the absence plainly.
    assert report["battery_bulk_voltage"]["declared_by_profile"] is None
    assert "declared_option_values" not in report["output_source_priority"]


def test_the_pairing_report_names_both_option_vocabularies() -> None:
    """A selection code means nothing without the list it came from (#87).

    Declaring ``local_control_option_values`` means stating which local option
    each cloud option code is, and a report that shows the cloud's list and
    not the command's cannot be read that way round.
    """
    snapshot = _snapshot()
    report = {
        item["setting"]: item
        for item in pairing_candidates(
            snapshot.settings,
            snapshot.values,
            {
                "Output Source Priority": {
                    "id": "bse_output_source_priority",
                    "type": "options",
                    "options": {"0": "Solar-Utility-Battery"},
                }
            },
            {"bse_output_source_priority": "0"},
            snapshot.enumerations,
        )
    }

    assert report["output_source_priority"]["options"] == {
        "0": "Solar → Utility → Battery",
        "1": "Solar → Battery → Utility",
    }
    # An enumerated quantity is reported as the inverter listed it, not empty.
    assert report["max_charging_current"]["options"] == {"010": "10 A", "060": "60 A"}
    # A setpoint has no option list to report.
    assert "options" not in report["battery_bulk_voltage"]


def test_the_pairing_report_names_a_list_quantity_at_the_same_figure() -> None:
    """A quantity offered as a list is paired on its figure, so report it.

    ``local_option_for`` has always translated these on the figure - the
    charging current the inverter reports as "060" is the platform's "60.0" -
    but the report treated every option-kind setting as a selection whose
    codes prove nothing. Devcode 2428's Max AC Charging Current therefore came
    back with an empty candidate list beside a cloud control holding its exact
    value, and the pairing had to be found by reading the file (#99).
    """
    snapshot = _snapshot({"max_ac_charging_current": "060"})
    controls = {
        "Max. AC Charging Current": {"id": "bat_ac_charging_current", "type": "options"},
        "Output Voltage": {"id": "grd_output_voltage", "type": "value"},
    }
    values = {"bat_ac_charging_current": "60.0", "grd_output_voltage": "230.0"}

    report = {
        item["setting"]: item
        for item in pairing_candidates(
            snapshot.settings, snapshot.values, controls, values
        )
    }

    entry = report["max_ac_charging_current"]
    assert entry["unit"] == "A"
    assert entry["reported"] == "060"
    candidates = {item["control"]: item for item in entry["candidates"]}
    assert candidates["Max. AC Charging Current"]["name_matches"] is False
    # Still nothing for the selections, whose codes agreeing means nothing.
    assert report["output_source_priority"]["candidates"] == []


def test_a_figure_match_is_dropped_when_the_two_sides_measure_differently() -> None:
    """50.0 V and 50.0 Hz are the same figure and not the same register.

    A setpoint pairing has only its figure to go on, and on devcode 2449 that
    figure is 50.0 on both Battery Re-Charge Voltage and Output Frequency, so
    the voltage setpoint reported the frequency control as a candidate (#99).
    The platform declares no unit for either - 35 of that devcode's 39
    controls carry none - so what answers for the control is the reading its
    name resolves to, and "Output Frequency" resolves to one measured in Hz.
    """
    snapshot = _snapshot()
    controls = {
        "Output Frequency": {"id": "gd_bse_output_frequency", "type": "options"},
        "Back to Grid Voltage": {"id": "bat_battery_charging_voltage", "type": "value"},
    }
    values = {"gd_bse_output_frequency": "50.0", "bat_battery_charging_voltage": "50.0"}

    report = {
        item["setting"]: item
        for item in pairing_candidates(
            snapshot.settings, snapshot.values, controls, values
        )
    }

    entry = report["battery_recharge_voltage"]
    assert entry["unit"] == "V"
    assert entry["reported"] == "50.0"
    named = {item["control"] for item in entry["candidates"]}
    # The frequency is gone and the voltage at the same figure is still there:
    # a setpoint name the readings do not know says nothing about its unit,
    # and a candidate list that drops a real pairing is the worse failure.
    assert "Output Frequency" not in named
    assert "Back to Grid Voltage" in named


def test_a_control_that_declares_its_own_unit_is_believed_over_its_name() -> None:
    """The platform's unit is the first authority where it fills one in."""
    snapshot = _snapshot()
    controls = {
        "Charging Current Limit": {"id": "amps", "type": "value", "unit": "A"},
        "Some Voltage Setpoint": {"id": "volts", "type": "value", "unit": "V"},
    }
    values = {"amps": "50.0", "volts": "50.0"}

    report = {
        item["setting"]: item
        for item in pairing_candidates(
            snapshot.settings, snapshot.values, controls, values
        )
    }

    named = {item["control"] for item in report["battery_recharge_voltage"]["candidates"]}
    assert named == {"Some Voltage Setpoint"}


def test_a_name_that_matches_pairs_whatever_the_units_say() -> None:
    """The unit test guards the figure, which is the only weak evidence.

    A name that normalises to the same string is what the coordinator pairs
    on, and it is not weakened here: a vendor that spells a control exactly
    like the setting and declares a careless unit still pairs.
    """
    snapshot = _snapshot()
    controls = {
        "Battery Re-Charge Voltage": {"id": "recharge", "type": "value", "unit": "Hz"}
    }

    report = {
        item["setting"]: item
        for item in pairing_candidates(
            snapshot.settings, snapshot.values, controls, {"recharge": "50.0"}
        )
    }

    entry = report["battery_recharge_voltage"]
    assert entry["paired_by_name"] == "recharge"
    assert [item["control"] for item in entry["candidates"]] == [
        "Battery Re-Charge Voltage"
    ]
