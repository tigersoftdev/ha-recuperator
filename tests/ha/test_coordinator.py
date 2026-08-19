"""Coordinator tests."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
from homeassistant.core import HomeAssistant

from custom_components.recuperator.coordinator import RecuperatorCoordinator


def _fake_entry(manufacturer: str = "Wanas", model: str = "COMBO 630 XF") -> MagicMock:
    entry = MagicMock()
    entry.entry_id = "abc"
    entry.data = {
        "host": "192.0.2.10",
        "port": 502,
        "unit_id": 1,
        "manufacturer": manufacturer,
        "model": model,
    }
    entry.options = {}
    return entry


def _ramp_client() -> MagicMock:
    """A client whose register N always reads back as N."""
    client = MagicMock()

    def _read(address: int, count: int) -> list[int]:
        return list(range(address, address + count))

    client.read_holding = AsyncMock(side_effect=_read)
    client.write_register = AsyncMock()
    return client


@pytest.mark.asyncio
async def test_bulk_read_and_decode(hass: HomeAssistant) -> None:
    coord = RecuperatorCoordinator(hass, _fake_entry(), _ramp_client(), scan_interval=30)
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

    coord = RecuperatorCoordinator(hass, _fake_entry(), client, scan_interval=30)
    coord.async_request_refresh = AsyncMock()

    await coord.async_write_value("gwc_enable", True)
    client.write_register.assert_awaited_once_with(38, 1)


@pytest.mark.asyncio
async def test_write_readonly_raises(hass: HomeAssistant) -> None:
    coord = RecuperatorCoordinator(hass, _fake_entry(), MagicMock(), scan_interval=30)

    with pytest.raises(ValueError):
        await coord.async_write_value("supply_airflow", 100)


@pytest.mark.asyncio
async def test_unknown_model_raises(hass: HomeAssistant) -> None:
    entry = _fake_entry(manufacturer="Hyundai", model="HRS-PRO999")
    with pytest.raises(ValueError):
        RecuperatorCoordinator(hass, entry, MagicMock(), scan_interval=30)


class TestHyundai:
    @pytest.mark.asyncio
    async def test_reads_only_its_own_block(self, hass: HomeAssistant) -> None:
        client = _ramp_client()
        entry = _fake_entry(manufacturer="Hyundai", model="HRS-PRO650")
        coord = RecuperatorCoordinator(hass, entry, client, scan_interval=30)

        assert coord.total_registers == 23
        await coord._async_update_data()
        # Parameters 00-22 fit in a single request.
        client.read_holding.assert_awaited_once_with(0, 23)

    @pytest.mark.asyncio
    async def test_decodes_page_23_registers(self, hass: HomeAssistant) -> None:
        client = MagicMock()
        raw = [0] * 23
        raw[9] = 1          # ERV ON
        raw[10] = 5         # supply fan -> "speed 3" (option index 3)
        raw[11] = 0         # exhaust fan -> stop
        raw[12] = 22        # room temperature
        raw[13] = 65535     # outdoor temperature = -1 °C
        raw[15] = 3         # defrosting temperature
        raw[18] = 0b1010    # bypass on + defrosting
        raw[20] = 0b100000  # EEPROM error
        client.read_holding = AsyncMock(return_value=raw)

        entry = _fake_entry(manufacturer="Hyundai", model="HRS-PRO350")
        coord = RecuperatorCoordinator(hass, entry, client, scan_interval=30)
        data = await coord._async_update_data()

        assert data["power"] is True
        assert data["supply_fan_speed"] == 3
        assert data["exhaust_fan_speed"] == 0
        assert data["room_temp"] == 22
        assert data["outside_temp"] == -1
        assert data["defrost_temp"] == 3
        assert data["bypass_status"] is True
        assert data["defrosting"] is True
        assert data["fire_alarm"] is False
        assert data["bypass_closed"] is False
        assert data["error_eeprom"] is True
        assert data["error_outside_temp"] is False
        assert data["error_code"] == 0b100000
        # Wanas-only keys must not leak into a Hyundai entry.
        assert "supply_airflow" not in data
        assert "device_date" not in data

    @pytest.mark.asyncio
    async def test_fan_speed_write_uses_documented_raw_value(
        self, hass: HomeAssistant
    ) -> None:
        client = MagicMock()
        client.read_holding = AsyncMock(return_value=[0] * 23)
        client.write_register = AsyncMock()

        entry = _fake_entry(manufacturer="Hyundai", model="HRS-PRO500")
        coord = RecuperatorCoordinator(hass, entry, client, scan_interval=30)
        coord.async_request_refresh = AsyncMock()

        # Option index 4 ("speed 4") is raw 8 per the manual.
        await coord.async_write_value("supply_fan_speed", 4)
        client.write_register.assert_awaited_once_with(10, 8)

    @pytest.mark.asyncio
    async def test_readonly_registers_reject_writes(self, hass: HomeAssistant) -> None:
        entry = _fake_entry(manufacturer="Hyundai", model="HRS-PRO500")
        coord = RecuperatorCoordinator(hass, entry, MagicMock(), scan_interval=30)

        for key in ("modbus_address", "room_temp", "error_code", "erv_model"):
            with pytest.raises(ValueError):
                await coord.async_write_value(key, 1)
