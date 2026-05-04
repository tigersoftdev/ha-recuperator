"""Binary sensor platform."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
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
        RecuperatorBinarySensor(coordinator, entry, r)
        for r in coordinator.registers
        if r.platform == Platform.BINARY_SENSOR
    )


class RecuperatorBinarySensor(RecuperatorEntity, BinarySensorEntity):
    def __init__(self, coordinator, entry, register) -> None:
        super().__init__(coordinator, entry, register)
        if register.device_class:
            try:
                self._attr_device_class = BinarySensorDeviceClass(register.device_class)
            except ValueError:
                pass

    @property
    def is_on(self) -> bool | None:
        v = self._value
        if v is None:
            return None
        return bool(v)
