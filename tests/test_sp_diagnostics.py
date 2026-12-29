"""SP evidence decoding and diagnostics request scope."""

import asyncio
import time
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.dessmonitor.api import DessMonitorAPI, DessMonitorError
from custom_components.dessmonitor.sp_diagnostics import (
    decode_sp_wall_time,
    sp_evidence,
)


@pytest.mark.parametrize(
    ("gts", "wall", "last_data"),
    [
        (1798258965855, "12:22:45.855", "12:22:45"),
        ("1798259265299", "12:27:45.299", "12:27:45"),
        (1798269596036, "15:19:56.036", "15:19:56"),
        (1798273787557, "16:29:47.557", "16:29:47"),
    ],
)
def test_observed_wall_times(gts, wall, last_data):
    stamp = decode_sp_wall_time(gts)
    assert stamp == datetime.fromisoformat(f"2026-12-26T{wall}")
    assert stamp.replace(microsecond=0) == datetime.fromisoformat(
        f"2026-12-26T{last_data}"
    )


@pytest.mark.parametrize("gts", [None, True, {}, "", 1798258965, 1.798e12, -1, 10**30])
def test_invalid_wall_times(gts):
    assert decode_sp_wall_time(gts) is None


def test_rollover_without_host_timezone(monkeypatch):
    if not hasattr(time, "tzset"):
        pytest.skip("POSIX timezone switching")
    try:
        with monkeypatch.context() as patch:
            patch.setenv("TZ", "EST5")
            time.tzset()
            # A synthetic 22:13:20.001 UTC crosses midnight in device wall time.
            assert decode_sp_wall_time(1700000000001) == datetime(
                2023, 11, 15, 6, 13, 20, 1000
            )
    finally:
        time.tzset()


@pytest.mark.parametrize(
    ("failure", "expected"),
    [
        (DessMonitorError("ERR_SYSTEM_EXCEPTION", 3), True),
        (DessMonitorError("ERR_FAIL(send failed)", 1), True),
        (DessMonitorError("ERR_FAIL", None), False),
        (DessMonitorError("ERR_NO_AUTH", 1), False),
        (DessMonitorError("ERR_DEVICE_NOT_FOUND", 1), False),
        (DessMonitorError("Request timed out"), False),
        (DessMonitorError("Request failed (ClientOSError)"), False),
        (None, False),
    ],
)
async def test_sp_is_only_requested_on_qualifying_diagnostic_refusal(failure, expected):
    api = DessMonitorAPI("user", "password", session=MagicMock())
    api.token, api.secret = "token", "secret"
    route = ("collector", 2490, 1, "device")
    rows = [
        {"title": "Power", "unit": "W", "val": 0},
        {"title": "Different unit", "unit": "kW"},
        {"title": "Serial Number", "val": "secret"},
    ]
    api._make_request = AsyncMock(return_value={"dat": rows})
    api._send_signed_request = AsyncMock()
    await api.get_device_last_data(*route)
    api._send_signed_request.assert_not_called()
    # The published snapshot may overwrite points after the API read.
    rows[0]["title"] = "Substituted"
    rows.append({"title": "Summary", "unit": "W"})
    api._send_signed_request.side_effect = [
        failure if failure is not None else {"dat": rows},
        {
            "dat": {
                "gts": 1798258965855,
                "pars": {
                    "group": [
                        {"par": "Power", "unit": "W", "val": 1234},
                        {"par": "Different unit", "unit": "W"},
                        {"par": "Serial Number", "val": "secret"},
                        {"par": "Summary", "unit": "W"},
                    ]
                },
            }
        },
    ]
    result = await api.get_sp_diagnostics(*route)
    assert [call.args[0] for call in api._send_signed_request.await_args_list] == (
        ["queryDeviceLastData", "querySPDeviceLastData"]
        if expected
        else ["queryDeviceLastData"]
    )
    assert result == (
        {"record_wall_time": "2026-12-26T12:22:45.855", "matching_fields": ["Power"]}
        if expected
        else None
    )
    if expected:
        assert api._send_signed_request.await_args.args[1]["i18n"] == "en_US"
    api._make_request.assert_awaited_once()


async def test_failed_sp_is_reported_without_vendor_message():
    api = DessMonitorAPI("user", "password", session=MagicMock())
    api.token, api.secret = "token", "secret"
    api._send_signed_request = AsyncMock(
        side_effect=[
            DessMonitorError("ERR_FAIL", 1),
            DessMonitorError("private failure"),
        ]
    )
    assert await api.get_sp_diagnostics("pn", 2490, 1, "sn") == {
        "status": "request_failed"
    }


async def test_sp_compares_against_last_data_held_when_the_refusal_arrived():
    api = DessMonitorAPI("user", "password", session=MagicMock())
    api.token, api.secret = "token", "secret"
    route = ("pn", 2490, 1, "sn")
    api._make_request = AsyncMock(
        side_effect=[
            {"dat": [{"title": "Before refusal", "unit": "W"}]},
            {"dat": [{"title": "After refusal", "unit": "W"}]},
        ]
    )
    sp_started = asyncio.Event()
    sp_release = asyncio.Event()

    async def signed_request(action, params, **kwargs):
        if action == "queryDeviceLastData":
            raise DessMonitorError("ERR_FAIL", 1)
        assert action == "querySPDeviceLastData"
        sp_started.set()
        await sp_release.wait()
        return {
            "dat": {
                "gts": 1798258965855,
                "pars": {
                    "readings": [
                        {"par": "Before refusal", "unit": "W"},
                        {"par": "After refusal", "unit": "W"},
                    ]
                },
            }
        }

    api._send_signed_request = AsyncMock(side_effect=signed_request)
    await api.get_device_last_data(*route)
    async with asyncio.TaskGroup() as tasks:
        diagnostics = tasks.create_task(api.get_sp_diagnostics(*route))
        await asyncio.wait_for(sp_started.wait(), timeout=2)
        await api.get_device_last_data(*route)
        sp_release.set()

    assert diagnostics.result() == {
        "record_wall_time": "2026-12-26T12:22:45.855",
        "matching_fields": ["Before refusal"],
    }


def test_sp_with_missing_history_or_time():
    assert sp_evidence({"pars": {"group": [{"par": "Power", "unit": "W"}]}}, None) == {
        "record_wall_time": None,
        "matching_fields": None,
    }
    assert sp_evidence({"pars": {"group": 42}}, None) == {"status": "invalid_response"}


@pytest.mark.parametrize("err", [1, "private malformed error code"])
async def test_signed_diagnostics_do_not_renew_on_sp_auth_error(caplog, err):
    api = DessMonitorAPI("user", "password", session=MagicMock())
    api.token, api.secret = "token", "secret"
    api._fetch_json = AsyncMock(
        side_effect=[
            {"err": 3, "desc": "ERR_SYSTEM_EXCEPTION"},
            {"err": err, "desc": "ERR_NO_AUTH(private detail)"},
        ]
    )
    api._ensure_token = AsyncMock()
    api._async_renew_rejected_token = AsyncMock()
    with caplog.at_level("DEBUG"):
        result = await api.get_sp_diagnostics("pn", "2490", "1", "sn")
    assert result == {"status": "request_failed"}
    assert [call.args[0] for call in api._fetch_json.await_args_list] == [
        "queryDeviceLastData",
        "querySPDeviceLastData",
    ]
    api._ensure_token.assert_not_called()
    api._async_renew_rejected_token.assert_not_called()
    assert "private detail" not in caplog.text
    assert "private malformed error code" not in caplog.text
