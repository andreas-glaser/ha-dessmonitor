"""API client for DessMonitor."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import re
import time
from typing import Any
from urllib.parse import quote_plus

import aiohttp
import async_timeout
import yarl
from homeassistant.helpers.storage import Store

from .const import (
    API_PROFILES,
    API_REQUEST_TIMEOUT_SECONDS,
    CONF_API_PROFILE,
    DEFAULT_API_PROFILE,
    UNITS,
    VERSION,
    resolve_api_profile,
)
from .sp_diagnostics import field_identities, sp_evidence
from .support_report import short_identity

_LOGGER = logging.getLogger(__name__)

# Upper bound on collector pages per project, so pagination terminates even if
# the API keeps returning full pages and never reports a total.
MAX_COLLECTOR_PAGES = 20

# The platform's own words for "this token will not do", as every report of it
# quotes them. The vendor publishes no table of its ``err`` numbers, and the
# same number carries different descriptions on the two platforms, so the
# description is the only part of the rejection that can be relied on.
TOKEN_REJECTION_DESCRIPTIONS = ("ERR_NO_AUTH", "ERR_SIGN")

# Shortest gap between two token rejections forcing a fresh login. A platform
# that is refusing every signed request refuses the login too, and a refresh
# every five minutes is a cloud refresh's worth of attempts rather than one
# per request in flight.
TOKEN_REJECTION_REAUTH_INTERVAL_SECONDS = 60


def _is_token_rejection(err: Exception) -> bool:
    """Say whether the platform refused the credentials this request carried."""
    message = str(err).upper()
    return any(word in message for word in TOKEN_REJECTION_DESCRIPTIONS)


def _mask_identifier(value: str | None) -> str:
    """Return a redacted identifier for logging."""
    if not value:
        return "***"
    trimmed = value.strip()
    if len(trimmed) <= 3:
        return "***"
    return f"{trimmed[:3]}***"


class DessMonitorAPI:
    """DessMonitor API client."""

    def __init__(
        self,
        username: str,
        password: str,
        company_key: str = "bnrl_frRFjEz8Mkn",
        session: aiohttp.ClientSession | None = None,
        store: Store | None = None,
        api_profile: str = DEFAULT_API_PROFILE,
    ) -> None:
        """Initialize the API client."""
        self.username = username
        self.password = password
        self.company_key = company_key

        # Resolve the API profile. Host, auth action, source
        # and app identity all come from here so a session stays consistent.
        self.api_profile = resolve_api_profile({CONF_API_PROFILE: api_profile})
        profile = API_PROFILES[self.api_profile]
        self.base_url = profile["base_url"]
        self._auth_action = profile["auth_action"]
        self._source = profile["source"]
        self._app_client = profile["app_client"]
        self._app_id = profile["app_id"]

        self._session = session
        self._close_session = False

        self.token: str | None = None
        self.secret: str | None = None
        self.token_expire: int | None = None
        self._store = store
        self._last_forced_reauth: float | None = None
        self._last_data_fields: dict[
            tuple[str, int | str, int | str, str], frozenset[tuple[str, str | None]]
        ] = {}

        if self._session is None:
            self._session = aiohttp.ClientSession()
            self._close_session = True

    async def close(self) -> None:
        """Close the session."""
        if self._session and self._close_session:
            await self._session.close()

    def _sha1(self, data: str) -> str:
        """Generate SHA-1 hash."""
        return hashlib.sha1(data.encode()).hexdigest().lower()

    def _generate_signature(self, salt: str, action_string: str) -> str:
        """Generate API signature."""
        if self.token and self.secret:
            signature_string = f"{salt}{self.secret}{self.token}{action_string}"
        else:
            pwd_sha1 = self._sha1(self.password)
            signature_string = f"{salt}{pwd_sha1}{action_string}"

        return self._sha1(signature_string)

    def _is_token_expired(self) -> bool:
        """Check if the token is expired."""
        if not self.token_expire:
            return False
        current_time = int(time.time())
        expired = current_time >= self.token_expire
        _LOGGER.debug(
            "Token expiration check: current=%d, expires=%d, expired=%s",
            current_time,
            self.token_expire,
            expired,
        )
        return expired

    async def _make_request(
        self,
        action: str,
        params: dict[str, Any] | None = None,
        *,
        caller_reports_failure: bool = False,
    ) -> dict[str, Any]:
        """Make API request.

        ``caller_reports_failure`` lowers this layer's own logging to debug for
        a request whose caller already decides what a failure means and says so
        itself. Control reads are the case: the coordinator expects them to fail
        on a busy collector, retries them on a bounded budget and reports the
        outcome once, while this layer was logging every single attempt at error
        level. One account in #61 collected twenty red log entries in an hour
        for a condition the integration was handling as designed. The exception
        is raised either way, so nothing is swallowed.
        """
        self._ensure_session()
        await self._ensure_token(action)

        try:
            return await self._send_signed_request(
                action, params, caller_reports_failure=caller_reports_failure
            )
        except DessMonitorError as err:
            if not await self._async_renew_rejected_token(action, err):
                raise

        return await self._send_signed_request(
            action, params, caller_reports_failure=caller_reports_failure
        )

    async def _send_signed_request(
        self,
        action: str,
        params: dict[str, Any] | None,
        *,
        caller_reports_failure: bool = False,
        redact_description: bool = False,
    ) -> dict[str, Any]:
        """Sign and send one request with the credentials held right now."""
        salt = str(int(time.time() * 1000))
        action_string = self._build_action_string(action, params)
        signature = self._generate_signature(salt, action_string)
        url = self._build_request_url(action, salt, signature, action_string)

        _LOGGER.debug(
            "Making %s request with %d parameters", action, len(params) if params else 0
        )

        response_data = await self._fetch_json(
            action, url, caller_reports_failure=caller_reports_failure
        )
        return self._validate_api_response(
            action,
            response_data,
            caller_reports_failure=caller_reports_failure,
            redact_description=redact_description,
        )

    async def _async_renew_rejected_token(self, action: str, err: Exception) -> bool:
        """Log in again when the platform refused the token we hold.

        A token was only ever replaced when the expiry the platform issued it
        with had passed. The platform can invalidate one long before then, and
        during the DessMonitor maintenance window of 4-7 December 2026 it did:
        every signed request answered ``ERR_NO_AUTH`` or ``ERR_SIGN`` while the
        same account worked in the vendor app and on the portal. Nothing asked
        for a new token, the cached one survived restarts and reloads because
        its stored expiry was still in the future, and the entry served its
        cached snapshot for days. The reporter in #99 got the cloud back by
        editing the expiry out of Home Assistant's storage by hand, which is
        the whole diagnosis (#103).

        A signature is checked before the action behind it is dispatched, so a
        rejection means the request was not carried out and re-sending it after
        a fresh login repeats nothing - that holds for a control write as much
        as for a read.

        Bounded on both sides: one retry per request, never for the login
        action itself, and no more than one forced login per
        ``TOKEN_REJECTION_REAUTH_INTERVAL_SECONDS``, so a platform that is
        refusing everything - the login included - is not asked once per
        request in flight.
        """
        if action == self._auth_action or not self.token:
            return False
        if not _is_token_rejection(err):
            return False
        if not self._may_login_again():
            _LOGGER.debug(
                "The platform refused action '%s' as well, less than %ds after "
                "the last login attempt; reporting it rather than logging in",
                action,
                TOKEN_REJECTION_REAUTH_INTERVAL_SECONDS,
            )
            return False

        _LOGGER.warning(
            "The platform refused this entry's token for action '%s' (%s); "
            "discarding it and logging in again",
            action,
            err,
        )
        await self.clear_saved_token()
        try:
            await self._async_login_again(f"action '{action}' was refused")
        except DessMonitorError as auth_err:
            # authenticate() has already reported this. The caller raises the
            # original rejection, which is what the platform actually said.
            _LOGGER.debug("The renewed login was refused as well: %s", auth_err)
            return False
        return True

    def _ensure_session(self) -> None:
        """Ensure that an aiohttp session is available."""
        if not self._session:
            raise RuntimeError("Session not initialized")

    async def _ensure_token(self, action: str) -> None:
        """Refresh authentication token when required."""
        if action == self._auth_action:
            return
        if not self.token or not self.secret:
            # A request signed without a token is refused, and that refusal
            # cannot renew a token that is not there. Without this, a login
            # the platform turned down once left the entry signing every
            # later request with nothing, for as long as it ran.
            await self._async_login_again(f"no token is held for action '{action}'")
            return
        if self._is_token_expired():
            _LOGGER.info("Token expired for action '%s', re-authenticating...", action)
            await self._async_login_again(f"the token for action '{action}' expired")

    async def _async_login_again(self, reason: str) -> None:
        """Authenticate, but no more often than once per interval.

        Every path that asks for a new token mid-session comes through here, so
        a platform that is refusing signed requests *and* logins - which is
        what a vendor maintenance window looks like from outside - is asked
        once a minute rather than once per request in flight. A cloud refresh
        asks after several devices at a time, and each control read is its own
        request.
        """
        if not self._may_login_again():
            raise DessMonitorError(
                f"Not authenticated with the platform ({reason}); the last "
                f"login attempt was less than "
                f"{TOKEN_REJECTION_REAUTH_INTERVAL_SECONDS}s ago"
            )
        self._last_forced_reauth = time.monotonic()
        await self.authenticate()

    def _may_login_again(self) -> bool:
        """Say whether enough time has passed since the last login attempt."""
        if self._last_forced_reauth is None:
            return True
        elapsed = time.monotonic() - self._last_forced_reauth
        return elapsed >= TOKEN_REJECTION_REAUTH_INTERVAL_SECONDS

    def _build_action_string(self, action: str, params: dict[str, Any] | None) -> str:
        """Construct action string used by the API.

        Values are percent-encoded with quote_plus so that the string used to
        compute the signature is byte-for-byte what the HTTP client transmits.
        Signing the raw value while sending the encoded one makes the server
        recompute a different signature and reject it as
        ERR_PASSWORD_VERIF_FAIL. This bites any account whose username or
        parameters contain a space or a reserved character.

        Encoding here is only half the fix: yarl re-quotes a URL string it is
        given, and its rules differ from quote_plus on "/" and "?" -- it turns
        %2F and %3F back into the bare characters. So the URL must also be
        handed to aiohttp as an already-encoded yarl.URL; see _fetch_json.
        """
        action_string = f"&action={action}"
        if params:
            for key, value in params.items():
                action_string += f"&{key}={quote_plus(str(value))}"
        return action_string

    def _build_request_url(
        self, action: str, salt: str, signature: str, action_string: str
    ) -> str:
        """Construct the full request URL including token when available."""
        url = f"{self.base_url}?sign={signature}&salt={salt}"
        if self.token and action != self._auth_action:
            url += f"&token={self.token}"
        return f"{url}{action_string}"

    async def _fetch_json(
        self, action: str, url: str, *, caller_reports_failure: bool = False
    ) -> dict[str, Any]:
        """Execute HTTP GET and return JSON payload."""
        assert self._session is not None
        timeout_seconds = API_REQUEST_TIMEOUT_SECONDS
        level = logging.DEBUG if caller_reports_failure else logging.ERROR

        try:
            async with async_timeout.timeout(timeout_seconds):
                async with self._session.get(yarl.URL(url, encoded=True)) as response:
                    response.raise_for_status()
                    try:
                        return await response.json()
                    except (aiohttp.ContentTypeError, ValueError):
                        _LOGGER.log(
                            level, "Invalid JSON response for action '%s'", action
                        )
                        # Content-type errors also carry the signed request URL.
                        raise DessMonitorError("Invalid response from server") from None
        except asyncio.TimeoutError as err:
            _LOGGER.log(
                level,
                "API request for action '%s' timed out after %ss",
                action,
                timeout_seconds,
            )
            raise DessMonitorError("Request timed out") from err
        except aiohttp.ClientResponseError as err:
            _LOGGER.log(
                level,
                "HTTP %s error for action '%s'",
                err.status,
                action,
            )
            # aiohttp exception chains include signed URLs. Suppress the cause
            # so debug tracebacks in callers cannot disclose authentication data.
            raise DessMonitorError(f"Server returned HTTP {err.status}") from None
        except aiohttp.ClientError as err:
            error_type = type(err).__name__
            _LOGGER.log(
                level, "HTTP request failed for action '%s' (%s)", action, error_type
            )
            raise DessMonitorError(f"Request failed ({error_type})") from None

    @staticmethod
    def _validate_api_response(
        action: str,
        data: dict[str, Any],
        *,
        caller_reports_failure: bool = False,
        redact_description: bool = False,
    ) -> dict[str, Any]:
        """Validate API payload and raise errors when needed."""
        if data.get("err", 0) != 0:
            error_code = data.get("err")
            error_msg = data.get("desc", f"API error {error_code}")
            _LOGGER.log(
                logging.DEBUG if caller_reports_failure else logging.ERROR,
                "API returned error %s for action '%s': %s",
                (
                    "[redacted]"
                    if redact_description and type(error_code) is not int
                    else error_code
                ),
                action,
                "[redacted]" if redact_description else error_msg,
            )
            raise DessMonitorError(
                error_msg, error_code if type(error_code) is int else None
            )
        return data

    async def authenticate(self) -> bool:
        """Authenticate with the DessMonitor API."""
        _LOGGER.debug(
            "Starting authentication process for user: %s (api_profile=%s)",
            _mask_identifier(self.username),
            self.api_profile,
        )
        try:
            self.token = None
            self.secret = None
            self.token_expire = None
            _LOGGER.debug("Cleared existing authentication tokens")

            auth_params = {
                "usr": self.username,
                "company-key": self.company_key,
                "source": self._source,
                "_app_client_": self._app_client,
                "_app_id_": self._app_id,
                "_app_version_": VERSION,
            }
            _LOGGER.debug(
                "Authentication parameters: %s",
                {
                    key: (
                        "***"
                        if key in {"usr", "company-key", "pwd", "password"}
                        else value
                    )
                    for key, value in auth_params.items()
                },
            )

            response = await self._make_request(self._auth_action, auth_params)

            data = response.get("dat")
            if not isinstance(data, dict):
                raise DessMonitorError("Invalid authentication data")
            token = data.get("token")
            secret = data.get("secret")
            expire_duration = data.get("expire")
            if (
                not isinstance(token, str)
                or not token
                or not isinstance(secret, str)
                or not secret
                or type(expire_duration) is not int
                or expire_duration <= 0
            ):
                raise DessMonitorError("Invalid authentication data")

            self.token = token
            self.secret = secret
            self.token_expire = int(time.time()) + expire_duration
            _LOGGER.info(
                "Authenticated with %s; token valid for %d seconds",
                self.api_profile,
                expire_duration,
            )
            if self._store:
                await self._save_token()
            return True

        except Exception as err:
            _LOGGER.error(
                "Authentication failed for user %s: %s",
                _mask_identifier(self.username),
                err,
            )
            _LOGGER.debug("Authentication error details", exc_info=True)
            raise DessMonitorError(
                f"Authentication failed: {err}", getattr(err, "code", None)
            ) from err

    async def load_saved_token(self) -> bool:
        """Load saved token from storage."""
        if not self._store:
            return False

        try:
            data = await self._store.async_load()
        except Exception as err:
            _LOGGER.debug("Failed to load saved token: %s", err)
            return False

        if not data:
            return False

        # A token is only valid on the host that issued it. An entry whose
        # profile changed would otherwise replay a dessmonitor.com token
        # against ios.shinemonitor.com, which fails in a way that looks like
        # bad credentials. Tokens cached before this field existed have no
        # profile recorded, so they are treated as belonging to the default.
        saved_profile = data.get("api_profile", DEFAULT_API_PROFILE)
        if saved_profile != self.api_profile:
            _LOGGER.debug(
                "Cached token belongs to profile '%s' but this entry uses "
                "'%s', discarding it",
                saved_profile,
                self.api_profile,
            )
            await self.clear_saved_token()
            return False

        saved_token = data.get("token")
        saved_secret = data.get("secret")
        saved_expire = data.get("token_expire")

        if not (saved_token and saved_secret and saved_expire):
            _LOGGER.debug("Saved token missing required fields, ignoring cached value")
            await self.clear_saved_token()
            return False

        current_time = int(time.time())
        # Add safety buffer so Home Assistant refreshes the token before expiry
        if current_time >= saved_expire - 300:
            _LOGGER.debug(
                "Saved token expired or about to expire, requesting new token"
            )
            await self.clear_saved_token()
            return False

        self.token = saved_token
        self.secret = saved_secret
        self.token_expire = saved_expire

        remaining = saved_expire - current_time
        _LOGGER.info("Reused saved token, valid for %d more seconds", remaining)
        return True

    async def _save_token(self) -> None:
        """Save current token to storage."""
        if not self._store:
            return

        try:
            await self._store.async_save(
                {
                    "token": self.token,
                    "secret": self.secret,
                    "token_expire": self.token_expire,
                    "api_profile": self.api_profile,
                }
            )
            _LOGGER.debug("Token saved to storage")
        except Exception as err:
            _LOGGER.debug("Failed to save token: %s", err)

    async def clear_saved_token(self) -> None:
        """Remove any saved token from storage and reset local state."""
        self.token = None
        self.secret = None
        self.token_expire = None

        if not self._store:
            return

        try:
            await self._store.async_remove()
            _LOGGER.debug("Cleared cached DessMonitor token from storage")
        except FileNotFoundError:
            _LOGGER.debug("Cached DessMonitor token file already removed")
        except Exception as err:
            _LOGGER.debug("Failed to clear cached token: %s", err)

    async def get_collectors(self) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Get list of collectors (inverters) via API discovery."""
        _LOGGER.debug("Fetching collectors list via API discovery")
        collectors: list[dict[str, Any]] = []

        try:
            projects = await self._query_projects()
            for project in projects:
                pid = project.get("pid")
                if not pid:
                    continue

                project_collectors = await self._fetch_collectors_for_project(pid)
                collectors.extend(project_collectors)

            if not collectors:
                await self._attempt_direct_collector_query()
        except Exception as err:  # pylint: disable=broad-except
            _LOGGER.error("Failed to discover collectors via API: %s", err)
            _LOGGER.debug("Collector discovery error details", exc_info=True)
            raise

        _LOGGER.info("Successfully discovered %d collectors via API", len(collectors))
        projects_summary = self._build_project_summary(collectors)
        return collectors, projects_summary

    async def _query_projects(self) -> list[dict[str, Any]]:
        """Retrieve project list used for collector discovery."""
        _LOGGER.debug("Querying projects to discover collectors")
        response = await self._make_request("queryPlants", {"pagesize": 50})

        projects = response.get("dat", {}).get("plant", [])
        if projects:
            _LOGGER.debug("Found %d projects", len(projects))
        else:
            _LOGGER.debug("No projects returned from queryPlants")
        return projects

    async def _fetch_collectors_for_project(self, pid: int) -> list[dict[str, Any]]:
        """Fetch all collectors for a given project."""
        _LOGGER.debug("Querying collectors for project ID: %s", pid)
        collectors: list[dict[str, Any]] = []
        page = 0
        pagesize = 50
        total_from_api: int | None = None

        while True:
            response = await self._make_request(
                "webQueryCollectorsEs", {"pid": pid, "page": page, "pagesize": pagesize}
            )

            data = response.get("dat")
            if not data:
                break

            batch = data.get("collector", [])
            reported_total = data.get("total")
            if total_from_api is None and isinstance(reported_total, int):
                # A missing or zero total must not be read as "nothing left",
                # which would silently truncate an account at one page.
                total_from_api = reported_total or None
            if not batch:
                break

            collectors.extend(batch)

            _LOGGER.debug(
                "Project %s page %d returned %d collectors (total so far %d/%s)",
                pid,
                page,
                len(batch),
                len(collectors),
                total_from_api if total_from_api is not None else "?",
            )

            if (
                total_from_api is not None and len(collectors) >= total_from_api
            ) or len(batch) < pagesize:
                break

            page += 1
            if page >= MAX_COLLECTOR_PAGES:
                # The loop must terminate even if the API keeps returning full
                # pages without ever reporting a total.
                _LOGGER.warning(
                    "Stopped paginating collectors for project %s after %d pages",
                    pid,
                    MAX_COLLECTOR_PAGES,
                )
                break

        if collectors:
            _LOGGER.info(
                "Retrieved %d total collectors for project %s", len(collectors), pid
            )
        return collectors

    async def _attempt_direct_collector_query(self) -> None:
        """Fallback query for collectors when project lookup returns nothing."""
        _LOGGER.debug("No collectors found via projects, trying direct collector query")
        try:
            direct_response = await self._make_request("queryCollectorCountEs")
            if "dat" in direct_response:
                _LOGGER.debug(
                    "Direct collector query response keys: %s",
                    (
                        list(direct_response["dat"].keys())
                        if isinstance(direct_response["dat"], dict)
                        else "non-dict response"
                    ),
                )
        except Exception as err:  # pylint: disable=broad-except
            _LOGGER.warning("Direct collector query failed: %s", err)

    @staticmethod
    def _build_project_summary(
        collectors: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Build summary list of projects present in collector payload."""
        projects: list[dict[str, Any]] = []
        seen_projects: set[int] = set()
        for collector in collectors:
            pid = collector.get("pid")
            if pid is None or pid in seen_projects:
                continue

            projects.append(
                {
                    "pid": pid,
                    "pname": collector.get("pname", "Unknown Project"),
                }
            )
            seen_projects.add(pid)
        return projects

    async def get_collector_devices(self, pn: str) -> dict[str, Any]:
        """Get devices under a collector."""
        _LOGGER.debug("Fetching devices for collector PN: %s", short_identity(pn))
        response = await self._make_request("queryCollectorDevices", {"pn": pn})

        devices_data = response.get("dat", {})
        device_count = len(devices_data.get("dev", []))
        _LOGGER.debug(
            "Found %d devices for collector %s", device_count, short_identity(pn)
        )

        if device_count > 0:
            for i, device in enumerate(devices_data.get("dev", [])):
                _LOGGER.debug(
                    "Device %d: SN=%s, devcode=%s, devaddr=%s",
                    i,
                    short_identity(device.get("sn")),
                    device.get("devcode"),
                    device.get("devaddr"),
                )

        return devices_data

    async def get_device_last_data(
        self,
        pn: str,
        devcode: int | str,
        devaddr: int | str,
        sn: str,
        *,
        diagnostic: bool = False,
    ) -> list[dict[str, Any]]:
        """Get latest device data."""
        if not diagnostic:
            _LOGGER.debug(
                "Fetching device data: pn=%s, devcode=%s, devaddr=%s, sn=%s",
                short_identity(pn),
                devcode,
                devaddr,
                short_identity(sn),
            )

        params = {
            "pn": pn,
            "devcode": devcode,
            "devaddr": devaddr,
            "sn": sn,
            "i18n": "en",
        }

        if diagnostic:
            response = await self._send_signed_request(
                "queryDeviceLastData",
                params,
                caller_reports_failure=True,
                redact_description=True,
            )
        else:
            response = await self._make_request("queryDeviceLastData", params)
        device_data = response.get("dat", [])
        if not isinstance(device_data, list) or any(
            not isinstance(point, dict) or not isinstance(point.get("title"), str)
            for point in device_data
        ):
            raise DessMonitorError("Invalid device data response")

        if "dat" in response:
            self._last_data_fields[pn, devcode, devaddr, sn] = field_identities(
                device_data, "title"
            )
        if not diagnostic:
            _LOGGER.debug(
                "Retrieved %d data points for device %s",
                len(device_data),
                short_identity(sn),
            )
            if device_data and _LOGGER.isEnabledFor(logging.DEBUG):
                data_types = [d.get("title", "Unknown") for d in device_data]
                _LOGGER.debug(
                    "Data point types for device %s: %s", short_identity(sn), data_types
                )

        return device_data

    async def get_sp_diagnostics(
        self, pn: str, devcode: int | str, devaddr: int | str, sn: str
    ) -> dict[str, Any] | None:
        """Read SP evidence only after an explicit LastData vendor refusal.

        Reuse the current session and signed transport without the application
        layer's login or resend. aiohttp's own transport behavior still applies.
        """
        if (
            not self._session
            or not self.token
            or not self.secret
            or self._is_token_expired()
        ):
            return None
        try:
            await self.get_device_last_data(pn, devcode, devaddr, sn, diagnostic=True)
        except DessMonitorError as err:
            # Vendor codes may mean different things on the two platforms.
            if (
                err.code is None
                or _is_token_rejection(err)
                or not re.fullmatch(
                    r"ERR_(?:SYSTEM_EXCEPTION|FAIL)(?:\([^\r\n]*\))?", str(err)
                )
            ):
                return None
        except (AttributeError, TypeError):
            return None
        else:
            return None
        # A successful poll may replace this route's identities while SP waits.
        last_good_fields = self._last_data_fields.get((pn, devcode, devaddr, sn))
        if not self.token or not self.secret or self._is_token_expired():
            return None
        try:
            response = await self._send_signed_request(
                "querySPDeviceLastData",
                {
                    "pn": pn,
                    "devcode": devcode,
                    "devaddr": devaddr,
                    "sn": sn,
                    "i18n": "en_US",
                },
                caller_reports_failure=True,
                redact_description=True,
            )
            return sp_evidence(response.get("dat"), last_good_fields)
        except (DessMonitorError, AttributeError, TypeError):
            return {"status": "request_failed"}

    async def get_device_summary_data(self, pid: int) -> dict[str, dict[str, Any]]:
        """Get device summary data from webQueryDeviceEs API."""
        _LOGGER.debug("Fetching device summary data for project ID: %s", pid)

        response = await self._make_request(
            "webQueryDeviceEs", {"pid": pid, "pagesize": 50}
        )

        project_data = response.get("dat", {})
        devices = project_data.get("device", [])

        _LOGGER.debug("Retrieved summary data for %d devices", len(devices))

        summary_data = {}
        for device in devices:
            sn = device.get("sn")
            if sn:
                device_summary = []

                if "outpower" in device:
                    device_summary.append(
                        {
                            "title": "outpower",
                            "val": device["outpower"],
                            "unit": UNITS["POWER_KW"],
                        }
                    )
                    _LOGGER.debug(
                        "Added Total PV Power for %s: %s kW",
                        short_identity(sn),
                        device["outpower"],
                    )

                if "energyToday" in device:
                    device_summary.append(
                        {
                            "title": "energyToday",
                            "val": device["energyToday"],
                            "unit": UNITS["ENERGY"],
                        }
                    )
                    _LOGGER.debug(
                        "Added Energy Today for %s: %s kWh",
                        short_identity(sn),
                        device["energyToday"],
                    )

                if "energyTotal" in device:
                    device_summary.append(
                        {
                            "title": "energyTotal",
                            "val": device["energyTotal"],
                            "unit": UNITS["ENERGY"],
                        }
                    )
                    _LOGGER.debug(
                        "Added Energy Total for %s: %s kWh",
                        short_identity(sn),
                        device["energyTotal"],
                    )

                summary_data[sn] = {
                    "data": device_summary,
                    "device": {
                        "alias": device.get("devalias", "DessMonitor"),
                        "sn": sn,
                        # Passed through only when the platform sent it. A
                        # default of 0 would read as "online" on an account
                        # whose payload carries no status at all (#78).
                        **({"status": device["status"]} if "status" in device else {}),
                    },
                }

                _LOGGER.debug(
                    "Summary data for device %s: %d data points",
                    short_identity(sn),
                    len(device_summary),
                )

        return summary_data

    async def get_device_control_fields(
        self, pn: str, devcode: int, devaddr: int, sn: str
    ) -> dict[str, Any]:
        """Get device control fields (configuration options).

        A collector with no control template refuses this for the life of the
        entry, so the coordinator bounds the attempts and warns once; this layer
        keeps its own account of them at debug (#62).
        """
        _LOGGER.debug(
            "Fetching device control fields for device: %s", short_identity(sn)
        )

        response = await self._make_request(
            "queryDeviceCtrlField",
            {
                "i18n": "en_US",
                "source": self._source,
                "pn": pn,
                "devcode": devcode,
                "devaddr": devaddr,
                "sn": sn,
            },
            caller_reports_failure=True,
        )

        control_data = response.get("dat", {})
        fields = control_data.get("field", [])

        _LOGGER.debug(
            "Retrieved %d control fields for device %s", len(fields), short_identity(sn)
        )

        config_settings = {}

        for field in fields:
            field_name = field.get("name", "")
            field_id = field.get("id", "")

            if not field_name or not field_id:
                _LOGGER.warning(
                    "Skipping control field for device %s: name %r, id %r",
                    short_identity(sn),
                    field_name,
                    field_id,
                )
                continue

            # Determine field type based on presence of options
            if "item" in field and field["item"]:
                options = {}
                for item in field["item"]:
                    key = item.get("key", "")
                    val = item.get("val", "")
                    options[key] = val

                config_settings[field_name] = {
                    "id": field_id,
                    "type": "options",
                    "options": options,
                }
            else:
                config_settings[field_name] = {
                    "id": field_id,
                    "type": "value",
                    "unit": field.get("unit"),
                    "hint": field.get("hint"),
                }

            _LOGGER.debug("Added control field: %s (%s)", field_name, field_id)

        return config_settings

    async def get_device_parameters(
        self, pn: str, devcode: int, devaddr: int, sn: str
    ) -> dict[str, Any]:
        """Get device parameters (current parameter values)."""
        _LOGGER.debug("Fetching device parameters for device: %s", short_identity(sn))

        response = await self._make_request(
            "queryDeviceParsEs",
            {
                "i18n": "en_US",
                "source": self._source,
                "pn": pn,
                "devcode": devcode,
                "devaddr": devaddr,
                "sn": sn,
            },
        )

        param_data = response.get("dat", {})
        parameters = param_data.get("parameter", [])

        _LOGGER.debug(
            "Retrieved %d parameters for device %s", len(parameters), short_identity(sn)
        )

        param_settings = {}

        for param in parameters:
            param_name = param.get("name", "")
            param_value = param.get("val", "")
            param_unit = param.get("unit", "")
            param_id = param.get("par", "")

            param_settings[param_name] = {
                "value": param_value,
                "unit": param_unit,
                "id": param_id,
            }

            _LOGGER.debug(
                "Added parameter: %s = %s %s", param_name, param_value, param_unit
            )

        return param_settings

    async def get_device_control_value(
        self, pn: str, devcode: int, devaddr: int, sn: str, field_id: str
    ) -> dict[str, Any]:
        """Get current value of a single control field (queryDeviceCtrlValue).

        This read has to reach the inverter live, over a collector link that
        carries one transaction at a time, so a busy collector refuses or times
        out and the coordinator retries on a bounded budget and reports the
        outcome itself. The failures are therefore logged here at debug (#61).
        """
        response = await self._make_request(
            "queryDeviceCtrlValue",
            {
                "pn": pn,
                "devcode": devcode,
                "devaddr": devaddr,
                "sn": sn,
                "id": field_id,
                "i18n": "en_US",
                "source": self._source,
            },
            caller_reports_failure=True,
        )
        return response.get("dat", {})

    async def set_device_control_value(
        self,
        pn: str,
        devcode: int,
        devaddr: int,
        sn: str,
        param_id: str,
        value: str,
    ) -> dict[str, Any]:
        """Set a device control value (ctrlDevice)."""
        _LOGGER.info(
            "Setting param %s to %s for device %s",
            param_id,
            value,
            short_identity(sn),
        )

        params = {
            "pn": pn,
            "devcode": devcode,
            "devaddr": devaddr,
            "sn": sn,
            "id": param_id,
            "val": value,
            "i18n": "en_US",
            "source": self._source,
        }

        return await self._make_request("ctrlDevice", params)


class DessMonitorError(Exception):
    """Exception raised for DessMonitor API errors.

    ``code`` is the platform's ``err`` value when the server rejected the
    request, and None for transport or malformed-response failures.
    """

    def __init__(self, message: str, code: int | None = None) -> None:
        super().__init__(message)
        self.code = code
