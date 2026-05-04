"""Number platform."""

from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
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
        RecuperatorNumber(coordinator, entry, r)
        for r in coordinator.registers
        if r.platform == Platform.NUMBER
    )


class RecuperatorNumber(RecuperatorEntity, NumberEntity):
    def __init__(self, coordinator, entry, register) -> None:
        super().__init__(coordinator, entry, register)
        self._integer_step = (
            register.step is not None and float(register.step).is_integer()
        )
        if register.unit:
            self._attr_native_unit_of_measurement = register.unit
        if register.device_class:
            try:
                self._attr_device_class = NumberDeviceClass(register.device_class)
            except ValueError:
                pass
        if register.min_value is not None:
            self._attr_native_min_value = float(register.min_value)
        # Clamp airflow numbers to this model's max.
        if register.key.startswith("speed_") and register.key.endswith("_airflow"):
            self._attr_native_max_value = float(coordinator.device_model.max_airflow)
        elif register.max_value is not None:
            self._attr_native_max_value = float(register.max_value)
        if register.step is not None:
            self._attr_native_step = float(register.step)
            if self._integer_step:
                self._attr_suggested_display_precision = 0
        self._attr_mode = NumberMode.BOX

    @property
    def native_value(self) -> float | None:
        v = self._value
        if v is None:
            return None
        # Whole-number step → return int so str(value) drops the trailing ".0"
        # in the entity state. The HA frontend renders the state string
        # verbatim for number entities, and ``suggested_display_precision``
        # alone does not strip the decimal here.
        if self._integer_step:
            return int(round(float(v)))  # type: ignore[return-value]
        return float(v)

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_write_value(self._register.key, int(round(value)))
