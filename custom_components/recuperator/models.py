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

from .const import MANUFACTURER_HYUNDAI, MANUFACTURER_WANAS
from .registers import HYUNDAI_HRS_PRO_REGISTERS, WANAS_ST340_REGISTERS, Register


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
_HYUNDAI_HRS_PRO_TOTAL: Final[int] = _total_from_registers(HYUNDAI_HRS_PRO_REGISTERS)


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

# Hyundai counter-flow PRO series (manual page 1). All nine share the same
# HRS-PRO main control board and therefore the same register map; the number in
# the model name is the nominal airflow in m³/h.
HYUNDAI_MODELS: Final[tuple[DeviceModel, ...]] = tuple(
    DeviceModel(MANUFACTURER_HYUNDAI, f"HRS-PRO{airflow}", airflow,
                HYUNDAI_HRS_PRO_REGISTERS, _HYUNDAI_HRS_PRO_TOTAL)
    for airflow in (150, 250, 350, 500, 650, 800, 1000, 1500, 2000)
)

MANUFACTURERS: Final[dict[str, tuple[DeviceModel, ...]]] = {
    MANUFACTURER_WANAS: WANAS_MODELS,
    MANUFACTURER_HYUNDAI: HYUNDAI_MODELS,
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
