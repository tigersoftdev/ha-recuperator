"""Diagnostics support — dumps coordinator state with sensitive fields redacted."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import CONF_HOST, DOMAIN
from .coordinator import RecuperatorCoordinator

REDACTED = {CONF_HOST}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    coordinator: RecuperatorCoordinator = hass.data[DOMAIN][entry.entry_id]
    raw_snapshot = {
        str(addr): value for addr, value in getattr(coordinator, "_raw", {}).items()
    }
    return {
        "entry": {
            "data": async_redact_data(dict(entry.data), REDACTED),
            "options": async_redact_data(dict(entry.options), REDACTED),
        },
        "coordinator": {
            "last_update_success": coordinator.last_update_success,
            "parsed": coordinator.data or {},
            "raw": raw_snapshot,
        },
    }
