"""Time platform — controller wall-clock time (register 51)."""

from __future__ import annotations

from datetime import time

from homeassistant.components.time import TimeEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import RecuperatorCoordinator
from .entity import RecuperatorEntity
from .registers import Platform


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: RecuperatorCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        RecuperatorTime(coordinator, entry, r)
        for r in coordinator.registers
        if r.platform == Platform.TIME
    )


class RecuperatorTime(RecuperatorEntity, TimeEntity):
    @property
    def native_value(self) -> time | None:
        v = self._value
        return v if isinstance(v, time) else None

    async def async_set_value(self, value: time) -> None:
        await self.coordinator.async_write_value(self._register.key, value)
