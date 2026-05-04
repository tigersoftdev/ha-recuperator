"""Common entity base for the recuperator integration."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_HOST, CONF_MANUFACTURER, CONF_MODEL, CONF_PORT, CONF_UNIT_ID, DOMAIN
from .coordinator import RecuperatorCoordinator
from .registers import Register


def _map_category(raw: str | None) -> EntityCategory | None:
    if raw == "diagnostic":
        return EntityCategory.DIAGNOSTIC
    if raw == "config":
        return EntityCategory.CONFIG
    return None


class RecuperatorEntity(CoordinatorEntity[RecuperatorCoordinator]):
    """Base entity bound to a single register key."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: RecuperatorCoordinator,
        entry: ConfigEntry,
        register: Register,
    ) -> None:
        super().__init__(coordinator)
        self._register = register
        self._entry = entry

        host = entry.data[CONF_HOST]
        port = entry.data.get(CONF_PORT, 502)
        unit_id = entry.data.get(CONF_UNIT_ID, 1)
        manufacturer = entry.data[CONF_MANUFACTURER]
        model = entry.data[CONF_MODEL]

        device_id = f"{host}_{port}_{unit_id}"
        self._attr_unique_id = f"{device_id}_{register.key}"
        self._attr_translation_key = register.key
        self._attr_entity_registry_enabled_default = register.enabled_by_default
        self._attr_entity_category = _map_category(register.entity_category)
        if register.icon:
            self._attr_icon = register.icon

        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device_id)},
            name=f"{manufacturer} {model}",
            manufacturer=manufacturer,
            model=model,
            configuration_url=f"http://{host}",
        )

    @property
    def _value(self) -> Any:
        return self.coordinator.data.get(self._register.key) if self.coordinator.data else None

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data is not None
