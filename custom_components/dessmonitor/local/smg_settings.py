"""Writable SMG settings, held in the legacy map's own holding registers.

The published protocol document lists output priority at register 301 and
battery charging priority at 331, both readable and writable. Two owners
stepped through every mode of an Aninerel 4.2 kW (devcode 2376) and an Anenji
5 kW (devcode 6514), and both registers followed each change (#120). ``SUB``
and ``SUF`` are not in the document; their codes come from those tests.
"""

from __future__ import annotations

from collections.abc import Mapping

from .settings import KIND_OPTIONS, LocalSetting


def _register_value(
    setting: LocalSetting, value: str, _readback: Mapping[str, str]
) -> str:
    """Encode a write as ``register=value``."""
    return f"{setting.command}={int(value)}"


# ``command`` is the register. Both are ``declared_only``: which modes exist
# differs between inverters, and only the cloud's option list says which.
SETTINGS: tuple[LocalSetting, ...] = (
    LocalSetting(
        key="output_source_priority",
        name="Output Priority",
        kind=KIND_OPTIONS,
        index=0,
        command="301",
        encode=_register_value,
        options={
            "0": "Utility first (UTI)",
            "1": "Solar first (SOL)",
            "2": "Solar → Battery → Utility (SBU)",
            "3": "Solar → Utility → Battery (SUB)",
            "4": "Solar → Utility feed (SUF)",
        },
        declared_only=True,
    ),
    LocalSetting(
        key="charger_source_priority",
        name="Charger Source Priority",
        kind=KIND_OPTIONS,
        index=1,
        command="331",
        encode=_register_value,
        options={
            "0": "Utility first",
            "1": "Solar first",
            "2": "Solar and Utility",
            "3": "Only Solar",
        },
        declared_only=True,
    ),
)
REGISTERS = tuple(int(setting.command) for setting in SETTINGS)
