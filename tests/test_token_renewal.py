"""A token the platform refuses is replaced, not served until its expiry.

The DessMonitor maintenance window of December 2026 invalidated live tokens
early. Every signed request answered ERR_NO_AUTH or ERR_SIGN while the same
account worked in the vendor app, and because the stored expiry was still in
the future nothing in the integration asked for a new token - across reloads
and restarts. Three accounts stayed on a cached snapshot for days (#99, #103).
"""

from __future__ import annotations

import logging
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.dessmonitor.api import (
    TOKEN_REJECTION_REAUTH_INTERVAL_SECONDS,
    DessMonitorAPI,
    DessMonitorError,
)


class _ScriptedSession:
    """Answer each request from a queue of payloads, recording the actions."""

    def __init__(self, payloads: list[dict[str, Any]]) -> None:
        self._payloads = list(payloads)
        self.actions: list[str] = []

    def get(self, url: Any, **_: Any) -> Any:
        text = str(url)
        self.actions.append(text.split("&action=")[1].split("&")[0])
        payload = self._payloads.pop(0) if self._payloads else {"err": 0, "dat": {}}
        response = MagicMock()
        response.raise_for_status = MagicMock()
        response.json = AsyncMock(return_value=payload)
        ctx = MagicMock()
        ctx.__aenter__ = AsyncMock(return_value=response)
        ctx.__aexit__ = AsyncMock(return_value=False)
        return ctx


def _api(payloads: list[dict[str, Any]]) -> tuple[DessMonitorAPI, _ScriptedSession]:
    session = _ScriptedSession(payloads)
    api = DessMonitorAPI("user", "pw", session=session)
    api.token = "stale-token"
    api.secret = "stale-secret"
    api.token_expire = 2**31
    return api, session


_FRESH_LOGIN = {
    "err": 0,
    "dat": {"token": "fresh-token", "secret": "fresh-secret", "expire": 3600},
}


@pytest.mark.parametrize("description", ["ERR_NO_AUTH", "ERR_SIGN"])
async def test_a_refused_token_is_replaced_and_the_request_retried(
    description: str,
) -> None:
    """The platform's two words for a bad token both mean: log in again."""
    api, session = _api(
        [
            {"err": 10, "desc": description},
            _FRESH_LOGIN,
            {"err": 0, "dat": {"plant": []}},
        ]
    )

    result = await api._make_request("queryPlants")

    assert result == {"err": 0, "dat": {"plant": []}}
    assert session.actions == ["queryPlants", "authSource", "queryPlants"]
    assert api.token == "fresh-token"
    assert api.secret == "fresh-secret"


async def test_the_retried_request_is_signed_with_the_new_token() -> None:
    """A retry that replayed the refused signature would be refused again."""
    api, session = _api(
        [{"err": 10, "desc": "ERR_SIGN"}, _FRESH_LOGIN, {"err": 0, "dat": {}}]
    )
    urls: list[str] = []
    original = session.get

    def _record(url: Any, **kwargs: Any) -> Any:
        urls.append(str(url))
        return original(url, **kwargs)

    session.get = _record  # type: ignore[method-assign]

    await api._make_request("queryDeviceLastData")

    assert "token=stale-token" in urls[0]
    assert "token=fresh-token" in urls[2]


async def test_an_error_that_is_not_about_the_token_is_reported_as_it_is() -> None:
    """Only a rejected token justifies spending a login on it."""
    api, session = _api([{"err": 1, "desc": "ERR_FAIL"}])

    with pytest.raises(DessMonitorError):
        await api._make_request("queryDeviceCtrlValue")

    assert session.actions == ["queryDeviceCtrlValue"]
    assert api.token == "stale-token"


async def test_a_login_the_platform_also_refuses_reports_the_original_error() -> None:
    """A platform refusing everything says so once, not twice over."""
    api, session = _api(
        [{"err": 10, "desc": "ERR_NO_AUTH"}, {"err": 10, "desc": "ERR_NO_AUTH"}]
    )

    with pytest.raises(DessMonitorError) as raised:
        await api._make_request("queryPlants")

    assert "ERR_NO_AUTH" in str(raised.value)
    assert session.actions == ["queryPlants", "authSource"]


async def test_one_forced_login_covers_a_whole_round_of_refused_requests() -> None:
    """A cloud refresh asks for many devices; it must not ask to log in once each."""
    api, session = _api(
        [
            {"err": 10, "desc": "ERR_NO_AUTH"},
            {"err": 10, "desc": "ERR_NO_AUTH"},
            {"err": 10, "desc": "ERR_NO_AUTH"},
            {"err": 10, "desc": "ERR_NO_AUTH"},
        ]
    )

    for _ in range(3):
        with pytest.raises(DessMonitorError):
            await api._make_request("queryDeviceLastData")

    assert session.actions.count("authSource") == 1
    assert TOKEN_REJECTION_REAUTH_INTERVAL_SECONDS >= 60


async def test_the_login_action_never_renews_itself() -> None:
    """Re-authenticating in response to a refused login would not terminate."""
    api, session = _api([{"err": 10, "desc": "ERR_NO_AUTH"}])

    with pytest.raises(DessMonitorError):
        await api.authenticate()

    assert session.actions == ["authSource"]


async def test_the_renewal_is_reported_once_at_warning_level(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The owner of an entry that recovers by itself should still see why."""
    api, _ = _api(
        [{"err": 10, "desc": "ERR_NO_AUTH"}, _FRESH_LOGIN, {"err": 0, "dat": {}}]
    )

    with caplog.at_level(logging.WARNING):
        await api._make_request("queryPlants")

    renewals = [
        record
        for record in caplog.records
        if record.levelno == logging.WARNING and "logging in again" in record.message
    ]
    assert len(renewals) == 1
    assert "stale-token" not in caplog.text
    assert "fresh-token" not in caplog.text


async def test_a_request_is_never_signed_without_a_token() -> None:
    """A refused login used to leave the entry signing everything with nothing.

    ``clear_saved_token`` empties the expiry along with the token, and an
    absent expiry is not an expired one, so the only path that asked for a new
    token mid-session never fired again.
    """
    api, session = _api(
        [{"err": 10, "desc": "ERR_NO_AUTH"}, {"err": 10, "desc": "ERR_NO_AUTH"}]
    )

    with pytest.raises(DessMonitorError):
        await api._make_request("queryPlants")
    assert api.token is None

    with pytest.raises(DessMonitorError) as raised:
        await api._make_request("queryPlants")

    assert "Not authenticated" in str(raised.value)
    assert session.actions == ["queryPlants", "authSource"]


async def test_the_gate_opens_again_once_the_interval_has_passed() -> None:
    """A platform that recovers must be found to have recovered."""
    api, session = _api(
        [
            {"err": 10, "desc": "ERR_NO_AUTH"},
            {"err": 10, "desc": "ERR_NO_AUTH"},
            _FRESH_LOGIN,
            {"err": 0, "dat": {"plant": []}},
        ]
    )

    with pytest.raises(DessMonitorError):
        await api._make_request("queryPlants")

    assert api._last_forced_reauth is not None
    api._last_forced_reauth -= TOKEN_REJECTION_REAUTH_INTERVAL_SECONDS + 1

    assert await api._make_request("queryPlants") == {"err": 0, "dat": {"plant": []}}
    assert session.actions == ["queryPlants", "authSource", "authSource", "queryPlants"]
