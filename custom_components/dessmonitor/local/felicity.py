"""Read-only Modbus RTU register map verified on the Felicity IVEM5048."""

from __future__ import annotations

from .diagnostics import record_query
from .discovery import SendCommand
from .modbus import (
    build_read_holding_request,
    parse_read_holding_response,
    to_signed_16,
)

DRIVER_KEY = "felicity_ivem5048"
TUNNEL_CODE = 258
ADDRESS = 1
IDENTITY = (0x0050, 0x0408)
MODES = {
    0: "Power On",
    1: "Standby",
    2: "Grid Mode",
    3: "Battery",
    4: "Fault",
    5: "Line",
    6: "PV Charge",
}
CHARGE_STAGES = {
    0: "No charge",
    1: "Bulk charge",
    2: "Absorption charge",
    3: "Float charge",
}
BATTERY_FLOW = {
    0: "No power flow",
    1: "Battery charging",
    2: "Battery discharging",
}
LINE_FLOW = {
    0: "No power flow",
    1: "Draw power from Line",
    2: "Feed power to Line",
}


def _power_flow_readings(word: int) -> dict[str, str | None]:
    """Decode supported power-flow flags using the cloud sensor vocabulary."""
    if not word & 1:
        return {"Grid Status": None}
    return {
        "Grid Status": "Line normal" if word & (1 << 14) else "Line abnormal",
        "Battery Status": (
            "Battery connected" if word & (1 << 15) else "Battery disconnected"
        ),
        "PV Status": "PV input normal" if word & (1 << 13) else "PV input abnormal",
        "Load Connection Permission": (
            "Load connect allowable" if word & (1 << 12) else "Load connect unallowed"
        ),
        "Battery Flow": BATTERY_FLOW.get((word >> 10) & 3),
        "Line Flow": LINE_FLOW.get((word >> 8) & 3),
        "PV MPPT Flow": "PV MPPT working" if word & (1 << 7) else "No power flow",
        "Load Status": "Load connected" if word & (1 << 6) else "No power flow",
    }


async def read(send: SendCommand, register: int, count: int) -> tuple[int, ...]:
    """Read one documented block on the verified collector route."""
    request = build_read_holding_request(ADDRESS, register, count)
    with record_query(
        DRIVER_KEY, "read_holding_registers", TUNNEL_CODE, ADDRESS, ADDRESS
    ) as query:
        query.details = {"start_register": register, "register_count": count}
        response = await send(request, TUNNEL_CODE, ADDRESS)
        query.response_bytes = len(response)
        return parse_read_holding_response(
            response, slave_address=ADDRESS, register_count=count
        )


async def read_telemetry(send: SendCommand) -> dict:
    """Read one complete sample using only the spans verified on hardware."""
    mode, stage = await read(send, 0x1101, 2)
    (flow,) = await read(send, 0x1104, 1)
    (grid_voltage,) = await read(send, 0x1117, 1)
    (grid_frequency,) = await read(send, 0x1119, 1)
    voltage, current, battery_power = await read(send, 0x1108, 3)
    (output_voltage,) = await read(send, 0x1111, 1)
    active, apparent = await read(send, 0x111E, 2)
    (pv_voltage,) = await read(send, 0x1126, 1)
    (pv_power,) = await read(send, 0x112A, 1)
    return {
        "Operating mode": MODES.get(mode, "Unknown"),
        "Charge Mode": CHARGE_STAGES.get(stage),
        **_power_flow_readings(flow),
        "Grid Voltage": grid_voltage / 10,
        "Grid Frequency": grid_frequency / 100 if grid_frequency else None,
        "Battery Voltage": voltage / 100,
        "Battery Current": to_signed_16(current),
        "Battery Power": to_signed_16(battery_power),
        "Output Voltage": output_voltage / 10,
        "Output Active Power": to_signed_16(active),
        "Output Apparent Power": apparent,
        "PV Voltage": pv_voltage / 10,
        "PV Power": to_signed_16(pv_power),
    }
