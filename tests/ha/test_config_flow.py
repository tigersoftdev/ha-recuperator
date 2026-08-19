"""Config flow tests."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant import config_entries, data_entry_flow
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.recuperator.const import (
    CONF_HOST,
    CONF_LANGUAGE,
    CONF_MANUFACTURER,
    CONF_MODEL,
    CONF_PORT,
    CONF_SCAN_INTERVAL,
    CONF_UNIT_ID,
    DOMAIN,
)
from custom_components.recuperator.modbus_client import RecuperatorModbusError


CONNECTION_INPUT = {
    CONF_HOST: "192.0.2.10",
    CONF_PORT: 502,
    CONF_UNIT_ID: 1,
    CONF_SCAN_INTERVAL: 30,
    CONF_LANGUAGE: "en",
}


async def _start(hass: HomeAssistant):
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )


async def _pick_device(hass: HomeAssistant, result, manufacturer: str, model: str):
    """Walk the manufacturer + model steps, returning the connection form."""
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_MANUFACTURER: manufacturer}
    )
    assert result["step_id"] == "model"
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_MODEL: model}
    )


@pytest.mark.asyncio
async def test_happy_path_wanas(hass: HomeAssistant) -> None:
    result = await _start(hass)
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    # The wizard opens on the manufacturer choice.
    assert result["step_id"] == "manufacturer"

    result = await _pick_device(hass, result, "Wanas", "COMBO 630 XF")
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "connection"

    with patch(
        "custom_components.recuperator.config_flow.RecuperatorModbusClient"
    ) as mock_cls:
        mock_cls.return_value.probe = AsyncMock(return_value=[1])
        mock_cls.return_value.close = AsyncMock()
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], CONNECTION_INPUT
        )
        # Wanas ST-340 V2 exposes 75 registers → probe the last one.
        mock_cls.return_value.probe.assert_awaited_once_with(74, 1)

    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    assert result["title"] == "Wanas COMBO 630 XF"
    assert result["data"][CONF_HOST] == "192.0.2.10"
    assert result["data"][CONF_MANUFACTURER] == "Wanas"
    assert result["data"][CONF_MODEL] == "COMBO 630 XF"


@pytest.mark.asyncio
async def test_happy_path_hyundai(hass: HomeAssistant) -> None:
    result = await _start(hass)
    result = await _pick_device(hass, result, "Hyundai", "HRS-PRO650")
    assert result["step_id"] == "connection"

    with patch(
        "custom_components.recuperator.config_flow.RecuperatorModbusClient"
    ) as mock_cls:
        mock_cls.return_value.probe = AsyncMock(return_value=[0])
        mock_cls.return_value.close = AsyncMock()
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], CONNECTION_INPUT
        )
        # HRS-PRO exposes parameters 00-22 → probe register 22.
        mock_cls.return_value.probe.assert_awaited_once_with(22, 1)

    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    assert result["title"] == "Hyundai HRS-PRO650"
    assert result["data"][CONF_MANUFACTURER] == "Hyundai"
    assert result["data"][CONF_MODEL] == "HRS-PRO650"


@pytest.mark.asyncio
async def test_manufacturer_options(hass: HomeAssistant) -> None:
    """Both manufacturers must be offered in the first step."""
    result = await _start(hass)
    schema_keys = {str(key) for key in result["data_schema"].schema}
    assert CONF_MANUFACTURER in schema_keys

    selector = next(iter(result["data_schema"].schema.values()))
    assert selector.config["options"] == ["Wanas", "Hyundai"]


@pytest.mark.asyncio
async def test_model_options_are_manufacturer_specific(hass: HomeAssistant) -> None:
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_MANUFACTURER: "Hyundai"}
    )
    selector = next(iter(result["data_schema"].schema.values()))
    assert selector.config["options"] == [
        "HRS-PRO150",
        "HRS-PRO250",
        "HRS-PRO350",
        "HRS-PRO500",
        "HRS-PRO650",
        "HRS-PRO800",
        "HRS-PRO1000",
        "HRS-PRO1500",
        "HRS-PRO2000",
    ]


@pytest.mark.asyncio
async def test_cannot_connect(hass: HomeAssistant) -> None:
    result = await _start(hass)
    result = await _pick_device(hass, result, "Hyundai", "HRS-PRO350")

    with patch(
        "custom_components.recuperator.config_flow.RecuperatorModbusClient"
    ) as mock_cls:
        mock_cls.return_value.probe = AsyncMock(
            side_effect=RecuperatorModbusError("nope")
        )
        mock_cls.return_value.close = AsyncMock()
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], CONNECTION_INPUT
        )
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "connection"
    assert result["errors"] == {"base": "cannot_connect"}


@pytest.mark.asyncio
async def test_duplicate_aborts(hass: HomeAssistant) -> None:
    MockConfigEntry(
        domain=DOMAIN,
        unique_id="192.0.2.10:502:1",
        data={**CONNECTION_INPUT, CONF_MANUFACTURER: "Wanas", CONF_MODEL: "COMBO 630 XF"},
    ).add_to_hass(hass)

    result = await _start(hass)
    result = await _pick_device(hass, result, "Wanas", "COMBO 630 XF")

    with patch(
        "custom_components.recuperator.config_flow.RecuperatorModbusClient"
    ) as mock_cls:
        mock_cls.return_value.probe = AsyncMock(return_value=[1])
        mock_cls.return_value.close = AsyncMock()
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], CONNECTION_INPUT
        )
    assert result["type"] == data_entry_flow.FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    # The duplicate is caught before any Modbus traffic.
    mock_cls.return_value.probe.assert_not_awaited()
