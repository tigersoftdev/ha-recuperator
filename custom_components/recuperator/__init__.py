"""Wanas recuperator integration (Modbus TCP)."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform as HAPlatform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.util import dt as dt_util

from .const import (
    CONF_HOST,
    CONF_PORT,
    CONF_SCAN_INTERVAL,
    CONF_UNIT_ID,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_UNIT_ID,
    DOMAIN,
)
from .coordinator import RecuperatorCoordinator
from .modbus_client import RecuperatorModbusClient

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[HAPlatform] = [
    HAPlatform.SENSOR,
    HAPlatform.BINARY_SENSOR,
    HAPlatform.SWITCH,
    HAPlatform.NUMBER,
    HAPlatform.SELECT,
    HAPlatform.DATE,
    HAPlatform.TIME,
]


SERVICE_RESYNC_CLOCK = "resync_clock"


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    """Register domain-level services once."""
    if hass.services.has_service(DOMAIN, SERVICE_RESYNC_CLOCK):
        return True

    async def _resync_clock(call: ServiceCall) -> None:
        entry_id: str = call.data["entry_id"]
        store: dict[str, RecuperatorCoordinator] = hass.data.get(DOMAIN, {})
        coordinator = store.get(entry_id)
        if coordinator is None:
            raise ValueError(f"Unknown config entry: {entry_id}")
        now = dt_util.now().replace(tzinfo=None, second=0, microsecond=0)
        await coordinator.async_write_value("clock", now)

    hass.services.async_register(DOMAIN, SERVICE_RESYNC_CLOCK, _resync_clock)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up a recuperator config entry."""
    data = entry.data
    options = entry.options

    host: str = data[CONF_HOST]
    port: int = data.get(CONF_PORT, 502)
    unit_id: int = options.get(CONF_UNIT_ID, data.get(CONF_UNIT_ID, DEFAULT_UNIT_ID))
    scan_interval: int = options.get(
        CONF_SCAN_INTERVAL, data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
    )

    client = RecuperatorModbusClient(host=host, port=port, unit_id=unit_id)
    coordinator = RecuperatorCoordinator(hass, entry, client, scan_interval)

    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        coordinator: RecuperatorCoordinator = hass.data[DOMAIN].pop(entry.entry_id)
        await coordinator.client.close()
    return unload_ok


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload on options change so scan_interval/unit_id take effect."""
    await hass.config_entries.async_reload(entry.entry_id)
