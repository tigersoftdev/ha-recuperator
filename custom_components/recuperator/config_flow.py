"""Config & options flow for the recuperator integration."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import (
    CONF_HOST,
    CONF_LANGUAGE,
    CONF_MANUFACTURER,
    CONF_MODEL,
    CONF_PORT,
    CONF_SCAN_INTERVAL,
    CONF_UNIT_ID,
    DEFAULT_LANGUAGE,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_UNIT_ID,
    DOMAIN,
    LANGUAGES,
)
from .models import MANUFACTURERS, DeviceModel, get_model, model_names
from .modbus_client import RecuperatorModbusClient, RecuperatorModbusError

_LOGGER = logging.getLogger(__name__)


def _connection_schema(defaults: dict[str, Any] | None = None) -> vol.Schema:
    d = defaults or {}
    return vol.Schema(
        {
            vol.Required(CONF_HOST, default=d.get(CONF_HOST, "")): TextSelector(
                TextSelectorConfig(type=TextSelectorType.TEXT)
            ),
            vol.Required(CONF_PORT, default=d.get(CONF_PORT, DEFAULT_PORT)): NumberSelector(
                NumberSelectorConfig(min=1, max=65535, step=1, mode=NumberSelectorMode.BOX)
            ),
            vol.Required(
                CONF_UNIT_ID, default=d.get(CONF_UNIT_ID, DEFAULT_UNIT_ID)
            ): NumberSelector(
                NumberSelectorConfig(min=1, max=254, step=1, mode=NumberSelectorMode.BOX)
            ),
            vol.Required(
                CONF_SCAN_INTERVAL,
                default=d.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
            ): NumberSelector(
                NumberSelectorConfig(min=5, max=3600, step=1, mode=NumberSelectorMode.BOX)
            ),
            vol.Required(
                CONF_LANGUAGE, default=d.get(CONF_LANGUAGE, DEFAULT_LANGUAGE)
            ): SelectSelector(
                SelectSelectorConfig(options=list(LANGUAGES), mode=SelectSelectorMode.DROPDOWN)
            ),
        }
    )


class RecuperatorConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the initial setup wizard.

    Manufacturer and model are picked first so the connection probe can read a
    register that only the selected controller implements — that validates the
    gateway *and* the model choice in one round-trip.
    """

    VERSION = 1

    def __init__(self) -> None:
        self._manufacturer: str | None = None
        self._device_model: DeviceModel | None = None

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self.async_step_manufacturer(user_input)

    async def async_step_manufacturer(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            self._manufacturer = user_input[CONF_MANUFACTURER]
            return await self.async_step_model()

        schema = vol.Schema(
            {
                vol.Required(CONF_MANUFACTURER): SelectSelector(
                    SelectSelectorConfig(
                        options=list(MANUFACTURERS.keys()),
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                )
            }
        )
        return self.async_show_form(step_id="manufacturer", data_schema=schema)

    async def async_step_model(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        assert self._manufacturer is not None
        options = model_names(self._manufacturer)

        if user_input is not None:
            device_model = get_model(self._manufacturer, user_input[CONF_MODEL])
            if device_model is not None:
                self._device_model = device_model
                return await self.async_step_connection()
            # Unreachable via the UI (the selector validates against ``options``);
            # re-show the form rather than blowing up on a hand-crafted request.

        schema = vol.Schema(
            {
                vol.Required(CONF_MODEL): SelectSelector(
                    SelectSelectorConfig(options=options, mode=SelectSelectorMode.DROPDOWN)
                )
            }
        )
        return self.async_show_form(step_id="model", data_schema=schema)

    async def async_step_connection(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        assert self._device_model is not None
        device_model = self._device_model
        errors: dict[str, str] = {}

        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            port = int(user_input[CONF_PORT])
            unit_id = int(user_input[CONF_UNIT_ID])
            scan_interval = int(user_input[CONF_SCAN_INTERVAL])
            language = user_input[CONF_LANGUAGE]

            unique_id = f"{host}:{port}:{unit_id}"
            await self.async_set_unique_id(unique_id)
            self._abort_if_unique_id_configured()

            client = RecuperatorModbusClient(host=host, port=port, unit_id=unit_id)
            try:
                # Last register of this model's block: a controller with a
                # smaller map answers "illegal data address".
                await client.probe(device_model.total_registers - 1, 1)
            except RecuperatorModbusError as err:
                _LOGGER.debug("Probe failed: %s", err)
                errors["base"] = "cannot_connect"
            finally:
                await client.close()

            if not errors:
                return self.async_create_entry(
                    title=f"{device_model.manufacturer} {device_model.model}",
                    data={
                        CONF_HOST: host,
                        CONF_PORT: port,
                        CONF_UNIT_ID: unit_id,
                        CONF_SCAN_INTERVAL: scan_interval,
                        CONF_LANGUAGE: language,
                        CONF_MANUFACTURER: device_model.manufacturer,
                        CONF_MODEL: device_model.model,
                    },
                )

        return self.async_show_form(
            step_id="connection",
            data_schema=_connection_schema(user_input),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(entry: ConfigEntry) -> OptionsFlow:
        return RecuperatorOptionsFlow(entry)


class RecuperatorOptionsFlow(OptionsFlow):
    """Let the user tune unit_id, scan_interval, language after install."""

    def __init__(self, entry: ConfigEntry) -> None:
        self._entry = entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(
                title="",
                data={
                    CONF_UNIT_ID: int(user_input[CONF_UNIT_ID]),
                    CONF_SCAN_INTERVAL: int(user_input[CONF_SCAN_INTERVAL]),
                    CONF_LANGUAGE: user_input[CONF_LANGUAGE],
                },
            )

        current = {**self._entry.data, **self._entry.options}
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_UNIT_ID, default=current.get(CONF_UNIT_ID, DEFAULT_UNIT_ID)
                ): NumberSelector(
                    NumberSelectorConfig(min=1, max=254, step=1, mode=NumberSelectorMode.BOX)
                ),
                vol.Required(
                    CONF_SCAN_INTERVAL,
                    default=current.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                ): NumberSelector(
                    NumberSelectorConfig(min=5, max=3600, step=1, mode=NumberSelectorMode.BOX)
                ),
                vol.Required(
                    CONF_LANGUAGE, default=current.get(CONF_LANGUAGE, DEFAULT_LANGUAGE)
                ): SelectSelector(
                    SelectSelectorConfig(options=list(LANGUAGES), mode=SelectSelectorMode.DROPDOWN)
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
