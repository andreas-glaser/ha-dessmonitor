#!/usr/bin/env python3
"""
DessMonitor CLI Tool

A Python CLI tool to help contributors query DessMonitor and ShineMonitor API endpoints
for creating devcode support configurations.

Usage:
    python dessmonitor_cli.py --help
    python dessmonitor_cli.py auth --username USER
    python dessmonitor_cli.py collectors
    python dessmonitor_cli.py devices --pn COLLECTOR_PN
    python dessmonitor_cli.py data --device-sn DEVICE_SN --days 1
    python dessmonitor_cli.py analyze --redacted --device-sn DEVICE_SN
"""

import argparse
import asyncio
import getpass
import hashlib
import hmac
import importlib.util
import json
import logging
import os
import re
import stat
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import quote_plus

import aiohttp
from yarl import URL


def _load_constants():
    """Read the shared platform definitions without requiring Home Assistant."""
    path = (
        Path(__file__).resolve().parents[2] / "custom_components/dessmonitor/const.py"
    )
    spec = importlib.util.spec_from_file_location("dessmonitor_cli_constants", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Unable to load DessMonitor platform definitions")
    constants = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(constants)
    return constants


_CONSTANTS = _load_constants()


# Setup logging
log_level = logging.DEBUG if "--debug" in sys.argv else logging.INFO
if "--debug" in sys.argv:
    sys.argv.remove("--debug")  # Remove it so argparse doesn't complain
logging.basicConfig(level=log_level, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)


_UNIT_TOKENS = ("kWh", "Wh", "W", "VA", "V", "A", "Hz", "°C", "°F", "%")
_MEASUREMENT = re.compile(
    r"^-?\d+(?:\.\d+)?\s*(" + "|".join(re.escape(u) for u in _UNIT_TOKENS) + r")$"
)
_SCHEDULE_WORDS = ("start time", "end time")


def observed_unit(value: Any) -> str | None:
    """Return the unit a reading carries, or None when the value is not one.

    A plain substring search treats a setting such as ``"Always on"`` or the
    input mode ``"APL"`` as an amperage, which published them under
    ``unit_patterns`` as though a devcode author had to map a reading. Only a
    number followed by a unit is a measurement.
    """
    match = _MEASUREMENT.match(str(value).strip())
    return match.group(1) if match else None


def priority_bucket(title: str) -> str | None:
    """Return which priority enum a title contributes an observed value to.

    A schedule boundary such as ``"Secondary Output Priority Start Time"``
    names a priority but carries a clock value, so counting it enumerated
    ``16:32`` as an output priority and ``generate_devcode_template`` wrote
    that clock into OUTPUT_PRIORITY_MAPPING for the next devcode author.
    """
    title_lower = title.lower()
    if "priority" not in title_lower:
        return None
    if any(word in title_lower for word in _SCHEDULE_WORDS):
        return None
    if "output" in title_lower:
        return "output"
    if "charg" in title_lower:
        return "charger"
    return None


def _write_private_file(path_value: str | Path, content: str) -> Path:
    """Write a regular mode-0600 file without following a symlink."""
    source_path = Path(path_value).expanduser()
    if source_path.is_symlink():
        raise ValueError("output path must not be a symbolic link")
    path = source_path.resolve()
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    flags |= getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(path, flags, 0o600)
    try:
        metadata = os.fstat(descriptor)
        if not stat.S_ISREG(metadata.st_mode):
            raise ValueError("output path must be a regular file")
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8", closefd=False) as output:
            output.write(content)
            output.flush()
            os.fsync(output.fileno())
    finally:
        os.close(descriptor)
    return path


def _write_private_json(path_value: str | Path, data: Any) -> Path:
    """Serialize one private JSON report deterministically."""
    return _write_private_file(path_value, json.dumps(data, indent=2) + "\n")


class DessMonitorCLI:
    """DessMonitor API client for CLI usage."""

    def __init__(self, api_profile: str | None = None):
        self._requested_api_profile = api_profile
        self._set_api_profile(
            api_profile if api_profile is not None else _CONSTANTS.DEFAULT_API_PROFILE
        )
        self.session: Optional[aiohttp.ClientSession] = None
        self.token: Optional[str] = None
        self.secret: Optional[str] = None
        self.token_expires: Optional[int] = None
        self.username: Optional[str] = None
        self.password: Optional[str] = None
        self.company_key: Optional[str] = None
        self.config_file = Path(__file__).parent / ".dessmonitor_cli_config.json"

    def _set_api_profile(self, profile: str) -> None:
        self.api_profile = _CONSTANTS.resolve_api_profile({"api_profile": profile})
        self._profile = _CONSTANTS.API_PROFILES[self.api_profile]
        self.base_url = self._profile["base_url"]

    async def __aenter__(self):
        # Use aiohttp's thread-based resolver so the contributor CLI does not
        # depend on the locally installed pycares/aiodns ABI combination.
        connector = aiohttp.TCPConnector(resolver=aiohttp.ThreadedResolver())
        self.session = aiohttp.ClientSession(
            connector=connector,
            timeout=aiohttp.ClientTimeout(total=_CONSTANTS.API_REQUEST_TIMEOUT_SECONDS),
        )
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()

    def _is_token_expired(self) -> bool:
        """Check if the current token is expired."""
        if not self.token or not self.token_expires:
            return True
        return int(time.time()) >= self.token_expires

    def _sha1(self, data: str) -> str:
        """Generate SHA-1 hash."""
        return hashlib.sha1(data.encode()).hexdigest()

    def _create_signature(self, action_string: str, salt: str) -> str:
        """Sign the exact encoded query appended to the request URL."""

        # Generate signature based on authentication state
        if self.token and self.secret:
            # Authenticated requests use token + secret
            signature_string = f"{salt}{self.secret}{self.token}{action_string}"
        else:
            # Initial auth uses password hash
            pwd_sha1 = self._sha1(self.password) if self.password else ""
            signature_string = f"{salt}{pwd_sha1}{action_string}"

        return self._sha1(signature_string)

    async def _make_request(
        self, action: str, params: Dict[str, Any] | None = None
    ) -> Dict[str, Any]:
        """Make authenticated request to DessMonitor API."""
        params = params or {}
        if self.session is None:
            raise RuntimeError("Session not initialized")

        # Auto-authenticate if needed
        if action != self._profile["auth_action"] and self._is_token_expired():
            if not await self.authenticate_from_config():
                raise RuntimeError("Authentication failed; run the auth command again")

        if "source" in params:
            params = {**params, "source": self._profile["source"]}

        # Generate salt and signature
        salt = str(int(time.time() * 1000))
        action_string = f"&action={action}" + "".join(
            f"&{key}={quote_plus(str(value))}" for key, value in params.items()
        )
        signature = self._create_signature(action_string, salt)

        # Build URL
        url = f"{self.base_url}?sign={signature}&salt={salt}"
        if self.token and action != self._profile["auth_action"]:
            url += f"&token={self.token}"
        url += action_string

        logger.debug(
            "API request action=%s parameter_keys=%s",
            action,
            sorted(params),
        )

        try:
            async with self.session.get(URL(url, encoded=True)) as response:
                if response.status != 200:
                    raise RuntimeError(
                        f"API HTTP {response.status} for action {action}"
                    )

                data = await response.json()
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            # aiohttp exception strings may contain the complete signed URL,
            # including the bearer token. Never propagate or log that text.
            raise RuntimeError(
                f"API transport failed for action {action} " f"({type(err).__name__})"
            ) from None

        logger.debug(
            "API response action=%s status=%s top_level_keys=%s",
            action,
            data.get("err"),
            sorted(data),
        )

        if data.get("err") != 0:
            error_code = data.get("err")
            raise RuntimeError(f"API rejected action {action} (code: {error_code})")

        return data

    async def authenticate(
        self, username: str, password: str, company_key: str
    ) -> bool:
        """Authenticate with DessMonitor API."""
        # Store credentials for signature generation
        self.username = username
        self.password = password
        self.company_key = company_key
        self.token = None
        self.secret = None
        self.token_expires = None

        auth_params = {
            "usr": username,
            "company-key": company_key,
            "source": self._profile["source"],
            "_app_client_": self._profile["app_client"],
            "_app_id_": self._profile["app_id"],
            "_app_version_": _CONSTANTS.VERSION,
        }

        try:
            response = await self._make_request(
                self._profile["auth_action"], auth_params
            )
            logger.debug(
                "Authentication response status=%s keys=%s",
                response.get("err"),
                sorted(response),
            )

            data = response.get("dat")
            if not isinstance(data, dict):
                raise RuntimeError("Invalid authentication data")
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
                raise RuntimeError("Invalid authentication data")
            self.token = token
            self.secret = secret
            self.token_expires = int(time.time()) + expire_duration
            self._write_private_config(
                {
                    "username": username,
                    "password": password,
                    "company_key": company_key,
                    "token": self.token,
                    "secret": self.secret,
                    "token_expires": self.token_expires,
                    "api_profile": self.api_profile,
                }
            )
            logger.info("Authenticated with %s; credentials saved", self.api_profile)
            return True

        except Exception as e:
            logger.error(f"Authentication failed: {e}")
            return False

    async def authenticate_from_config(self) -> bool:
        """Authenticate using saved credentials."""
        if not self.config_file.exists():
            raise Exception("No saved credentials found. Run 'auth' command first.")

        if self.config_file.is_symlink():
            raise Exception("Refusing to read credentials through a symbolic link.")
        os.chmod(self.config_file, 0o600)
        with open(self.config_file, "r") as f:
            config = json.load(f)

        saved_profile = _CONSTANTS.resolve_api_profile(config)
        if (
            self._requested_api_profile is not None
            and saved_profile != self.api_profile
        ):
            raise ValueError(
                "Saved credentials belong to another platform; run auth with --api-profile first"
            )
        self._set_api_profile(saved_profile)

        # Load stored credentials
        self.username = config.get("username")
        self.password = config.get("password")
        self.company_key = config.get("company_key")

        # Check if saved token is still valid
        if (
            config.get("token")
            and config.get("secret")
            and config.get("token_expires", 0) > time.time()
        ):
            self.token = config["token"]
            self.secret = config["secret"]
            self.token_expires = config["token_expires"]
            logger.debug("Using valid saved token")
            return True

        # Re-authenticate with saved credentials
        logger.debug("Saved token expired, re-authenticating...")
        return await self.authenticate(self.username, self.password, self.company_key)

    def _write_private_config(self, config: Dict[str, Any]) -> None:
        """Write credentials mode 0600 without following symbolic links."""
        _write_private_json(self.config_file, config)

    async def get_collectors(self) -> List[Dict[str, Any]]:
        """Get all collectors/data collectors."""
        collectors = []

        # Get projects first
        projects_response = await self._make_request("queryPlants", {"pagesize": "50"})

        logger.debug("Projects response received")
        projects_data = projects_response.get("dat", {})
        for project in projects_data.get("plant", []):
            pid = project.get("pid")
            if not pid:
                continue

            logger.info(f"Querying collectors for project: {project.get('name', pid)}")

            # Get collectors for this project
            page = 0  # Start from page 0 like HA integration
            pagesize = 50

            while True:
                try:
                    collectors_response = await self._make_request(
                        "webQueryCollectorsEs",
                        {"pid": pid, "page": page, "pagesize": pagesize},
                    )

                    if "dat" in collectors_response:
                        dat = collectors_response["dat"]
                        batch_collectors = dat.get("collector", [])
                    else:
                        batch_collectors = []

                    if not batch_collectors:
                        break
                except Exception as e:
                    logger.debug(f"No collectors found for project {pid}: {e}")
                    break

                for collector in batch_collectors:
                    collector["project_id"] = pid
                    collector["project_name"] = project.get("name", "Unknown")
                    collectors.append(collector)

                if len(batch_collectors) < pagesize:
                    break

                page += 1

        # Also try direct collector query (for collectors not associated with projects)
        try:
            logger.info("Querying collectors directly...")
            await self._make_request("queryCollectorCountEs")
            logger.debug("Direct collector response received")

            # This endpoint might return collector count, not actual collectors
            # Let's also try the queryCollectorList endpoint
            try:
                list_response = await self._make_request("queryCollectorList")
                logger.debug("Collector list response received")

                if "dat" in list_response:
                    for collector in list_response.get("dat", []):
                        collector["project_id"] = None  # No project association
                        collector["project_name"] = "Direct"
                        collectors.append(collector)

            except Exception as e:
                logger.debug(f"queryCollectorList failed: {e}")

        except Exception as e:
            logger.debug(f"Direct collector query failed: {e}")

        return collectors

    async def get_devices(self, collector_pn: str) -> Dict[str, Any]:
        """Get devices for a specific collector."""
        response = await self._make_request(
            "queryCollectorDevices", {"pn": collector_pn}
        )
        return response.get("dat", {})

    async def _find_device_info(self, device_sn: str) -> Optional[Dict[str, Any]]:
        """Find a device across all collectors and return its details."""
        collectors = await self.get_collectors()

        for collector in collectors:
            pn = collector.get("pn")
            if not pn:
                continue

            try:
                devices_data = await self.get_devices(pn)
                devices = devices_data.get(
                    "dev", []
                )  # Note: key is "dev", not "devices"

                for device in devices:
                    if device.get("sn") == device_sn:
                        # Return device info with collector PN
                        return {
                            "pn": pn,
                            "devcode": device.get("devcode"),
                            "devaddr": device.get("devaddr"),
                            "sn": device_sn,
                            "alias": device.get("alias"),
                            "collector_alias": collector.get("alias"),
                        }
            except Exception as e:
                logger.debug(
                    "Unable to inspect one collector while locating the selected device: %s",
                    type(e).__name__,
                )
                continue

        return None

    async def get_device_data(
        self, device_sn: str, days: int = 1
    ) -> List[Dict[str, Any]]:
        """Get recent data for a device."""
        # First try to find the device across all collectors to get required parameters
        device_info = await self._find_device_info(device_sn)

        if device_info:
            # Found device in collector, use full parameters
            params = {
                "pn": device_info["pn"],
                "devcode": device_info["devcode"],
                "devaddr": device_info["devaddr"],
                "sn": device_sn,
                "i18n": "en",
            }
        else:
            # Try direct query with just serial number
            logger.debug("Selected device not found in collectors; trying direct query")
            params = {"sn": device_sn, "i18n": "en"}

        try:
            response = await self._make_request("queryDeviceLastData", params)
            return response.get("dat", [])
        except Exception as e:
            # If direct query fails, try with minimal params
            logger.debug(f"Direct query failed: {e}, trying alternative endpoints")

            # Try alternative endpoint for device info
            try:
                response = await self._make_request(
                    "queryDeviceInfo", {"sn": device_sn}
                )
                device_data = response.get("dat", {})

                # Extract devcode from device info response
                if device_data:
                    return [
                        {
                            "title": "Device Info",
                            "devcode": device_data.get("devcode"),
                            **device_data,
                        }
                    ]
            except Exception as err:
                logger.debug("Device info fallback failed (%s)", type(err).__name__)

            # If all else fails, raise original error
            raise Exception("Unable to retrieve data for the selected device")

    async def get_device_control_fields(
        self, pn: str, devcode: int, devaddr: int, device_sn: str
    ) -> Dict[str, Any]:
        """Return control/parameter metadata (queryDeviceCtrlField)."""
        params = {
            "i18n": "en_US",
            "source": self._profile["source"],
            "pn": pn,
            "devcode": devcode,
            "devaddr": devaddr,
            "sn": device_sn,
        }

        response = await self._make_request("queryDeviceCtrlField", params)
        control_data = response.get("dat", {})
        fields = control_data.get("field", [])

        formatted: Dict[str, Any] = {}
        for field in fields:
            name = field.get("name", "")
            if not name:
                continue

            entry: Dict[str, Any] = {
                "id": field.get("id"),
                "type": "value",
            }

            items = field.get("item") or []
            if items:
                entry["type"] = "options"
                options = {}
                for item in items:
                    key = item.get("key")
                    val = item.get("val")
                    if key is not None:
                        options[str(key)] = val
                entry["options"] = options
            else:
                entry["unit"] = field.get("unit")
                entry["hint"] = field.get("hint")

            formatted[name] = entry

        logger.debug(
            "Collected %d control fields for the selected device", len(formatted)
        )
        return formatted

    async def get_device_parameters(
        self, pn: str, devcode: int, devaddr: int, device_sn: str
    ) -> Dict[str, Any]:
        """Return device parameters (queryDeviceParsEs)."""
        params = {
            "i18n": "en_US",
            "source": self._profile["source"],
            "pn": pn,
            "devcode": devcode,
            "devaddr": devaddr,
            "sn": device_sn,
        }

        response = await self._make_request("queryDeviceParsEs", params)
        param_data = response.get("dat", {})
        parameters = param_data.get("parameter", [])

        formatted: Dict[str, Any] = {}
        for param in parameters:
            name = param.get("name")
            if not name:
                continue

            formatted[name] = {
                "value": param.get("val"),
                "unit": param.get("unit"),
                "id": param.get("par"),
            }

        logger.debug("Collected %d parameters for the selected device", len(formatted))
        return formatted

    async def get_sp_key_parameters(self, device_sn: str) -> Dict[str, Any]:
        """Query SP key parameters (querySPKeyParameters) for a device.

        Tries with full parameters first (pn/devcode/devaddr/sn/i18n) and
        falls back to lighter parameter sets if required by the endpoint.
        """
        device_info = await self._find_device_info(device_sn)

        attempts: List[Dict[str, Any]] = []
        if device_info:
            attempts.append(
                {
                    "pn": device_info["pn"],
                    "devcode": device_info["devcode"],
                    "devaddr": device_info["devaddr"],
                    "sn": device_sn,
                    "i18n": "en",
                }
            )
            attempts.append(
                {
                    "devcode": device_info["devcode"],
                    "devaddr": device_info["devaddr"],
                    "sn": device_sn,
                    "i18n": "en",
                }
            )

        attempts.append({"sn": device_sn, "i18n": "en"})

        last_err: Optional[Exception] = None
        for params in attempts:
            try:
                resp = await self._make_request("querySPKeyParameters", params)
                return resp
            except Exception as e:
                last_err = e
                logger.debug(f"querySPKeyParameters failed with params {params}: {e}")

        raise Exception(
            f"Unable to query SP key parameters for {device_sn}: {last_err}"
        )

    async def set_device_control_value(
        self, device_sn: str, param_id: str, value: str
    ) -> Dict[str, Any]:
        """Set a device control value (ctrlDevice)."""
        device_info = await self._find_device_info(device_sn)
        if not device_info:
            raise Exception(f"Device {device_sn} not found")

        params = {
            "pn": device_info["pn"],
            "devcode": device_info["devcode"],
            "devaddr": device_info["devaddr"],
            "sn": device_sn,
            "id": param_id,
            "val": value,
            "i18n": "en_US",
            "source": self._profile["source"],
        }

        logger.info(f"Setting param {param_id} to {value} for device {device_sn}")
        return await self._make_request("ctrlDevice", params)

    def generate_devcode_template(self, analysis: Dict[str, Any]) -> str:
        """Generate a devcode template file based on analysis results."""
        try:
            devcode = int(analysis["devcode"])
        except (KeyError, TypeError, ValueError) as err:
            raise ValueError("analysis does not contain a numeric devcode") from err
        collector_alias = str(
            analysis.get("collector_alias") or "DessMonitor collector"
        )
        device_name = f"{collector_alias} (devcode {devcode})"
        local_model = str(analysis.get("local_evidence", {}).get("model", "")).strip()
        known_inverters = [local_model] if local_model else []

        template = f'''"""Device support for DessMonitor devcode {devcode}.

Review every suggested mapping against the attached support evidence.

This file contains all collector-specific mappings and configurations for devcode {devcode}.
The devcode represents the data collector/gateway device, not the inverter itself.

TO CONTRIBUTE:
1. Review and update all mappings below with appropriate descriptions
2. Test with your collector to ensure mappings work correctly
3. Submit a PR to the ha-dessmonitor repository
"""

from __future__ import annotations

# Device Information
# TODO: Update with accurate information about your data collector model
DEVICE_INFO = {{
    "name": {device_name!r},
    "description": "TODO: Add description of your data collector/gateway device",
    "manufacturer": "DessMonitor",  # TODO: Update if different
    "known_inverters": {known_inverters!r},
    "supported_features": [
        # TODO: Review and update based on your device capabilities
        "real_time_monitoring",
        "energy_tracking",
        "battery_management",
        "solar_tracking",
        "parameter_control",
    ],
}}

# Output Priority Mappings
# Map the API values to user-friendly descriptions
OUTPUT_PRIORITY_MAPPING = {{'''

        # Add output priority mappings
        if analysis.get("output_priorities"):
            template += "\n    # Found values in your device data:\n"
            for priority in analysis["output_priorities"]:
                description = f"TODO: Add description for {priority}"
                template += f"    {str(priority)!r}: {description!r},\n"
        else:
            template += "\n    # No output priority values found in device data\n"
            template += '    # Example: "SBU": "Solar → Battery → Utility",\n'

        template += """}

# Charger Priority Mappings
# Map the API values to user-friendly descriptions
CHARGER_PRIORITY_MAPPING = {"""

        # Add charger priority mappings
        if analysis.get("charger_priorities"):
            template += "\n    # Found values in your device data:\n"
            for priority in analysis["charger_priorities"]:
                description = f"TODO: Add description for {priority}"
                template += f"    {str(priority)!r}: {description!r},\n"
        else:
            template += "\n    # No charger priority values found in device data\n"
            template += '    # Example: "PV First": "Solar charging priority",\n'

        template += """}

# Operating Mode Mappings
# Map the API values to user-friendly descriptions
OPERATING_MODE_MAPPING = {"""

        # Add operating mode mappings
        if analysis.get("operating_modes"):
            template += "\n    # Found values in your device data:\n"
            for mode in analysis["operating_modes"]:
                description = f"TODO: Add description for {mode}"
                template += f"    {str(mode)!r}: {description!r},\n"
        else:
            template += "\n    # No operating mode values found in device data\n"
            template += '    # Example: "Line": "Grid mode",\n'

        template += """}

# Sensor Title Mappings
# Map API sensor titles to cleaner, standardized display names
SENSOR_TITLE_MAPPINGS = {"""

        # Add typo corrections if found
        if analysis.get("potential_typos"):
            template += "\n    # Detected potential typos to fix:\n"
            seen_originals = set()
            for typo_info in analysis["potential_typos"]:
                original = typo_info["original"]
                if original not in seen_originals:
                    seen_originals.add(original)
                    suggested = typo_info["suggested"]
                    template += f"    {str(original)!r}: {str(suggested)!r},\n"

        suggested_mappings = analysis.get("suggested_sensor_title_mappings", {})
        if suggested_mappings:
            template += "\n    # High-confidence cloud/local title matches:\n"
            for original, suggested in sorted(suggested_mappings.items()):
                template += f"    {str(original)!r}: {str(suggested)!r},\n"

        template += """
    # TODO: Add any other sensor name improvements
    # Example: "energyToday": "Daily Energy",
}

# Sensor Value Transformations
# Define functions to transform sensor values if needed
VALUE_TRANSFORMATIONS = {
    # TODO: Add any unit conversions or calculations needed
    # Example: "sensor_name": lambda value: float(value) * 1000,  # Convert kW to W
}

# Export all mappings in standardized structure
# DO NOT MODIFY THIS PART
DEVCODE_CONFIG = {
    "device_info": DEVICE_INFO,
    "output_priority_mapping": OUTPUT_PRIORITY_MAPPING,
    "charger_priority_mapping": CHARGER_PRIORITY_MAPPING,
    "operating_mode_mapping": OPERATING_MODE_MAPPING,
    "sensor_title_mappings": SENSOR_TITLE_MAPPINGS,
    "value_transformations": VALUE_TRANSFORMATIONS,
}
"""
        return template

    async def analyze_device_for_devcode(self, device_sn: str) -> Dict[str, Any]:
        """Analyze device data to help create devcode configuration."""
        logger.info("Analyzing selected device for devcode mapping...")

        # First try to find device info to get devcode
        device_lookup = await self._find_device_info(device_sn)
        devcode_from_lookup = device_lookup.get("devcode") if device_lookup else None
        collector_alias = (
            device_lookup.get("collector_alias") if device_lookup else "Unknown"
        )

        # Get device data
        data_points = await self.get_device_data(device_sn, days=1)

        if not data_points:
            logger.warning("No data points found for device")
            return {}

        # Find device info
        device_info = {}
        collector_info = {}
        sensor_data = []

        for point in data_points:
            if point.get("title") == "Device Info":
                device_info = point
            elif "collector" in point.get("title", "").lower():
                collector_info = point
            else:
                sensor_data.append(point)

        # Extract devcode - try multiple sources
        devcode = (
            device_info.get("devcode")
            or collector_info.get("devcode")
            or devcode_from_lookup
        )

        # Analyze sensor types and detect patterns
        operating_modes: dict[str, int] = {}
        output_priorities: dict[str, int] = {}
        charger_priorities: dict[str, int] = {}
        sensor_titles: list[dict[str, Any]] = []
        unique_sensors: set[str] = set()
        potential_typos: list[dict[str, str]] = []
        unit_patterns: dict[str, list[str]] = {}

        # Common typo patterns to check - full word replacements
        typo_patterns = [
            ("termperature", "temperature"),
            ("devine", "device"),
            ("devise", "device"),
        ]

        for point in sensor_data:
            title = point.get("title", "")
            value = point.get("val", "")

            unique_sensors.add(title)
            sensor_titles.append(
                {
                    "title": title,
                    "value": value,
                    "unit": point.get("unit", ""),
                }
            )

            # Check for typos - only replace exact typo matches
            title_lower = title.lower()
            for typo, correct in typo_patterns:
                if typo in title_lower and correct not in title_lower:
                    # Create proper case-preserving replacement
                    suggested = title
                    # Replace lowercase version
                    if typo in title:
                        suggested = suggested.replace(typo, correct)
                    # Replace capitalized version
                    if typo.capitalize() in title:
                        suggested = suggested.replace(
                            typo.capitalize(), correct.capitalize()
                        )
                    # Replace uppercase version
                    if typo.upper() in title:
                        suggested = suggested.replace(typo.upper(), correct.upper())

                    potential_typos.append({"original": title, "suggested": suggested})

            # Record a value that carries a unit, so the devcode author
            # sees which titles are readings rather than settings.
            value_str = str(value)
            if observed_unit(value_str):
                unit_patterns.setdefault(title, []).append(value_str)

            # Check for operating modes
            if "operating" in title_lower and "mode" in title_lower:
                mode_val = str(value)
                operating_modes[mode_val] = operating_modes.get(mode_val, 0) + 1

            bucket = priority_bucket(title)
            if bucket == "output":
                output_priorities[value_str] = output_priorities.get(value_str, 0) + 1
            elif bucket == "charger":
                charger_priorities[value_str] = charger_priorities.get(value_str, 0) + 1

        control_entries: List[Dict[str, Any]] = []
        parameter_entries: List[Dict[str, Any]] = []
        if device_lookup:
            pn = device_lookup.get("pn")
            devaddr = device_lookup.get("devaddr")
            devcode_lookup = device_lookup.get("devcode")
            if pn and devaddr and devcode_lookup is not None:
                try:
                    raw_controls = await self.get_device_control_fields(
                        pn, devcode_lookup, devaddr, device_sn
                    )
                    control_entries = sorted(
                        [
                            {
                                "name": name,
                                "type": details.get("type", "value"),
                                "id": details.get("id"),
                                "options": details.get("options"),
                                "unit": details.get("unit"),
                                "hint": details.get("hint"),
                            }
                            for name, details in raw_controls.items()
                        ],
                        key=lambda item: item["name"],
                    )
                except Exception as err:
                    logger.warning("Failed to fetch control fields: %s", err)

                try:
                    raw_parameters = await self.get_device_parameters(
                        pn, devcode_lookup, devaddr, device_sn
                    )
                    parameter_entries = sorted(
                        [
                            {
                                "name": name,
                                "value": details.get("value"),
                                "unit": details.get("unit"),
                                "id": details.get("id"),
                            }
                            for name, details in raw_parameters.items()
                        ],
                        key=lambda item: item["name"],
                    )
                except Exception as err:
                    logger.warning("Failed to fetch device parameters: %s", err)

        # Convert to sorted lists and prepare mappings
        analysis_result = {
            "api_profile": self.api_profile,
            "analysis_version": 3,
            "devcode": devcode,
            "device_sn": device_sn,
            "device_identity": "sha256:"
            + hashlib.sha256(device_sn.encode("utf-8")).hexdigest()[:12],
            "collector_identity": (
                "sha256:"
                + hashlib.sha256(
                    str(device_lookup.get("pn", "")).encode("utf-8")
                ).hexdigest()[:12]
                if device_lookup and device_lookup.get("pn")
                else ""
            ),
            "device_address": device_lookup.get("devaddr") if device_lookup else None,
            "collector_alias": collector_alias,
            "total_sensors": len(unique_sensors),
            "operating_modes": sorted(operating_modes.keys()),
            "output_priorities": sorted(output_priorities.keys()),
            "charger_priorities": sorted(charger_priorities.keys()),
            "sensor_titles": sorted(unique_sensors),
            "potential_typos": potential_typos,
            "unit_patterns": {
                k: list(set(v))[:3] for k, v in unit_patterns.items()
            },  # Show sample units
            "sample_data": sensor_titles[:20],  # First 20 samples for better context
            "control_field_count": len(control_entries),
            "control_fields": control_entries,
            "parameter_count": len(parameter_entries),
            "parameters": parameter_entries,
        }

        from evidence import analysis_checksum

        analysis_result["checksum"] = analysis_checksum(analysis_result)

        logger.info(f"Analysis complete for devcode {devcode}")
        logger.info(f"Found {analysis_result['total_sensors']} unique sensor types")
        if potential_typos:
            logger.info(f"Found {len(potential_typos)} potential typos in sensor names")

        return analysis_result


def setup_argparser() -> argparse.ArgumentParser:
    """Setup command line argument parser."""
    parser = argparse.ArgumentParser(
        description="DessMonitor CLI tool for devcode development",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # Auth command
    auth_parser = subparsers.add_parser(
        "auth", help="Authenticate with the selected cloud platform"
    )
    auth_parser.add_argument("--username", required=True, help="Account username")
    auth_parser.add_argument(
        "--password",
        help="Account password (omit to enter it without shell-history exposure)",
    )
    auth_parser.add_argument(
        "--company-key",
        default=_CONSTANTS.DEFAULT_COMPANY_KEY,
        help="Company key (keep the default unless supplied by your installer)",
    )
    auth_parser.add_argument(
        "--api-profile",
        choices=list(_CONSTANTS.API_PROFILES),
        default=_CONSTANTS.DEFAULT_API_PROFILE,
        help="Account platform: dessmonitor_ess = DessMonitor (default); "
        "shinemonitor_solar = ShineMonitor",
    )

    # Collectors command
    collectors_parser = subparsers.add_parser(
        "collectors", help="List all data collectors"
    )
    collectors_parser.add_argument(
        "--raw", action="store_true", help="Print raw JSON response"
    )

    # Devices command
    devices_parser = subparsers.add_parser(
        "devices", help="List devices for a collector"
    )
    devices_parser.add_argument(
        "--pn", required=True, help="Collector part number (PN)"
    )
    devices_parser.add_argument(
        "--raw", action="store_true", help="Print raw JSON response"
    )

    # Data command
    data_parser = subparsers.add_parser("data", help="Get device data")
    data_parser.add_argument("--device-sn", required=True, help="Device serial number")
    data_parser.add_argument(
        "--days", type=int, default=1, help="Number of days (default: 1)"
    )
    data_parser.add_argument(
        "--raw", action="store_true", help="Print raw JSON response"
    )

    # SP Key Parameters command
    sp_parser = subparsers.add_parser(
        "sp-keys", help="Query SP key parameters for a device"
    )
    sp_parser.add_argument("--device-sn", required=True, help="Device serial number")
    sp_parser.add_argument("--raw", action="store_true", help="Print raw JSON response")

    # Set Config command
    set_config_parser = subparsers.add_parser(
        "set-config", help="Set a device configuration value"
    )
    set_config_parser.add_argument(
        "--device-sn", required=True, help="Device serial number"
    )
    set_config_parser.add_argument(
        "--param-id", required=True, help="Parameter ID (from analyze command)"
    )
    set_config_parser.add_argument("--value", required=True, help="New value to set")

    # Analyze command
    analyze_parser = subparsers.add_parser(
        "analyze", help="Analyze device for devcode mapping"
    )
    analyze_parser.add_argument(
        "--device-sn",
        help="Device serial number (optional when --local-report can identify it)",
    )
    analyze_parser.add_argument("--output", help="Output file for analysis results")
    analyze_parser.add_argument(
        "--redacted",
        action="store_true",
        help="Redact known device identifiers and personal fields from analysis (recommended for sharing)",
    )
    analyze_parser.add_argument(
        "--raw", action="store_true", help="Print raw device data instead of analysis"
    )
    analyze_parser.add_argument(
        "--template", action="store_true", help="Generate devcode template Python file"
    )
    analyze_parser.add_argument(
        "--local-report",
        help="Merge a sanitized local-probe JSON report into the devcode evidence",
    )
    analyze_parser.add_argument(
        "--local-inverter-address",
        type=int,
        default=1,
        help="Inverter address to select from the local report (default: 1)",
    )

    # One-command contributor report: analyse every device on the account.
    report_parser = subparsers.add_parser(
        "report",
        help="Analyze every device on the account and write redacted reports",
    )
    report_parser.add_argument(
        "--username",
        help="Account username (omit to reuse the session from a previous auth)",
    )
    report_parser.add_argument(
        "--password",
        help="Account password (omit to enter it without shell-history exposure)",
    )
    report_parser.add_argument(
        "--company-key",
        default=_CONSTANTS.DEFAULT_COMPANY_KEY,
        help="Company key (keep the default unless supplied by your installer)",
    )
    report_parser.add_argument(
        "--api-profile",
        choices=list(_CONSTANTS.API_PROFILES),
        default=_CONSTANTS.DEFAULT_API_PROFILE,
        help="Account platform: dessmonitor_ess = DessMonitor (default); "
        "shinemonitor_solar = ShineMonitor",
    )
    report_parser.add_argument(
        "--output-dir",
        default=".",
        help="Directory for the analysis files (default: current directory)",
    )

    # Verify command
    verify_parser = subparsers.add_parser(
        "verify", help="Verify integrity of an analysis JSON file"
    )
    verify_parser.add_argument("file", help="Path to analysis JSON file")

    # Local, read-only collector probe. This command does not use cloud credentials.
    local_parser = subparsers.add_parser(
        "local-probe",
        help="Probe one Eybond collector locally using read-only inverter requests",
    )
    local_parser.add_argument(
        "--listen-ip", required=True, help="LAN IPv4 address of this host"
    )
    local_parser.add_argument(
        "--collector-ip", required=True, help="LAN IPv4 address of the collector"
    )
    local_parser.add_argument("--tcp-port", type=int, default=8899)
    local_parser.add_argument("--udp-port", type=int, default=58899)
    local_parser.add_argument(
        "--device-code",
        type=int,
        default=0,
        help="Advanced tunnel-code override (0 auto-detects; not the cloud devcode)",
    )
    local_parser.add_argument("--max-address", type=int, default=16)
    local_parser.add_argument(
        "--device-address",
        type=int,
        choices=range(248),
        default=0,
        metavar="0..247",
        help="Target one inverter address; 0 keeps automatic discovery starting at 1",
    )
    local_parser.add_argument("--timeout", type=float, default=90.0)
    local_parser.add_argument(
        "--probe-timeout",
        type=float,
        default=120.0,
        help="Overall read-only inverter detection deadline in seconds",
    )
    local_parser.add_argument("--expected-product-number", default="")
    local_parser.add_argument("--output", help="Private JSON report path (mode 0600)")
    local_parser.add_argument(
        "--include-identifiers",
        action="store_true",
        help="Include collector IP/product number and inverter serial in the report",
    )
    local_parser.add_argument(
        "--confirm-callback",
        action="store_true",
        help="Confirm a temporary UDP callback request may interrupt a cloud session",
    )
    local_parser.add_argument(
        "--try-command",
        action="append",
        default=[],
        metavar="COMMAND",
        dest="try_commands",
        help=(
            "Send one extra read-only inquiry after the normal probe and report "
            "what came back, byte for byte. Repeatable, up to 12. This is how to "
            "answer 'does my inverter answer QPIGS2, or QED20261207?' for a "
            "reading the integration does not yet read. Inquiries only: a "
            "command that is not one this refuses"
        ),
    )
    local_parser.add_argument(
        "--try-protocol",
        choices=("pi30", "p17", "pi18"),
        help=(
            "Frame --try-command for this protocol instead of the detected one. "
            "Needed when detection found nothing, which is the case where trying "
            "a command by hand is most useful"
        ),
    )

    scan_parser = subparsers.add_parser(
        "local-scan",
        help="Find Eybond collectors with one bounded LAN callback scan",
    )
    scan_parser.add_argument(
        "--listen-ip", required=True, help="LAN IPv4 address of this host"
    )
    scan_parser.add_argument(
        "--network", help="Optional IPv4 network, limited to /24 or smaller"
    )
    scan_parser.add_argument("--tcp-port", type=int, default=8899)
    scan_parser.add_argument("--udp-port", type=int, default=58899)
    scan_parser.add_argument("--timeout", type=float, default=1.5)
    scan_parser.add_argument(
        "--confirm-callback",
        action="store_true",
        help="Confirm callback discovery may briefly interrupt collector cloud sessions",
    )

    return parser


def _attach_local_evidence(
    analysis: Dict[str, Any], local_report_path: str | None, inverter_address: int
) -> Dict[str, Any]:
    """Merge optional read-only local evidence using the standalone helper."""
    if not local_report_path:
        return analysis
    from evidence import combine_evidence, load_local_report

    return combine_evidence(
        analysis,
        load_local_report(local_report_path),
        inverter_address=inverter_address,
    )


async def _resolve_analysis_device_sn(
    cli: DessMonitorCLI,
    device_sn: str | None,
    local_report_path: str | None,
    inverter_address: int,
) -> str:
    """Resolve a cloud device explicitly or from redacted local route evidence."""
    if device_sn:
        return device_sn
    if not local_report_path:
        raise ValueError("analyze requires --device-sn or --local-report")

    from evidence import load_local_report

    report = load_local_report(local_report_path)
    if any(
        inverter.get("address") == inverter_address
        and inverter.get("address_verified") is False
        for inverter in report["inverters"]
    ):
        raise ValueError(
            "local inverter address is unverified; provide --device-sn explicitly"
        )
    expected_collector = str(report.get("collector", {}).get("product_number", ""))
    matches: list[str] = []
    for collector in await cli.get_collectors():
        product_number = str(collector.get("pn", ""))
        product_hash = hashlib.sha256(product_number.encode("utf-8")).hexdigest()[:12]
        if expected_collector not in (product_number, f"sha256:{product_hash}"):
            continue
        devices = (await cli.get_devices(product_number)).get("dev", [])
        matches.extend(
            str(device["sn"])
            for device in devices
            if device.get("sn") and device.get("devaddr") == inverter_address
        )
    if len(matches) != 1:
        raise ValueError(
            "local report did not resolve to exactly one cloud device; "
            "provide --device-sn explicitly"
        )
    return matches[0]


def _integration_version() -> str | None:
    """Read the version of the checkout this CLI was run from, if it is one."""
    manifest = (
        Path(__file__).resolve().parents[2]
        / "custom_components"
        / "dessmonitor"
        / "manifest.json"
    )
    try:
        with manifest.open("r", encoding="utf-8") as handle:
            return str(json.load(handle)["version"])
    except (OSError, ValueError, KeyError):
        return None


def _coverage_of(analysis: Dict[str, Any]) -> Any:
    """Resolve an analysis against this checkout's mappings, or None.

    The CLI is also run from a copy with no integration beside it, and a
    reporter who cannot be told what their analysis covers must still get the
    file. So a missing or unloadable integration is not an error here.
    """
    tools_dir = str(Path(__file__).resolve().parents[1])
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    try:
        from analysis_coverage import coverage, normalized_reports
    except Exception as err:  # pylint: disable=broad-except
        logger.debug("Coverage summary unavailable: %s", err)
        return None
    try:
        (record,) = normalized_reports({"analysis": analysis})
        return coverage(record)
    except Exception as err:  # pylint: disable=broad-except
        logger.debug("Coverage summary failed: %s", err)
        return None


def _print_coverage(analysis: Dict[str, Any]) -> None:
    """Tell the reporter what their own collector is and is not missing."""
    result = _coverage_of(analysis)
    if result is None:
        return

    state = "already supported" if result.registered else "NOT YET SUPPORTED"
    print(
        f"   Coverage: {len(result.resolved)} of {result.total} titles "
        f"reach Home Assistant as sensors ({state})"
    )
    unmapped = result.unmapped_readings
    if not result.registered:
        print(
            "   This devcode has no profile yet, so its readings keep the "
            "vendor's own titles."
        )
    elif unmapped:
        print(f"   {len(unmapped)} reading(s) carry a unit but reach nothing:")
        for title, unit in unmapped:
            print(f"     - {title} [{unit}]")
        print("   Mention these in the issue; they are the ones worth mapping.")
    else:
        print(
            "   Every reading this collector labels with a unit already "
            "reaches Home Assistant."
        )


def _report_filename(devcode: Any, seen: Dict[str, int]) -> str:
    """Name one analysis file per device, without overwriting a sibling."""
    base = f"analysis_{devcode}"
    seen[base] = seen.get(base, 0) + 1
    suffix = "" if seen[base] == 1 else f"_{seen[base]}"
    return f"{base}{suffix}.json"


async def _run_report(cli: Any, args: Any) -> None:
    """Produce one redacted analysis per device, then summarise them.

    This is the whole contributor path in one command: it enumerates the
    account, analyses every inverter it finds, redacts each report and prints
    both the coverage and a summary with no account or device identifiers in
    it, ready to paste into an issue.
    """
    from evidence import redact_analysis

    output_dir = Path(args.output_dir).expanduser()
    output_dir.mkdir(parents=True, exist_ok=True)

    print("Listing the collectors on this account ...")
    collectors = await cli.get_collectors()
    if not collectors:
        print("No data collectors on this account.")
        return
    print(f"Found {len(collectors)} data collector(s).")

    written: List[Dict[str, Any]] = []
    seen: Dict[str, int] = {}
    for collector in collectors:
        product_number = str(collector.get("pn", ""))
        if not product_number:
            continue
        devices = (await cli.get_devices(product_number)).get("dev", [])
        print(f"Collector {product_number}: {len(devices)} device(s).")
        for device in devices:
            device_sn = device.get("sn")
            if not device_sn:
                continue
            print(
                f"  Analyzing device {device_sn} "
                "(a few requests, up to 30 seconds each) ..."
            )
            try:
                analysis = redact_analysis(
                    await cli.analyze_device_for_devcode(str(device_sn))
                )
            except Exception as err:  # pylint: disable=broad-except
                logger.error("  Analysis failed for this device: %s", err)
                continue

            devcode = analysis.get("devcode", "unknown")
            name = _report_filename(devcode, seen)
            _write_private_json(
                output_dir / name,
                {
                    "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "analysis": analysis,
                },
            )
            print(f"   Wrote {name} (devcode {devcode})")
            _print_coverage(analysis)
            written.append({"file": name, "analysis": analysis})

    if not written:
        print("\nNo device could be analyzed. Nothing was written.")
        return

    print("\n" + "=" * 68)
    print("Attach these file(s) to your GitHub issue:")
    for entry in written:
        print(f"  {output_dir / entry['file']}")
    print(
        "\nThey are redacted: no serial number, collector alias or identifying\n"
        f"sample value. Do not attach your password or {cli.config_file.name}."
    )
    print("\nPaste this summary into the issue:")
    print("-" * 68)
    version = _integration_version()
    if version:
        print(f"Integration version in this checkout: {version}")
    print(f"Account platform: {cli.api_profile}")
    for entry in written:
        analysis = entry["analysis"]
        result = _coverage_of(analysis)
        line = (
            f"{entry['file']}: devcode {analysis.get('devcode')}, "
            f"{analysis.get('total_sensors')} titles"
        )
        if result is not None:
            line += (
                f", {len(result.resolved)} resolved, "
                f"{len(result.unmapped_readings)} unmapped reading(s) with a unit"
                f", profile {'present' if result.registered else 'MISSING'}"
            )
        print(line)
    print("Inverter brand and model: ")
    print("Collector model and firmware: ")
    print("Readings or settings missing in Home Assistant: ")
    print("-" * 68)


async def main():
    """Main CLI entry point."""
    parser = setup_argparser()
    args = parser.parse_args()

    if args.command == "analyze" and args.redacted and args.raw:
        parser.error("--redacted cannot be combined with --raw")

    if not args.command:
        parser.print_help()
        return

    if args.command in ("local-probe", "local-scan"):
        from local_probe import run_local_probe, run_local_scan

        try:
            report = (
                await run_local_probe(args)
                if args.command == "local-probe"
                else await run_local_scan(args)
            )
        except Exception as e:
            logger.error(f"Command failed: {e}")
            sys.exit(1)
        print(json.dumps(report, indent=2))
        return

    async with DessMonitorCLI(api_profile=getattr(args, "api_profile", None)) as cli:
        try:
            if args.command == "auth":
                password = args.password or getpass.getpass("Account password: ")
                success = await cli.authenticate(
                    args.username, password, args.company_key
                )
                if not success:
                    sys.exit(1)

            elif args.command == "collectors":
                collectors = await cli.get_collectors()
                if args.raw:
                    print(json.dumps(collectors, indent=2))
                else:
                    print("\n=== Data Collectors ===")
                    for collector in collectors:
                        pn = collector.get("pn", "Unknown")
                        alias = collector.get("alias", "No alias")
                        project = collector.get("project_name", "Unknown")
                        status = "Online" if collector.get("status") == 0 else "Offline"
                        print(
                            f"PN: {pn} | Alias: {alias} | Project: {project} | Status: {status}"
                        )

            elif args.command == "devices":
                devices_data = await cli.get_devices(args.pn)
                if args.raw:
                    print(json.dumps(devices_data, indent=2))
                else:
                    devices = devices_data.get("dev", [])
                    print(f"\n=== Devices for Collector {args.pn} ===")
                    for device in devices:
                        sn = device.get("sn", "Unknown")
                        devcode = device.get("devcode", "Unknown")
                        devaddr = device.get("devaddr", "Unknown")
                        alias = device.get("alias", "No alias")
                        print(
                            f"SN: {sn} | DevCode: {devcode} | DevAddr: {devaddr} | Alias: {alias}"
                        )

            elif args.command == "data":
                data = await cli.get_device_data(args.device_sn, args.days)
                if args.raw:
                    print(json.dumps(data, indent=2))
                else:
                    print(
                        f"\n=== Data for Device {args.device_sn} (Last {args.days} day(s)) ==="
                    )
                    for point in data:
                        title = point.get("title", "Unknown")
                        value = point.get("val", "N/A")
                        timestamp = point.get("time", "Unknown")
                        print(f"{title}: {value} ({timestamp})")

            elif args.command == "sp-keys":
                resp = await cli.get_sp_key_parameters(args.device_sn)
                dat = resp.get("dat", resp)
                if args.raw:
                    print(json.dumps(resp, indent=2))
                else:
                    print(f"\n=== SP Key Parameters for {args.device_sn} ===")
                    # Try to present common shapes nicely; otherwise dump keys
                    if isinstance(dat, list):
                        for item in dat[:100]:
                            if isinstance(item, dict):
                                name = (
                                    item.get("name")
                                    or item.get("key")
                                    or item.get("title")
                                    or "(unnamed)"
                                )
                                desc = item.get("desc") or item.get("description") or ""
                                print(f"- {name}: {desc}")
                            else:
                                print(f"- {item}")
                    elif isinstance(dat, dict):
                        # If server returns {"keys": [...]}
                        keys_list = dat.get("keys")
                        if isinstance(keys_list, list):
                            for key in keys_list[:200]:
                                print(f"- {key}")
                        else:
                            for k, v in list(dat.items())[:100]:
                                print(
                                    f"- {k}: {v if isinstance(v, (str, int, float)) else type(v).__name__}"
                                )
                    else:
                        print(dat)

            elif args.command == "set-config":
                resp = await cli.set_device_control_value(
                    args.device_sn, args.param_id, args.value
                )
                print(json.dumps(resp, indent=2))
                if resp.get("err") == 0:
                    print(
                        f"\n✅ Successfully set param {args.param_id} to {args.value}"
                    )
                else:
                    print(f"\n❌ Failed to set param: {resp.get('desc')}")

            elif args.command == "analyze":
                resolved_device_sn = await _resolve_analysis_device_sn(
                    cli,
                    args.device_sn,
                    args.local_report,
                    args.local_inverter_address,
                )
                if args.raw:
                    # For raw mode, just get and print the device data
                    data = await cli.get_device_data(resolved_device_sn, 1)
                    if args.output:
                        _write_private_json(args.output, data)
                        print(f"Raw data saved to {args.output}")
                    else:
                        print(json.dumps(data, indent=2))
                else:
                    analysis = await cli.analyze_device_for_devcode(resolved_device_sn)
                    analysis = _attach_local_evidence(
                        analysis, args.local_report, args.local_inverter_address
                    )
                    if args.redacted:
                        from evidence import redact_analysis

                        analysis = redact_analysis(analysis)

                    if args.template:
                        template_content = cli.generate_devcode_template(analysis)

                        devcode = analysis.get("devcode", "XXXX")
                        if args.output:
                            output_file = args.output
                        else:
                            output_file = f"devcode_{devcode}.py"

                        _write_private_file(output_file, template_content)

                        print(f"\n✅ Generated devcode template: {output_file}")
                        print(f"   Devcode: {devcode}")
                        print(f"   Sensors: {analysis.get('total_sensors')}")
                        if analysis.get("local_evidence"):
                            local_evidence = analysis["local_evidence"]
                            print(
                                "   Local: "
                                f"{local_evidence.get('profile')} / "
                                f"{local_evidence.get('model')}"
                            )

                        if analysis.get("potential_typos"):
                            print(
                                f"\n⚠️  Found {len(analysis['potential_typos'])} potential typos:"
                            )
                            for typo in analysis["potential_typos"][:3]:  # Show first 3
                                print(f"   - {typo['original']} → {typo['suggested']}")

                        print("\nNext steps:")
                        print(f"1. Review and update TODO items in {output_file}")
                        print("2. Test with your collector")
                        print(
                            "3. Copy to custom_components/dessmonitor/device_support/"
                        )
                        print("4. Submit a PR to ha-dessmonitor repository")
                    else:
                        output_data = {
                            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
                            "analysis": analysis,
                        }

                        if args.output:
                            _write_private_json(args.output, output_data)
                            print(f"Analysis saved to {args.output}")
                        else:
                            print(json.dumps(output_data, indent=2))

            elif args.command == "report":
                if args.username:
                    password = args.password or getpass.getpass("Account password: ")
                    if not await cli.authenticate(
                        args.username, password, args.company_key
                    ):
                        sys.exit(1)
                await _run_report(cli, args)

            elif args.command == "verify":
                from evidence import analysis_checksum

                with open(args.file, "r") as f:
                    data = json.load(f)

                analysis = data.get("analysis", data)
                stored = analysis.get("checksum")
                if not stored:
                    print("No checksum found - this is a v1 analysis (pre-checksum).")
                    sys.exit(0)

                # Older reports included the alias, so retain their validation
                # without requiring contributors to regenerate intact exports.
                if hmac.compare_digest(
                    stored, analysis_checksum(analysis)
                ) or hmac.compare_digest(
                    stored, analysis_checksum(analysis, include_collector_alias=True)
                ):
                    print("Checksum OK - analysis data is intact.")
                else:
                    print("Checksum MISMATCH - analysis data has been modified.")
                    sys.exit(1)

        except Exception as e:
            logger.error(f"Command failed: {e}")
            sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
