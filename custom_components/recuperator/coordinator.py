"""DataUpdateCoordinator for the recuperator integration."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import CONF_MANUFACTURER, CONF_MODEL, DOMAIN
from .modbus_client import RecuperatorModbusClient, RecuperatorModbusError
from .models import DeviceModel, get_model
from .registers import (
    MAX_CHUNK_SIZE,
    Register,
    encode_datetime_pair,
    index_by_address,
    index_by_key,
)

_LOGGER = logging.getLogger(__name__)


class RecuperatorCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Polls the recuperator and pushes parsed values to entities."""

    config_entry: ConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: RecuperatorModbusClient,
        scan_interval: int,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}:{entry.data.get('host')}:{entry.data.get('port')}",
            update_interval=timedelta(seconds=scan_interval),
            config_entry=entry,
        )
        self.client = client

        manufacturer = entry.data[CONF_MANUFACTURER]
        model_name = entry.data[CONF_MODEL]
        device_model = get_model(manufacturer, model_name)
        if device_model is None:
            raise ValueError(
                f"Unknown device: {manufacturer} {model_name}. "
                f"Add it to MANUFACTURERS in models.py."
            )
        self.device_model: DeviceModel = device_model
        self.registers: tuple[Register, ...] = device_model.registers
        self.registers_by_key: dict[str, Register] = index_by_key(device_model.registers)
        self.registers_by_address: dict[int, Register] = index_by_address(device_model.registers)
        self.total_registers: int = device_model.total_registers

        self._raw: dict[int, int] = {}

    async def _async_update_data(self) -> dict[str, Any]:
        """Read the whole register block and decode into keyed values."""
        try:
            raw = await self._read_all()
        except RecuperatorModbusError as err:
            raise UpdateFailed(str(err)) from err

        self._raw = raw
        parsed: dict[str, Any] = {}
        for reg in self.registers:
            if reg.address not in raw:
                continue
            if reg.decode is None:
                continue
            try:
                parsed[reg.key] = reg.decode(raw[reg.address])
            except Exception as err:  # noqa: BLE001
                _LOGGER.warning("Failed to decode %s: %s", reg.key, err)
                parsed[reg.key] = None

        return parsed

    async def _read_all(self) -> dict[int, int]:
        """Read all registers in chunks and return a flat address->value map."""
        out: dict[int, int] = {}
        address = 0
        while address < self.total_registers:
            count = min(MAX_CHUNK_SIZE, self.total_registers - address)
            values = await self.client.read_holding(address, count)
            for i, v in enumerate(values):
                out[address + i] = v
            address += count
        return out

    def get_register(self, key: str) -> Register:
        return self.registers_by_key[key]

    def get_raw(self, address: int) -> int | None:
        return self._raw.get(address)

    async def async_write_value(self, key: str, value: Any) -> None:
        """Encode and write a value to the controller, then refresh."""
        # Virtual key: atomic write of date(50) + time(51) used by the
        # ``resync_clock`` service. There is no register named "clock".
        if key == "clock":
            date_raw, time_raw = encode_datetime_pair(value)
            await self.client.write_registers(50, [date_raw, time_raw])
            await self.async_request_refresh()
            return

        reg = self.registers_by_key[key]
        if reg.access != "rw":
            raise ValueError(f"Register {key} is read-only")
        if reg.encode is None:
            raise ValueError(f"Register {key} has no encoder")
        raw = reg.encode(value)
        await self.client.write_register(reg.address, raw)
        await self.async_request_refresh()
