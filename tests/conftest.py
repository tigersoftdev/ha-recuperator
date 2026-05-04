"""Root fixtures that don't require Home Assistant."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest


@pytest.fixture
def mock_client() -> MagicMock:
    """A fake RecuperatorModbusClient with sensible defaults."""
    client = MagicMock()
    client.host = "192.0.2.10"
    client.port = 502
    client.unit_id = 1
    client.probe = AsyncMock(return_value={"firmware_version": 123})
    client.read_holding = AsyncMock(return_value=[0] * 60)
    client.write_register = AsyncMock()
    client.write_registers = AsyncMock()
    client.close = AsyncMock()
    return client
