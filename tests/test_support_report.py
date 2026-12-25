"""The shared devcode support report (#60).

One builder serves the integration's diagnostics download and the contributor
CLI, so a report from either path classifies support, redacts identifiers and
signs itself the same way.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from custom_components.dessmonitor.support_report import (
    PARTIAL,
    REPORT_VERSION,
    SUPPORTED,
    UNSUPPORTED,
    build_support_report,
    is_identifier_name,
    without_identifying_values,
    report_checksum,
    short_identity,
)

SERIAL = "SN-0001-REPORTER"
COLLECTOR = "Q0000000000000"


def _readings() -> list[dict[str, object]]:
    return [
        {"title": "Battery Voltage", "val": "53.1", "unit": "V"},
        {"title": "SOC", "val": "37", "unit": "%"},
        {"title": "Timestamp", "val": "2026-11-02 10:00:39", "unit": ""},
        {"title": "Protocol Number", "val": "3", "unit": ""},
        {"title": "Devise serial number", "val": SERIAL, "unit": ""},
    ]


def test_a_devcode_with_no_profile_is_unsupported() -> None:
    report = build_support_report(devcode=9999, readings=_readings())

    assert report["support"]["status"] == UNSUPPORTED
    assert report["support"]["profile"] is None
    assert report["support"]["known_inverters"] == []
    assert report["report_version"] == REPORT_VERSION


def test_a_profile_that_drops_a_unit_carrying_reading_is_partial() -> None:
    """The #56 shape: a profile exists, so nothing warns, and readings vanish."""
    readings = _readings() + [
        {"title": "Daily Generation", "val": "10.2", "unit": "kWh"}
    ]

    report = build_support_report(devcode=6515, readings=readings)

    assert report["support"]["status"] == PARTIAL
    assert report["support"]["unresolved_with_unit"] == [
        {"title": "Daily Generation", "unit": "kWh", "sample": "10.2"}
    ]
    assert report["support"]["profile"]
    assert "Maxsky EM11000 11kW 48V" in report["support"]["known_inverters"]


def test_a_profile_whose_readings_all_resolve_is_supported() -> None:
    report = build_support_report(devcode=6515, readings=_readings())

    assert report["support"]["status"] == SUPPORTED
    assert report["support"]["resolved"] == 2
    # Timestamp is published as an attribute of every sensor and a serial
    # number names the hardware rather than measuring it, so neither is a
    # reading that could reach a sensor and neither is counted among them.
    assert report["support"]["total"] == len(_readings()) - 2
    assert report["support"]["excluded"]["attribute_readings"] == 2
    # A setting is listed, rather than counted as a dropped reading.
    assert "Protocol Number" in report["support"]["unresolved_without_unit"]


def test_an_identity_reading_is_not_reported_as_dropped() -> None:
    """A serial number reaches no sensor and never should (#61).

    It was counted among the readings that reach nothing, which on devcode
    2376 made a fully mapped collector report three.
    """
    report = build_support_report(devcode=6515, readings=_readings())

    assert "Devise serial number" not in report["support"]["unresolved_without_unit"]
    assert all(
        item["title"] != "Devise serial number"
        for item in report["support"]["unresolved_with_unit"]
    )


def test_a_reading_published_as_an_attribute_is_not_reported_as_dropped() -> None:
    """Timestamp becomes last_updated on every sensor, so it is not missing."""
    report = build_support_report(devcode=6515, readings=_readings())

    assert "Timestamp" not in report["support"]["unresolved_without_unit"]
    assert all(
        item["title"] != "Timestamp"
        for item in report["support"]["unresolved_with_unit"]
    )


def test_every_reading_records_its_unit_and_what_it_resolves_to() -> None:
    """A CLI analysis keeps a unit for the first twenty readings only (#60)."""
    readings = [
        {"title": f"Battery Voltage", "val": "53.1", "unit": "V"},
        *(
            {"title": f"Filler {index}", "val": str(index), "unit": "W"}
            for index in range(30)
        ),
        {"title": "SOC", "val": "37", "unit": "%"},
    ]

    report = build_support_report(devcode=6515, readings=readings)

    assert len(report["readings"]) == 32
    assert all(row["unit"] for row in report["readings"])
    assert report["readings"][0]["resolved_key"] == "Battery Voltage"
    assert report["readings"][-1]["resolved_key"] == "SOC"
    assert report["readings"][1]["resolved_key"] is None


def test_identifiers_are_hashed_and_their_values_blanked() -> None:
    report = build_support_report(
        devcode=6515,
        readings=_readings(),
        device_serial=SERIAL,
        collector_product_number=COLLECTOR,
    )

    serialized = json.dumps(report)
    assert SERIAL not in serialized
    assert COLLECTOR not in serialized
    assert report["device_identity"] == short_identity(SERIAL)
    assert report["collector_identity"] == short_identity(COLLECTOR)
    assert report["device_identity"].startswith("sha256:")


def test_the_same_device_hashes_to_the_same_identity_across_reports() -> None:
    """Two downloads must be correlatable without disclosing a serial."""
    first = build_support_report(devcode=6515, readings=[], device_serial=SERIAL)
    second = build_support_report(devcode=6515, readings=[], device_serial=SERIAL)

    assert first["device_identity"] == second["device_identity"]
    assert first["device_identity"] != short_identity("SN-0002-REPORTER")


def test_control_and_local_sections_appear_only_when_supplied() -> None:
    bare = build_support_report(devcode=6515, readings=_readings())
    assert "control_fields" not in bare
    assert "parameters" not in bare
    assert "local" not in bare

    full = build_support_report(
        devcode=6515,
        readings=_readings(),
        control_fields={"Output priority": {"type": "options", "id": "los_output_"}},
        parameters={"Battery Current": {"val": "1.2"}},
        local={"driver": "pi30", "sensor_count": 34},
    )
    assert full["control_fields"][0]["name"] == "Output priority"
    assert full["parameters"][0]["name"] == "Battery Current"
    assert full["local"] == {"driver": "pi30", "sensor_count": 34}


def test_the_checksum_covers_the_report_it_ships_with() -> None:
    report = build_support_report(devcode=6515, readings=_readings())

    assert report["checksum"] == report_checksum(report)

    edited = dict(report)
    edited["devcode"] = 6544
    assert edited["checksum"] != report_checksum(edited)


@pytest.mark.parametrize(
    "name,expected",
    [
        ("Devise serial number", True),
        ("Device Serial Number", True),
        ("id", True),
        ("collector alias", True),
        ("token", True),
        # Devcode 567's electronic serial number, under both spellings the
        # download carried it (#89).
        ("Device e-SN", True),
        ("e-SN", True),
        ("sn", True),
        # Settings menu codes, spelled the ways devcodes 2537 and 518 do.
        ("Password input", True),
        ("User password setting value", True),
        ("hml_password_setting", True),
        ("Battery Voltage", False),
        ("Grid frequency", False),
    ],
)
def test_identifier_names_are_recognized(name: str, expected: bool) -> None:
    assert is_identifier_name(name) is expected


def test_the_electronic_serial_number_does_not_reach_the_file() -> None:
    """Devcode 567 reports it as a reading and advertises it as a control.

    Neither seam blanked it, so the serial was in the attached file in plain
    text and the owner removed it by hand - which broke the checksum their
    report is signed with, and with it the only thing that makes a committed
    evidence file checkable (#89).
    """
    serial = "ESN-0001-REPORTER"
    report = build_support_report(
        devcode=567,
        readings=[
            {"title": "Device e-SN", "val": serial, "unit": ""},
            {"title": "Grid Frequency", "val": "49.97", "unit": "Hz"},
        ],
        control_fields={"Device e-SN": {"value": serial, "unit": "", "id": "sn"}},
    )

    assert serial not in json.dumps(report)
    assert report["readings"][0] == {
        "title": "Device e-SN",
        "value": "",
        "unit": "",
        "resolved_key": None,
        "sensor_unit": None,
    }
    assert report["control_fields"][0]["value"] == ""


def test_a_control_whose_identifying_name_is_only_its_id_is_blanked() -> None:
    """The id and the display name are two spellings of one field.

    Matching on the name alone let devcode 567's serial through under a
    display name no suffix rule would catch.
    """
    report = build_support_report(
        devcode=567,
        readings=[],
        control_fields={"Machine code": {"value": "ESN-0001", "id": "device_sn"}},
    )

    assert report["control_fields"][0]["value"] == ""


def test_a_password_that_was_never_read_still_says_so() -> None:
    """Blank means redacted, and the download counts the unread ones."""
    fields = without_identifying_values(
        {"Password input": {"value": "Not read"}, "User password": {"value": "7391"}}
    )

    assert fields["Password input"]["value"] == "Not read"
    assert fields["User password"]["value"] == ""


def test_the_module_loads_without_the_integration_package() -> None:
    """The contributor CLI loads this file by path, with no Home Assistant.

    Importing `custom_components.dessmonitor` runs the integration's package
    init, which imports Home Assistant, and a reporter installs only the CLI's
    own requirements.
    """
    path = (
        Path(__file__).resolve().parents[1]
        / "custom_components"
        / "dessmonitor"
        / "support_report.py"
    )
    spec = importlib.util.spec_from_file_location("standalone_support_report", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    assert module.is_identifier_name("Devise serial number") is True
    assert module.short_identity(SERIAL) == short_identity(SERIAL)
    assert module.analysis_checksum({"devcode": 6515})


def test_the_counts_describe_one_population() -> None:
    """ "Maps N of M readings" has to be arithmetic a reader can check.

    ``resolved`` counted distinct entity keys while ``total`` counted raw
    rows, so a collector that reports one title twice - devcode 2376 repeats
    "Output frequency" and "Battery Current" - looked as if readings were
    being dropped, in the diagnostics file and in the Repairs card text
    (#60). Rows that reach an entity, plus rows that reach nothing, are now
    the readings counted.
    """
    readings = [
        {"title": "Battery Voltage", "val": "53.1", "unit": "V"},
        # The same reading twice: two rows, one entity.
        {"title": "Battery Voltage", "val": "53.1", "unit": "V"},
        {"title": "SOC", "val": "37", "unit": "%"},
        {"title": "Protocol Number", "val": "3", "unit": ""},
        # Published as an attribute, so not a reading that could reach one.
        {"title": "Timestamp", "val": "2026-11-02 10:00:39", "unit": ""},
    ]

    support = build_support_report(devcode=6515, readings=readings)["support"]

    unresolved_rows = sum(
        1
        for row in build_support_report(devcode=6515, readings=readings)["readings"]
        if not row["resolved_key"] and row["title"] != "Timestamp"
    )
    assert support["resolved"] == 3
    assert support["total"] == 4
    assert support["total"] - support["resolved"] == unresolved_rows
    # The entities those readings reach, which is the smaller number.
    assert support["sensors"] == 2


def test_a_setting_the_profile_declares_is_not_reported_as_a_dropped_reading() -> None:
    """Devcode 2452 returns its own setpoints among the telemetry (#53).

    Five of them are the values of controls the account publishes as number and
    select entities, and all of them carry a unit, so the card told the owner
    that fourteen readings were missing while nothing was.
    """
    readings = [
        {"title": "Battery Voltage", "val": "53.1", "unit": "V"},
        {"title": "Battery bulk voltage", "val": "56.5", "unit": "V"},
        {"title": "Battery float voltage", "val": "56.5", "unit": "V"},
        {
            "title": "Low DC cut off voltage on second output",
            "val": "48.0",
            "unit": "V",
        },
    ]

    report = build_support_report(devcode=2452, readings=readings)
    support = report["support"]

    assert support["status"] == SUPPORTED
    assert support["unresolved_with_unit"] == []
    # One reading, and the three settings counted in neither column.
    assert (support["resolved"], support["total"]) == (1, 1)
    # They stay in the readings list, so a maintainer still sees the values.
    assert [row["title"] for row in report["readings"]] == [
        row["title"] for row in readings
    ]


def test_a_setting_declared_by_another_devcode_is_still_a_dropped_reading() -> None:
    """Each profile declares its own settings; a title is not settings-shaped."""
    readings = [{"title": "Battery bulk voltage", "val": "56.5", "unit": "V"}]

    report = build_support_report(devcode=6515, readings=readings)

    assert report["support"]["status"] == PARTIAL
    assert report["support"]["unresolved_with_unit"] == [
        {"title": "Battery bulk voltage", "unit": "V", "sample": "56.5"}
    ]


def test_the_counts_add_up_even_when_rows_are_excluded() -> None:
    """A reader must be able to reconstruct "maps N of M readings".

    Four classes of row are left out of ``total``: an attribute of another
    entity, a declared setting, a reading the hardware never fills, and a blank
    title. Without the breakdown the numbers simply did not add up, which is
    the complaint that produced report version 5 in the first place (#60).
    """
    readings = [
        {"title": "Battery Voltage", "val": "53.1", "unit": "V"},
        # The same reading twice: two rows, one entity, both counted.
        {"title": "Battery Voltage", "val": "53.2", "unit": "V"},
        # Two rows of one unresolved title: the list below deduplicates them,
        # the count must not.
        {"title": "Mystery Reading", "val": "1", "unit": ""},
        {"title": "Mystery Reading", "val": "2", "unit": ""},
        {"title": "Timestamp", "val": "2026-11-05 10:00:39", "unit": ""},
    ]

    support = build_support_report(devcode=6515, readings=readings)["support"]

    assert support["resolved"] + support["unresolved"] == support["total"]
    assert support["total"] == 4
    assert support["excluded"] == {
        "attribute_readings": 1,
        "declared_settings": 0,
        "declared_absent": 0,
    }
    assert support["unresolved_without_unit"] == ["Mystery Reading"]
    assert support["sensors"] == 1


def test_a_declared_setting_is_counted_under_its_own_exclusion() -> None:
    """The breakdown names which exclusion each row fell under (#53)."""
    readings = [
        {"title": "Battery Voltage", "val": "53.1", "unit": "V"},
        {"title": "Battery bulk voltage", "val": "56.5", "unit": "V"},
        {"title": "Timestamp", "val": "2026-11-05 10:00:39", "unit": ""},
    ]

    support = build_support_report(devcode=2452, readings=readings)["support"]

    assert support["excluded"] == {
        "attribute_readings": 1,
        "declared_settings": 1,
        "declared_absent": 0,
    }
    assert support["resolved"] + support["unresolved"] == support["total"] == 1


def test_a_reading_the_hardware_never_fills_is_not_a_missing_reading() -> None:
    """An idle phase carries a unit and is not a reading going astray (#58).

    Devcode 4743 reports the S and T phases of a unit whose own
    ``InverterType`` reads ``Single-phase Grid-Connected Inverter``, and a
    per-string PV power it leaves at 0 while the string produces. Every
    reading in a diagnostics download carries its unit, so these counted as
    readings that reached no entity: the owner in #58 saw a Repairs card
    saying sixteen readings were missing while every sensor he looked at
    worked.
    """
    readings = [
        {"title": "Inverter R-phase voltage", "val": "248.4", "unit": "V"},
        {"title": "Total PV power", "val": "424", "unit": "W"},
        {"title": "Inverter S-phase voltage", "val": "0.0", "unit": "V"},
        {"title": "Inverter T-phase voltage", "val": "0.0", "unit": "V"},
        {"title": "Load S-phase voltage", "val": "0.0", "unit": "V"},
        {"title": "PV1 power", "val": "0", "unit": "W"},
    ]

    support = build_support_report(devcode=4743, readings=readings)["support"]

    assert support["status"] == "supported"
    assert support["unresolved_with_unit"] == []
    assert support["excluded"]["declared_absent"] == 4
    assert support["resolved"] + support["unresolved"] == support["total"] == 2


def test_a_declaration_cannot_hide_a_reading_that_is_simply_dropped() -> None:
    """Only the declared titles are excused, not their neighbours.

    The declaration is per title and from evidence, so a reading nobody has
    looked at still raises the card it should.
    """
    readings = [
        {"title": "Inverter S-phase voltage", "val": "0.0", "unit": "V"},
        {"title": "Something Nobody Mapped", "val": "7", "unit": "A"},
    ]

    support = build_support_report(devcode=4743, readings=readings)["support"]

    assert support["status"] == "partial"
    assert support["unresolved_with_unit"] == [
        {"title": "Something Nobody Mapped", "unit": "A", "sample": "7"}
    ]


def test_a_normalized_download_carries_the_device_control_names() -> None:
    """The maintainer tooling classifies a title against this (#61).

    A reading that is one of the device's own settings must not be counted as
    a dropped reading, and the download that reports the title also reports
    the control template, so the record carries both.
    """
    from custom_components.dessmonitor.support_report import normalized_reports

    report = build_support_report(
        devcode=2477,
        readings=[{"title": "Buzzer Alarm", "val": "Enable", "unit": ""}],
        control_fields={
            "Buzzer Alarm": {"type": "options", "id": "bz_alarm"},
            "Battery Type": {"type": "options", "id": "bat_type"},
        },
    )

    (record,) = normalized_reports(report)

    # In the order the report lists them, which is the order it sorts them in.
    assert record["controls"] == ["Battery Type", "Buzzer Alarm"]
    assert record["checksum_valid"] is True


def test_a_malformed_control_row_is_skipped_rather_than_reported() -> None:
    """The names are read back from a file a reporter attached."""
    from custom_components.dessmonitor.support_report import _control_names

    assert _control_names(
        [
            {"name": " Buzzer Alarm "},
            {"name": ""},
            {"value": "no name"},
            "not a row",
        ]
    ) == ["Buzzer Alarm"]
    assert _control_names(None) == []
    assert _control_names({"Buzzer Alarm": {}}) == []


def test_a_report_without_a_control_template_carries_no_names() -> None:
    """A device the platform reports no controls for, as devcode 684 is."""
    from custom_components.dessmonitor.support_report import normalized_reports

    report = build_support_report(
        devcode=684, readings=[{"title": "today energy", "val": "7.6", "unit": "kWh"}]
    )

    (record,) = normalized_reports(report)

    assert record["controls"] == []


def test_the_cloud_figure_the_merge_dropped_is_carried_and_checksummed() -> None:
    """What the dashboard sent for a sensor the device's own reading feeds.

    Without it, "the vendor app shows 1.0 kWh and Home Assistant shows 0.8"
    cannot be answered from the attached file (#58).
    """
    report = build_support_report(
        devcode=4743,
        readings=[{"title": "PV power generation today", "val": "0.8", "unit": "kWh"}],
        summary_not_merged=[
            {"title": "energyToday", "val": 1.0, "unit": "kWh"},
        ],
    )

    assert report["summary_not_merged"] == [
        {"title": "energyToday", "value": "1.0", "unit": "kWh"}
    ]
    assert report_checksum(report) == report["checksum"]


def test_a_device_with_nothing_dropped_carries_no_such_section() -> None:
    report = build_support_report(
        devcode=4743,
        readings=[{"title": "PV power generation today", "val": "0.8", "unit": "kWh"}],
        summary_not_merged=[],
    )

    assert "summary_not_merged" not in report


def test_the_clouds_own_titles_survive_a_local_overlay() -> None:
    """Item 3 of #63: a hybrid download was weak devcode evidence.

    The overlay keeps the local driver's title for every reading it replaces,
    so a hybrid owner's file carried "Battery Voltage" from the PI30 driver
    and the vendor's own spelling for that same reading was gone - and the
    better their setup worked, the less their file said about their devcode.
    """
    report = build_support_report(
        devcode=6515,
        readings=[
            {"title": "Battery Voltage", "val": "53.1", "unit": "V"},
            {"title": "SOC", "val": "37", "unit": "%"},
        ],
        cloud_readings=[
            {
                "title": "Battery voltage",
                "val": "53.0",
                "unit": "V",
                "cloud_provenance": {"endpoint": "queryDeviceLastData"},
            },
            {"title": "Battery capacity", "val": "37", "unit": "%"},
            {"title": "Fan speed 1", "val": "2400", "unit": "RPM"},
        ],
    )

    overlay = report["cloud_under_overlay"]
    assert [row["title"] for row in overlay["readings"]] == [
        "Battery voltage",
        "Battery capacity",
        "Fan speed 1",
    ]
    assert overlay["coverage"]["total"] == 3
    assert overlay["readings"][0]["resolved_key"] == "Battery Voltage"
    assert overlay["readings"][0]["value"] == "53.0"
    assert overlay["readings"][0]["cloud_provenance"] == {
        "endpoint": "queryDeviceLastData",
    }
    assert report["readings"][0]["value"] == "53.1"
    assert "cloud_provenance" not in report["readings"][0]
    # Classified against the devcode, not the local driver, so this says what
    # the profile covers. The local driver resolves its own state of charge
    # and devcode 6515 does not map the cloud's "Battery capacity", which is
    # the kind of gap this section exists to make visible.
    assert {item["title"] for item in overlay["coverage"]["unresolved_with_unit"]} == {
        "Battery capacity",
        "Fan speed 1",
    }
    # The published readings are untouched by it.
    assert [row["title"] for row in report["readings"]] == ["Battery Voltage", "SOC"]


def test_the_overlay_section_is_absent_without_one() -> None:
    """A cloud-only entry publishes the cloud readings themselves."""
    report = build_support_report(devcode=6515, readings=_readings())

    assert "cloud_under_overlay" not in report
    assert (
        "cloud_under_overlay"
        not in build_support_report(devcode=6515, readings=[], cloud_readings=[])
    )


def test_the_overlay_section_discloses_no_identifier() -> None:
    """It is readings, so it is redacted as readings are."""
    report = build_support_report(
        devcode=6515,
        readings=[{"title": "SOC", "val": "37", "unit": "%"}],
        cloud_readings=[
            {"title": "Devise serial number", "val": SERIAL, "unit": ""},
            {"title": "Device e-SN", "val": SERIAL, "unit": ""},
        ],
    )

    assert SERIAL not in json.dumps(report)


def test_the_overlay_section_is_inside_the_checksum() -> None:
    report = build_support_report(
        devcode=6515,
        readings=[{"title": "SOC", "val": "37", "unit": "%"}],
        cloud_readings=[{"title": "Battery capacity", "val": "37", "unit": "%"}],
    )

    assert report["checksum"] == report_checksum(report)

    edited = json.loads(json.dumps(report))
    edited["cloud_under_overlay"]["readings"][0]["title"] = "Something else"
    assert edited["checksum"] != report_checksum(edited)


def test_cloud_provenance_is_allowlisted_and_optional() -> None:
    report = build_support_report(
        devcode=2490,
        readings=[
            {"title": "Battery Voltage", "val": 52},
            {
                "title": "Grid voltage",
                "val": 229.9,
                "cloud_provenance": {
                    "endpoint": "queryDeviceLastData",
                    "record_timestamp": "secret-token",
                    "private": "secret-identifier",
                },
            },
            {
                "title": "Battery current",
                "val": 5,
                "cloud_provenance": {"endpoint": "private-endpoint"},
            },
        ],
    )
    legacy, dated, unknown = report["readings"]
    assert "cloud_provenance" not in legacy
    assert dated["cloud_provenance"] == {"endpoint": "queryDeviceLastData"}
    assert "cloud_provenance" not in unknown
    assert "secret-" not in str(report)
