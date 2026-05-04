"""Select platform."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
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
        RecuperatorSelect(coordinator, entry, r)
        for r in coordinator.registers
        if r.platform == Platform.SELECT and r.options
    )


class RecuperatorSelect(RecuperatorEntity, SelectEntity):
    def __init__(self, coordinator, entry, register) -> None:
        super().__init__(coordinator, entry, register)
        self._attr_options = list(register.options or ())

    @property
    def current_option(self) -> str | None:
        v = self._value
        if v is None:
            return None
        try:
            return self._attr_options[int(v)]
        except (IndexError, ValueError):
            return None

    async def async_select_option(self, option: str) -> None:
        try:
            index = self._attr_options.index(option)
        except ValueError as err:
            raise ValueError(f"Invalid option: {option}") from err
        await self.coordinator.async_write_value(self._register.key, index)
