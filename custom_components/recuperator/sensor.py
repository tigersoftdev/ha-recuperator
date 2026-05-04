"""Sensor platform."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import RecuperatorCoordinator
from .entity import RecuperatorEntity
from .registers import Platform, compute_heat_recovery_efficiency


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: RecuperatorCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[RecuperatorSensor | AnyErrorSensor | HeatRecoveryEfficiencySensor] = [
        RecuperatorSensor(coordinator, entry, r)
        for r in coordinator.registers
        if r.platform == Platform.SENSOR
    ]
    if "error_code" in coordinator.registers_by_key:
        entities.append(AnyErrorSensor(coordinator, entry))
    if "supply_temp" in coordinator.registers_by_key:
        entities.append(HeatRecoveryEfficiencySensor(coordinator, entry))
    async_add_entities(entities)


class RecuperatorSensor(RecuperatorEntity, SensorEntity):
    """A sensor backed by a single register."""

    def __init__(self, coordinator, entry, register) -> None:
        super().__init__(coordinator, entry, register)
        if register.unit:
            self._attr_native_unit_of_measurement = register.unit
        if register.device_class:
            try:
                self._attr_device_class = SensorDeviceClass(register.device_class)
            except ValueError:
                pass
        if register.state_class:
            try:
                self._attr_state_class = SensorStateClass(register.state_class)
            except ValueError:
                pass

    @property
    def native_value(self):
        return self._value


class AnyErrorSensor(RecuperatorEntity, SensorEntity):
    """Derived boolean-ish sensor: true when error_code != 0."""

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry, coordinator.registers_by_key["error_code"])
        self._attr_translation_key = "any_error"
        self._attr_unique_id = self._attr_unique_id.replace("error_code", "any_error")
        self._attr_icon = "mdi:alert-circle"
        self._attr_entity_category = None

    @property
    def native_value(self):
        v = self.coordinator.data.get("error_code") if self.coordinator.data else None
        if v is None:
            return None
        return "error" if v != 0 else "ok"


class HeatRecoveryEfficiencySensor(RecuperatorEntity, SensorEntity):
    """Sensible heat-recovery efficiency computed from temperatures.

    η = (T_supply − T_outside) / (T_room − T_outside) × 100 %

    Returns ``None`` (entity becomes unavailable) when:
    - any of the three temperatures is missing / sensor error,
    - bypass is active (heat exchanger is bypassed by design),
    - |T_room − T_outside| is too small for the ratio to be meaningful.
    """

    _attr_native_unit_of_measurement = "%"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:heat-wave"
    _attr_suggested_display_precision = 1

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry, coordinator.registers_by_key["supply_temp"])
        self._attr_translation_key = "heat_recovery_efficiency"
        self._attr_unique_id = self._attr_unique_id.replace(
            "supply_temp", "heat_recovery_efficiency"
        )
        self._attr_entity_category = None
        self._attr_device_class = None

    @property
    def native_value(self):
        data = self.coordinator.data or {}
        return compute_heat_recovery_efficiency(
            data.get("outside_temp"),
            data.get("supply_temp"),
            data.get("room_temp"),
            data.get("bypass_status"),
        )
