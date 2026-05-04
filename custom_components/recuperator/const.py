"""Constants for the recuperator integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "recuperator"

CONF_HOST: Final = "host"
CONF_PORT: Final = "port"
CONF_UNIT_ID: Final = "unit_id"
CONF_SCAN_INTERVAL: Final = "scan_interval"
CONF_LANGUAGE: Final = "language"
CONF_MANUFACTURER: Final = "manufacturer"
CONF_MODEL: Final = "model"

DEFAULT_PORT: Final = 502
DEFAULT_UNIT_ID: Final = 1
DEFAULT_SCAN_INTERVAL: Final = 15
DEFAULT_LANGUAGE: Final = "en"

LANGUAGES: Final = ["en", "pl"]

MANUFACTURER_WANAS: Final = "Wanas"

SENSOR_ERROR_RAW: Final = 63066
TEMP_NEGATIVE_THRESHOLD: Final = 32768
