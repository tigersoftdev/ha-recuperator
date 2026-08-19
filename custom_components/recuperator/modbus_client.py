"""Thin async wrapper around pymodbus TCP client."""

from __future__ import annotations

import asyncio
import logging

from pymodbus.client import AsyncModbusTcpClient
from pymodbus.exceptions import ConnectionException, ModbusException

_LOGGER = logging.getLogger(__name__)

_TRANSIENT_ERRORS: tuple[type[BaseException], ...] = (
    ConnectionException,
    ModbusException,
    asyncio.TimeoutError,
    OSError,
)


class RecuperatorModbusError(Exception):
    """Raised when a Modbus operation cannot be completed."""


class RecuperatorModbusClient:
    """Minimal async Modbus TCP client with lazy connect + lock."""

    def __init__(self, host: str, port: int, unit_id: int, timeout: float = 8.0) -> None:
        self._host = host
        self._port = port
        self._unit_id = unit_id
        self._timeout = timeout
        self._client: AsyncModbusTcpClient | None = None
        self._lock = asyncio.Lock()

    @property
    def host(self) -> str:
        return self._host

    @property
    def port(self) -> int:
        return self._port

    @property
    def unit_id(self) -> int:
        return self._unit_id

    async def _ensure_connected(self) -> AsyncModbusTcpClient:
        if self._client is None:
            self._client = AsyncModbusTcpClient(
                host=self._host,
                port=self._port,
                timeout=self._timeout,
            )
        if not self._client.connected:
            ok = await self._client.connect()
            if not ok:
                raise RecuperatorModbusError(
                    f"Cannot connect to Modbus TCP at {self._host}:{self._port}"
                )
        return self._client

    async def close(self) -> None:
        async with self._lock:
            await self._reset_client()

    async def _attempt(self, op_name: str, op):
        """Run ``op(client)`` with one reconnect-and-retry on transient errors."""
        client = await self._ensure_connected()
        try:
            result = await op(client)
        except _TRANSIENT_ERRORS as err:
            _LOGGER.warning(
                "Transient Modbus error on %s (%s:%s): %s — reconnecting and retrying once",
                op_name,
                self._host,
                self._port,
                err,
            )
            await self._reset_client()
            client = await self._ensure_connected()
            try:
                result = await op(client)
            except _TRANSIENT_ERRORS as err2:
                await self._reset_client()
                raise RecuperatorModbusError(
                    f"{op_name} failed after retry: {err2}"
                ) from err2
        if result.isError():
            raise RecuperatorModbusError(
                f"{op_name} returned error: {result}"
            )
        return result

    async def read_holding(self, address: int, count: int) -> list[int]:
        """Read ``count`` holding registers starting at ``address``."""
        async with self._lock:
            result = await self._attempt(
                f"read_holding({address}, {count})",
                lambda c: c.read_holding_registers(
                    address=address, count=count, device_id=self._unit_id
                ),
            )
            return list(result.registers)

    async def write_register(self, address: int, value: int) -> None:
        async with self._lock:
            await self._attempt(
                f"write_register({address}, {value})",
                lambda c: c.write_register(
                    address=address, value=value, device_id=self._unit_id
                ),
            )

    async def write_registers(self, address: int, values: list[int]) -> None:
        async with self._lock:
            await self._attempt(
                f"write_registers({address}, {values})",
                lambda c: c.write_registers(
                    address=address, values=values, device_id=self._unit_id
                ),
            )

    async def _reset_client(self) -> None:
        if self._client is not None:
            try:
                self._client.close()
            except Exception:  # noqa: BLE001
                _LOGGER.debug("Ignoring error while closing Modbus client")
            self._client = None

    async def probe(self, address: int = 0, count: int = 1) -> list[int]:
        """Read ``count`` registers as a connection probe.

        Callers pass the last address of the selected model's block so that a
        device which does not implement it answers with a Modbus exception —
        that catches both an unreachable gateway and a mismatched model.
        """
        return await self.read_holding(address, count)
