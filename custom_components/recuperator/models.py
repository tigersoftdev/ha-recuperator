"""Supported manufacturers and models for the recuperator integration.

Each ``DeviceModel`` carries its own Modbus register map, so adding a new
controller from a different manufacturer is a matter of:

1. Building a new ``tuple[Register, ...]`` describing its registers.
2. Declaring one or more ``DeviceModel`` instances that reference it.
3. Adding the manufacturer to ``MANUFACTURERS``.

No changes to the coordinator or entity platforms are required.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from .const import MANUFACTURER_WANAS
from .registers import WANAS_ST340_REGISTERS, Register


@dataclass(frozen=True, slots=True)
class DeviceModel:
    """Description of a supported device model."""

    manufacturer: str
    model: str
    max_airflow: int
    registers: tuple[Register, ...]
    total_registers: int


def _total_from_registers(regs: tuple[Register, ...]) -> int:
    """Highest register address + 1 — the block size to read each cycle."""
    return max(r.address for r in regs) + 1


_WANAS_ST340_TOTAL: Final[int] = _total_from_registers(WANAS_ST340_REGISTERS)


WANAS_MODELS: Final[tuple[DeviceModel, ...]] = (
    DeviceModel(MANUFACTURER_WANAS, "COMBO 430 XF", 430,
                WANAS_ST340_REGISTERS, _WANAS_ST340_TOTAL),
    DeviceModel(MANUFACTURER_WANAS, "COMBO 630 XF", 630,
                WANAS_ST340_REGISTERS, _WANAS_ST340_TOTAL),
    DeviceModel(MANUFACTURER_WANAS, "COMBO 830 XF", 830,
                WANAS_ST340_REGISTERS, _WANAS_ST340_TOTAL),
    DeviceModel(MANUFACTURER_WANAS, "COMBO 1330 XF", 1330,
                WANAS_ST340_REGISTERS, _WANAS_ST340_TOTAL),
)

MANUFACTURERS: Final[dict[str, tuple[DeviceModel, ...]]] = {
    MANUFACTURER_WANAS: WANAS_MODELS,
}


def model_names(manufacturer: str) -> list[str]:
    """Return model names available for a manufacturer."""
    return [m.model for m in MANUFACTURERS.get(manufacturer, ())]


def get_model(manufacturer: str, model: str) -> DeviceModel | None:
    """Look up a model by manufacturer + model name."""
    for m in MANUFACTURERS.get(manufacturer, ()):
        if m.model == model:
            return m
    return None
