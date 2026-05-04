"""Coordinator tests."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.core import HomeAssistant

from custom_components.recuperator.coordinator import RecuperatorCoordinator


def _fake_entry() -> MagicMock:
    entry = MagicMock()
    entry.entry_id = "abc"
    entry.data = {"host": "192.0.2.10", "port": 502, "unit_id": 1}
    entry.options = {}
    return entry


@pytest.mark.asyncio
async def test_bulk_read_and_decode(hass: HomeAssistant) -> None:
    client = MagicMock()

    # Build 75 raw values (one per register address)
    def _read(address: int, count: int) -> list[int]:
        return list(range(address, address + count))

    client.read_holding = AsyncMock(side_effect=_read)

    entry = _fake_entry()
    coord = RecuperatorCoordinator(hass, entry, client, scan_interval=30)
    data = await coord._async_update_data()

    # addr 0 = supply_airflow, passthrough decoder -> 0
    assert data["supply_airflow"] == 0
    assert data["exhaust_airflow"] == 1
    # addr 38 = gwc_enable, decode_bool(38) == True
    assert data["gwc_enable"] is True
    # addr 4 outside_temp raw=4 -> 0.4 °C
    assert data["outside_temp"] == 0.4


@pytest.mark.asyncio
async def test_write_roundtrip(hass: HomeAssistant) -> None:
    client = MagicMock()
    client.read_holding = AsyncMock(return_value=[0] * 60)
    client.write_register = AsyncMock()

    entry = _fake_entry()
    coord = RecuperatorCoordinator(hass, entry, client, scan_interval=30)
    coord.async_request_refresh = AsyncMock()

    await coord.async_write_value("gwc_enable", True)
    client.write_register.assert_awaited_once_with(38, 1)


@pytest.mark.asyncio
async def test_write_readonly_raises(hass: HomeAssistant) -> None:
    client = MagicMock()
    entry = _fake_entry()
    coord = RecuperatorCoordinator(hass, entry, client, scan_interval=30)

    with pytest.raises(ValueError):
        await coord.async_write_value("supply_airflow", 100)
