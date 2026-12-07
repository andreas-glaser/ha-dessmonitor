"""What a local-only entry's support report can honestly claim (#100).

The number a local entry reports is the collector's *tunnel* code - 258 on the
PI30 collectors, 2452 on the PI18 ones, 767 on the GreenPoint in #102 - and
not a cloud devcode. A devcode profile for it will never exist and would do
nothing if it did: the protocol driver names every reading itself and
publishes only the ones it named, so a local report's unresolved list is
always empty and its profile is always absent.

``classify_support`` therefore always said "unsupported", and whether a local
owner ever saw that word depended on whether their tunnel code happened to
collide with a cloud devcode that has a profile. 2452 does. 258 does not. So
one local reporter's download said supported and the next one's said
unsupported on identical, fully working hardware, and the second of those two
filed a device-support request for a devcode that cannot have one.
"""

from __future__ import annotations

from custom_components.dessmonitor.support_report import (
    LOCAL_TRANSPORT,
    SUPPORTED,
    UNSUPPORTED,
    build_support_report,
    classify_support,
)

# The sixteen readings the Firman FH11K0110 in #100 publishes over PI30, every
# one of which resolved, on tunnel code 258, which has no cloud profile.
LOCAL_READINGS = [
    {"title": "Battery Voltage", "val": "53.0", "unit": "V"},
    {"title": "Grid Voltage", "val": "0.0", "unit": "V"},
    {"title": "Output Active Power", "val": "109.0", "unit": "W"},
    {"title": "PV Charge Power", "val": "0.0", "unit": "W"},
    {"title": "State of Charge", "val": "92.0", "unit": "%"},
]


def test_a_local_report_does_not_claim_a_devcode_verdict() -> None:
    """The reporter's own case: every reading resolved, status "unsupported"."""
    report = build_support_report(
        devcode=258, readings=LOCAL_READINGS, local_transport=True
    )

    support = report["support"]
    assert support["status"] == LOCAL_TRANSPORT
    assert support["resolved"] == len(LOCAL_READINGS)
    assert support["unresolved_with_unit"] == []
    # And the file says why, because the file is what a reporter reads.
    assert "tunnel code" in support["note"]
    assert "devcode profile" in support["note"]


def test_the_same_readings_on_a_cloud_entry_are_judged_as_before() -> None:
    """Nothing changes for the mode the three statuses are about."""
    report = build_support_report(devcode=258, readings=LOCAL_READINGS)

    assert report["support"]["status"] == UNSUPPORTED
    assert "note" not in report["support"]


def test_a_colliding_tunnel_code_no_longer_decides_the_answer() -> None:
    """2452 is a cloud devcode with a profile and also a PI18 tunnel code.

    Two local owners with the same hardware and different collectors used to
    get different verdicts for that reason alone.
    """
    assert classify_support(2452, [], local_transport=True) == LOCAL_TRANSPORT
    assert classify_support(258, [], local_transport=True) == LOCAL_TRANSPORT
    # Off the local path, the collision is irrelevant and the profile decides.
    assert classify_support(2452, []) == SUPPORTED
    assert classify_support(258, []) == UNSUPPORTED


def test_a_hybrid_report_is_still_a_devcode_report() -> None:
    """Hybrid readings are local, and its devcode is a real cloud devcode.

    The profile decides what the cloud half publishes and what the
    ``cloud_under_overlay`` block is classified against, so the verdict there
    is the devcode's as it always was.
    """
    report = build_support_report(devcode=2452, readings=LOCAL_READINGS)

    assert report["support"]["status"] == SUPPORTED
