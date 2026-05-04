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


@pytest.mark.asyncio
async def test_happy_path(hass: HomeAssistant) -> None:
    result = await _start(hass)
    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "user"

    with patch(
        "custom_components.recuperator.config_flow.RecuperatorModbusClient"
    ) as mock_cls:
        mock_cls.return_value.probe = AsyncMock(return_value={"firmware_version": 1})
        mock_cls.return_value.close = AsyncMock()
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], CONNECTION_INPUT
        )

    assert result["type"] == data_entry_flow.FlowResultType.FORM
    assert result["step_id"] == "manufacturer"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_MANUFACTURER: "Wanas"}
    )
    assert result["step_id"] == "model"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_MODEL: "COMBO 630 XF"}
    )
    assert result["type"] == data_entry_flow.FlowResultType.CREATE_ENTRY
    assert result["title"] == "Wanas COMBO 630 XF"
    assert result["data"][CONF_HOST] == "192.0.2.10"


@pytest.mark.asyncio
async def test_cannot_connect(hass: HomeAssistant) -> None:
    result = await _start(hass)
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
    assert result["errors"] == {"base": "cannot_connect"}


@pytest.mark.asyncio
async def test_duplicate_aborts(hass: HomeAssistant) -> None:
    MockConfigEntry(
        domain=DOMAIN,
        unique_id="192.0.2.10:502:1",
        data={**CONNECTION_INPUT, CONF_MANUFACTURER: "Wanas", CONF_MODEL: "COMBO 630 XF"},
    ).add_to_hass(hass)

    result = await _start(hass)
    with patch(
        "custom_components.recuperator.config_flow.RecuperatorModbusClient"
    ) as mock_cls:
        mock_cls.return_value.probe = AsyncMock(return_value={"firmware_version": 1})
        mock_cls.return_value.close = AsyncMock()
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], CONNECTION_INPUT
        )
    assert result["type"] == data_entry_flow.FlowResultType.ABORT
    assert result["reason"] == "already_configured"
