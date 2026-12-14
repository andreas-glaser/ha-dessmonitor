"""One key must not be fed by two of a collector's titles.

Devcodes 2334, 2428 and 2449 report the running state twice: as ``Model``
("Battery Mode") and as ``Operating mode`` ("Battery"). Only the second
resolves, which looked like a reading going nowhere and was raised as one
(#116). Mapping ``Model`` as well would give the canonical key two readings
in one payload, so one is dropped in silence and whichever wins decides the
state those installations publish - a different vocabulary on the same sensor.

Devcode 6400 is the case that does need the mapping: its collector sends
``Model`` and no ``Operating mode`` title at all.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from custom_components.dessmonitor.device_support.device_registry import (
    map_sensor_title,
)
from custom_components.dessmonitor.sensor_titles import resolve_sensor_key
from custom_components.dessmonitor.support_report import normalized_reports

EVIDENCE = Path("docs/evidence/devcodes")

# The devcode, and the evidence that shows it sending both titles.
BOTH_TITLES = [
    pytest.param(2334, "analysis_2334.json", id="devcode_2334"),
    pytest.param(2428, "analysis_2428.json", id="devcode_2428"),
    pytest.param(2449, "analysis_2449.json", id="devcode_2449"),
]


def _titles(filename: str) -> set[str]:
    with EVIDENCE.joinpath(filename).open(encoding="utf-8") as handle:
        reports = normalized_reports(json.load(handle))
    titles: set[str] = set()
    for report in reports:
        titles.update(dict(report["units"]))
        titles.update(report.get("titles") or [])
    return titles


@pytest.mark.parametrize(("devcode", "filename"), BOTH_TITLES)
def test_model_is_not_routed_beside_an_operating_mode_title(
    devcode: int, filename: str
) -> None:
    titles = _titles(filename)
    assert {"Model", "Operating mode"} <= titles, sorted(titles)

    # The title the collector already resolves.
    assert resolve_sensor_key(map_sensor_title(devcode, "Operating mode")) == (
        "Operating mode"
    )
    # And the duplicate, which must reach no key on this devcode.
    assert resolve_sensor_key(map_sensor_title(devcode, "Model")) is None


def test_6400_maps_model_because_it_sends_no_operating_mode() -> None:
    titles = _titles("analysis_6400.json")
    assert "Model" in titles
    assert "Operating mode" not in titles
    assert resolve_sensor_key(map_sensor_title(6400, "Model")) == "Operating mode"
