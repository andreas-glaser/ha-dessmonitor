"""The device registry refuses a field that is not a string.

It does not ignore it: a non-string `model`, `model_id` or `sw_version` raises
and takes the config entry's devices down with it. Some devcodes report their
software version as a bare number - which is why `Software version` is the
declared exception in `tests/test_sensor_value_types.py` - and the same vendor
payload feeds the device registry.
"""

from __future__ import annotations

import pytest

from custom_components.dessmonitor.utils import create_device_info


@pytest.mark.parametrize(
    ("firmware", "expected"),
    [
        ("1.08.21", "1.08.21"),
        (10821, "10821"),
        (1.08, "1.08"),
        (None, "Unknown"),
    ],
)
def test_the_software_version_reaches_the_registry_as_a_string(
    firmware: object, expected: str
) -> None:
    info = create_device_info(
        "SN", {"alias": "Home", "firmware": firmware}, {"pn": "PN"}
    )
    assert info["sw_version"] == expected
    assert isinstance(info["sw_version"], str)


@pytest.mark.parametrize(
    ("model", "expected"),
    [
        ("Axpert MAX", "Axpert MAX"),
        (6400, "6400"),
        (None, "Energy Storage Inverter"),
        ("", "Energy Storage Inverter"),
    ],
)
def test_the_model_reaches_the_registry_as_a_string(
    model: object, expected: str
) -> None:
    info = create_device_info("SN", {"alias": "Home", "model": model}, {"pn": "PN"})
    assert info["model"] == expected
    assert isinstance(info["model"], str)


def test_a_value_of_no_use_as_a_name_is_dropped_rather_than_stringified() -> None:
    """A dict or a list rendered into a model string would be worse than none."""
    info = create_device_info(
        "SN", {"alias": "Home", "model": {"a": 1}, "firmware": ["x"]}, {"pn": "PN"}
    )
    assert info["model"] == "Energy Storage Inverter"
    assert info["sw_version"] is None
