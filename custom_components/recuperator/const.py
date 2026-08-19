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
MANUFACTURER_HYUNDAI: Final = "Hyundai"

SENSOR_ERROR_RAW: Final = 63066
TEMP_NEGATIVE_THRESHOLD: Final = 32768

# --- Hyundai HRS-PRO ---------------------------------------------------------
# The HRS-PRO controller reports temperatures as plain signed whole °C with no
# documented sensor-error sentinel. Readings outside this window are treated as
# a disconnected/faulty probe (the controller flags those via register 20).
HYUNDAI_TEMP_MIN_C: Final = -50
HYUNDAI_TEMP_MAX_C: Final = 99

# Register 7 (CO₂ set-point) is documented as raw 0x28–0xC8 ⇒ 392–1960 ppm,
# i.e. 9.8 ppm per step (0x66 = 102 ⇒ 999.6 ≈ the documented 1000 ppm default).
HYUNDAI_CO2_PPM_PER_STEP: Final = 9.8
HYUNDAI_CO2_RAW_MIN: Final = 0x28
HYUNDAI_CO2_RAW_MAX: Final = 0xC8
