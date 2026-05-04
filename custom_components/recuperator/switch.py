"""Switch platform."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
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
        RecuperatorSwitch(coordinator, entry, r)
        for r in coordinator.registers
        if r.platform == Platform.SWITCH
    )


class RecuperatorSwitch(RecuperatorEntity, SwitchEntity):
    @property
    def is_on(self) -> bool | None:
        v = self._value
        return None if v is None else bool(v)

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_write_value(self._register.key, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_write_value(self._register.key, False)
