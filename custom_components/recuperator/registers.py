"""Modbus register maps for the supported recuperator controllers.

Single source of truth for every register, its access mode, encoding, and
the Home Assistant platform it should surface on. One tuple per controller:

* ``WANAS_ST340_REGISTERS``      — Wanas ST-340 V2 (75 registers)
* ``HYUNDAI_HRS_PRO_REGISTERS``  — Hyundai HRS-PRO main control (23 registers)

Wanas temperature encoding per PDF (pages 57-58):
    raw == 63066          -> sensor error (decoded to None)
    raw >= 32768          -> signed = raw - 65536 (negative temperatures)
    temp_c = signed * 0.1

Date register (addr 50) bit layout:
    bits 0..6   year (year - 2000, 0..127)
    bits 7..10  month (1..12)
    bits 11..15 day (1..31)

Time register (addr 51) bit layout:
    bits 0..6   minute (0..59)
    bits 7..15  hour (0..23, 9 bits reserved in spec)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time
from enum import StrEnum
from typing import Any, Callable

from .const import (
    HYUNDAI_CO2_PPM_PER_STEP,
    HYUNDAI_CO2_RAW_MAX,
    HYUNDAI_CO2_RAW_MIN,
    HYUNDAI_TEMP_MAX_C,
    HYUNDAI_TEMP_MIN_C,
    SENSOR_ERROR_RAW,
    TEMP_NEGATIVE_THRESHOLD,
)


class Platform(StrEnum):
    SENSOR = "sensor"
    BINARY_SENSOR = "binary_sensor"
    SWITCH = "switch"
    NUMBER = "number"
    SELECT = "select"
    DATE = "date"
    TIME = "time"


class Access(StrEnum):
    R = "r"
    RW = "rw"


def decode_temperature(raw: int) -> float | None:
    """Decode a temperature register value to °C, or None on sensor error."""
    if raw == SENSOR_ERROR_RAW:
        return None
    signed = raw - 65536 if raw >= TEMP_NEGATIVE_THRESHOLD else raw
    return round(signed * 0.1, 1)


def encode_temperature(value: float) -> int:
    """Encode °C to the 16-bit register value."""
    raw = int(round(value * 10))
    if raw < 0:
        raw += 65536
    return raw & 0xFFFF


def decode_humidity(raw: int) -> float | None:
    """Decode humidity register (raw = 10 × %RH).

    Values above 1000 (i.e. > 100.0 %RH) indicate the sensor is disconnected
    or reporting an error — decode to ``None`` so the entity becomes
    *unavailable* instead of displaying nonsense like ``63982 %``.
    """
    if raw > 1000:
        return None
    return round(raw * 0.1, 1)


def decode_signed(raw: int) -> int:
    """Interpret a 16-bit register as a signed integer."""
    return raw - 65536 if raw >= TEMP_NEGATIVE_THRESHOLD else raw


def encode_signed(value: float) -> int:
    """Encode a signed integer into a 16-bit register value."""
    raw = int(round(value))
    if raw < 0:
        raw += 65536
    return raw & 0xFFFF


def decode_temperature_whole(raw: int) -> int | None:
    """Decode a whole-degree signed temperature register.

    Used by controllers that report °C with 1 °C resolution and no dedicated
    sensor-error sentinel; implausible readings decode to ``None`` so the
    entity goes *unavailable* instead of showing garbage.
    """
    value = decode_signed(raw)
    if not HYUNDAI_TEMP_MIN_C <= value <= HYUNDAI_TEMP_MAX_C:
        return None
    return value


def decode_co2_ppm(raw: int) -> int | None:
    """Decode the Hyundai CO₂ set-point register to ppm."""
    if not HYUNDAI_CO2_RAW_MIN <= raw <= HYUNDAI_CO2_RAW_MAX:
        return None
    return int(round(raw * HYUNDAI_CO2_PPM_PER_STEP))


def encode_co2_ppm(value: float) -> int:
    """Encode ppm back to the Hyundai CO₂ set-point register value."""
    raw = int(round(value / HYUNDAI_CO2_PPM_PER_STEP))
    return max(HYUNDAI_CO2_RAW_MIN, min(HYUNDAI_CO2_RAW_MAX, raw))


def bit_decoder(bit: int) -> Callable[[int], bool]:
    """Build a decoder extracting a single bit from a bitmask register."""

    def _decode(raw: int) -> bool:
        return bool(raw >> bit & 1)

    return _decode


def value_map_decoder(values: tuple[int, ...]) -> Callable[[int], int | None]:
    """Build a decoder mapping a raw value to its index in ``values``.

    For selects whose raw register values are not consecutive. Unknown raw
    values decode to ``None`` so the select reports no current option rather
    than picking the wrong one.
    """
    lookup = {raw: index for index, raw in enumerate(values)}

    def _decode(raw: int) -> int | None:
        return lookup.get(raw)

    return _decode


def value_map_encoder(values: tuple[int, ...]) -> Callable[[Any], int]:
    """Build an encoder mapping an option index back to its raw value."""

    def _encode(index: Any) -> int:
        i = int(index)
        if not 0 <= i < len(values):
            raise ValueError(f"option index out of range: {index}")
        return values[i]

    return _encode


def decode_bool(raw: int) -> bool:
    return bool(raw)


def encode_bool(value: bool) -> int:
    return 1 if value else 0


def decode_date(raw: int) -> date | None:
    """Decode the packed date register to a ``datetime.date``."""
    day = (raw >> 11) & 0x1F
    month = (raw >> 7) & 0x0F
    year = 2000 + (raw & 0x7F)
    if day == 0 or month == 0:
        return None
    try:
        return date(year, month, day)
    except ValueError:
        return None


def encode_date(value: date) -> int:
    year = value.year - 2000
    if not 0 <= year <= 127:
        raise ValueError(f"year out of range: {value.year}")
    return ((value.day & 0x1F) << 11) | ((value.month & 0x0F) << 7) | (year & 0x7F)


def decode_time(raw: int) -> time:
    """Decode the packed time register to a ``datetime.time``."""
    minute = raw & 0x7F
    hour = (raw >> 7) & 0x1FF
    hour = min(hour, 23)
    minute = min(minute, 59)
    return time(hour=hour, minute=minute)


def encode_time(value: time) -> int:
    return ((value.hour & 0x1FF) << 7) | (value.minute & 0x7F)


def encode_datetime_pair(value: datetime) -> tuple[int, int]:
    """Encode a datetime as (date_raw, time_raw) for atomic clock writes."""
    return encode_date(value.date()), encode_time(value.time())


# Minimum |T_return − T_outside| (°C) for the efficiency formula to be
# meaningful. Below this the denominator is dominated by sensor noise.
EFFICIENCY_MIN_DELTA_C: float = 5.0


def compute_heat_recovery_efficiency(
    outside_temp: float | None,
    supply_temp: float | None,
    room_temp: float | None,
    bypass_active: bool | None,
) -> float | None:
    """Sensible heat-recovery efficiency in percent.

    ``η = (T_supply − T_outside) / (T_room − T_outside) × 100``

    Returns ``None`` when any input is missing, the bypass is open, or the
    temperature delta is too small to be meaningful. Result is clamped to
    [0, 100] and rounded to 0.1 %.
    """
    if outside_temp is None or supply_temp is None or room_temp is None:
        return None
    if bypass_active:
        return None
    delta = room_temp - outside_temp
    if abs(delta) < EFFICIENCY_MIN_DELTA_C:
        return None
    pct = (supply_temp - outside_temp) / delta * 100.0
    return round(max(0.0, min(100.0, pct)), 1)


FAN_SPEED_OPTIONS: tuple[str, ...] = ("stop", "empty_house", "work", "airing")
DAY_OF_WEEK_OPTIONS: tuple[str, ...] = (
    "sunday",
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
)
BAUD_OPTIONS: tuple[str, ...] = (
    "2400",
    "4800",
    "9600",
    "19200",
    "38400",
    "57600",
    "115200",
)
COMM_PARAM_OPTIONS: tuple[str, ...] = (
    "n_8_1",
    "e_8_1",
    "o_8_1",
    "n_8_2",
    "e_8_2",
    "o_8_2",
)

# Hyundai HRS-PRO fan speed (registers 10 & 11). The raw values are *not*
# consecutive — the documented mapping is:
#   0=stop, 2=speed 1, 3=speed 2, 5=speed 3, 8=speed 4, 9=speed 5,
#   10=speed 6, 11=speed 7, 12=speed 8, 13=speed 9, 14=speed 10
HYUNDAI_FAN_SPEED_OPTIONS: tuple[str, ...] = (
    "stop",
    "speed_1",
    "speed_2",
    "speed_3",
    "speed_4",
    "speed_5",
    "speed_6",
    "speed_7",
    "speed_8",
    "speed_9",
    "speed_10",
)
HYUNDAI_FAN_SPEED_VALUES: tuple[int, ...] = (0, 2, 3, 5, 8, 9, 10, 11, 12, 13, 14)


@dataclass(frozen=True, slots=True)
class Register:
    """Description of a single Modbus holding register."""

    address: int
    access: Access
    platform: Platform
    key: str
    decode: Callable[[int], Any] | None = None
    encode: Callable[[Any], int] | None = None
    min_value: float | None = None
    max_value: float | None = None
    step: float | None = None
    unit: str | None = None
    device_class: str | None = None
    state_class: str | None = None
    entity_category: str | None = None  # "diagnostic" | "config"
    options: tuple[str, ...] | None = None
    icon: str | None = None
    enabled_by_default: bool = True


def _passthrough(raw: int) -> int:
    return raw


def _identity_encode(value: int) -> int:
    return int(value) & 0xFFFF


WANAS_ST340_REGISTERS: tuple[Register, ...] = (
    # --- Airflow (0-1) ---
    Register(0, Access.R, Platform.SENSOR, "supply_airflow",
             decode=_passthrough, min_value=0, max_value=1600,
             unit="m³/h", state_class="measurement", icon="mdi:fan-chevron-up"),
    Register(1, Access.R, Platform.SENSOR, "exhaust_airflow",
             decode=_passthrough, min_value=0, max_value=1600,
             unit="m³/h", state_class="measurement", icon="mdi:fan-chevron-down"),
    # --- Current fan speed (2-3) ---
    Register(2, Access.R, Platform.SENSOR, "supply_fan_speed",
             decode=_passthrough, min_value=0, max_value=3, icon="mdi:fan"),
    Register(3, Access.R, Platform.SENSOR, "exhaust_fan_speed",
             decode=_passthrough, min_value=0, max_value=3, icon="mdi:fan"),
    # --- Temperatures (4-7) ---
    Register(4, Access.R, Platform.SENSOR, "outside_temp",
             decode=decode_temperature, unit="°C",
             device_class="temperature", state_class="measurement"),
    Register(5, Access.R, Platform.SENSOR, "exhaust_temp",
             decode=decode_temperature, unit="°C",
             device_class="temperature", state_class="measurement"),
    Register(6, Access.R, Platform.SENSOR, "supply_temp",
             decode=decode_temperature, unit="°C",
             device_class="temperature", state_class="measurement"),
    Register(7, Access.R, Platform.SENSOR, "room_temp",
             decode=decode_temperature, unit="°C",
             device_class="temperature", state_class="measurement"),
    # --- Week schedule (8) ---
    Register(8, Access.RW, Platform.SELECT, "day_of_week",
             decode=_passthrough, encode=_identity_encode,
             options=DAY_OF_WEEK_OPTIONS, icon="mdi:calendar-today"),
    # addr 9 reserved
    # --- Zone schedule end times (10-13), minutes in day, step 15 ---
    Register(10, Access.RW, Platform.NUMBER, "zone_1_end",
             decode=_passthrough, encode=_identity_encode,
             min_value=0, max_value=1395, step=15, unit="min",
             entity_category="config", enabled_by_default=False),
    Register(11, Access.RW, Platform.NUMBER, "zone_2_end",
             decode=_passthrough, encode=_identity_encode,
             min_value=30, max_value=1395, step=15, unit="min",
             entity_category="config", enabled_by_default=False),
    Register(12, Access.RW, Platform.NUMBER, "zone_3_end",
             decode=_passthrough, encode=_identity_encode,
             min_value=45, max_value=1410, step=15, unit="min",
             entity_category="config", enabled_by_default=False),
    Register(13, Access.RW, Platform.NUMBER, "zone_4_end",
             decode=_passthrough, encode=_identity_encode,
             min_value=60, max_value=1425, step=15, unit="min",
             entity_category="config", enabled_by_default=False),
    # --- Zone speeds (14-18) ---
    Register(14, Access.RW, Platform.SELECT, "zone_1_speed",
             decode=_passthrough, encode=_identity_encode,
             options=FAN_SPEED_OPTIONS, entity_category="config",
             enabled_by_default=False),
    Register(15, Access.RW, Platform.SELECT, "zone_2_speed",
             decode=_passthrough, encode=_identity_encode,
             options=FAN_SPEED_OPTIONS, entity_category="config",
             enabled_by_default=False),
    Register(16, Access.RW, Platform.SELECT, "zone_3_speed",
             decode=_passthrough, encode=_identity_encode,
             options=FAN_SPEED_OPTIONS, entity_category="config",
             enabled_by_default=False),
    Register(17, Access.RW, Platform.SELECT, "zone_4_speed",
             decode=_passthrough, encode=_identity_encode,
             options=FAN_SPEED_OPTIONS, entity_category="config",
             enabled_by_default=False),
    Register(18, Access.RW, Platform.SELECT, "zone_5_speed",
             decode=_passthrough, encode=_identity_encode,
             options=FAN_SPEED_OPTIONS, entity_category="config",
             enabled_by_default=False),
    # --- Zone target temps (19-23) ---
    Register(19, Access.RW, Platform.NUMBER, "zone_1_temp",
             decode=_passthrough, encode=_identity_encode,
             min_value=10, max_value=30, step=1, unit="°C",
             device_class="temperature", entity_category="config",
             enabled_by_default=False),
    Register(20, Access.RW, Platform.NUMBER, "zone_2_temp",
             decode=_passthrough, encode=_identity_encode,
             min_value=10, max_value=30, step=1, unit="°C",
             device_class="temperature", entity_category="config",
             enabled_by_default=False),
    Register(21, Access.RW, Platform.NUMBER, "zone_3_temp",
             decode=_passthrough, encode=_identity_encode,
             min_value=10, max_value=30, step=1, unit="°C",
             device_class="temperature", entity_category="config",
             enabled_by_default=False),
    Register(22, Access.RW, Platform.NUMBER, "zone_4_temp",
             decode=_passthrough, encode=_identity_encode,
             min_value=10, max_value=30, step=1, unit="°C",
             device_class="temperature", entity_category="config",
             enabled_by_default=False),
    Register(23, Access.RW, Platform.NUMBER, "zone_5_temp",
             decode=_passthrough, encode=_identity_encode,
             min_value=10, max_value=30, step=1, unit="°C",
             device_class="temperature", entity_category="config",
             enabled_by_default=False),
    # --- Communication settings (24-26): diagnostic, not exposed as controls ---
    Register(24, Access.R, Platform.SENSOR, "device_address",
             decode=_passthrough, entity_category="diagnostic",
             enabled_by_default=False),
    Register(25, Access.R, Platform.SENSOR, "baud_rate",
             decode=_passthrough, entity_category="diagnostic",
             enabled_by_default=False),
    Register(26, Access.R, Platform.SENSOR, "comm_params",
             decode=_passthrough, entity_category="diagnostic",
             enabled_by_default=False),
    # addr 27, 28 reserved
    # --- Extra temperature (29) ---
    Register(29, Access.R, Platform.SENSOR, "extra_temp",
             decode=decode_temperature, unit="°C",
             device_class="temperature", state_class="measurement"),
    # --- Status flags (30-35) ---
    Register(30, Access.R, Platform.BINARY_SENSOR, "gwc_status",
             decode=decode_bool, icon="mdi:earth"),
    Register(31, Access.R, Platform.BINARY_SENSOR, "bypass_status",
             decode=decode_bool, icon="mdi:valve"),
    Register(32, Access.R, Platform.BINARY_SENSOR, "humidifier_status",
             decode=decode_bool, icon="mdi:water-percent"),
    Register(33, Access.R, Platform.BINARY_SENSOR, "heater_status",
             decode=decode_bool, icon="mdi:radiator"),
    Register(34, Access.R, Platform.BINARY_SENSOR, "cooler_status",
             decode=decode_bool, icon="mdi:snowflake"),
    Register(35, Access.R, Platform.BINARY_SENSOR, "holiday_status",
             decode=decode_bool, icon="mdi:beach"),
    # --- Filter days remaining (36) ---
    Register(36, Access.R, Platform.SENSOR, "filter_life_days",
             decode=_passthrough, min_value=0, max_value=252,
             unit="d", icon="mdi:air-filter", state_class="measurement"),
    # --- Error register (37) -- raw bitmask exposed, "any_error" derived ---
    Register(37, Access.R, Platform.SENSOR, "error_code",
             decode=_passthrough, entity_category="diagnostic",
             icon="mdi:alert"),
    # --- Enable switches (38-40) ---
    Register(38, Access.RW, Platform.SWITCH, "gwc_enable",
             decode=decode_bool, encode=encode_bool, icon="mdi:earth"),
    Register(39, Access.RW, Platform.SWITCH, "bypass_enable",
             decode=decode_bool, encode=encode_bool, icon="mdi:valve"),
    Register(40, Access.RW, Platform.SWITCH, "humidifier_enable",
             decode=decode_bool, encode=encode_bool, icon="mdi:water-percent"),
    # --- Duration controls (41-45) ---
    Register(41, Access.RW, Platform.NUMBER, "heater_days",
             decode=_passthrough, encode=_identity_encode,
             min_value=0, max_value=180, step=1, unit="d",
             icon="mdi:radiator"),
    Register(42, Access.RW, Platform.NUMBER, "cooler_days",
             decode=_passthrough, encode=_identity_encode,
             min_value=0, max_value=180, step=1, unit="d",
             icon="mdi:snowflake"),
    Register(43, Access.RW, Platform.NUMBER, "holiday_days",
             decode=_passthrough, encode=_identity_encode,
             min_value=0, max_value=30, step=1, unit="d",
             icon="mdi:beach"),
    Register(44, Access.RW, Platform.NUMBER, "fireplace_seconds",
             decode=_passthrough, encode=_identity_encode,
             min_value=0, max_value=180, step=1, unit="s",
             icon="mdi:fireplace"),
    Register(45, Access.RW, Platform.NUMBER, "party_minutes",
             decode=_passthrough, encode=_identity_encode,
             min_value=0, max_value=720, step=1, unit="min",
             icon="mdi:party-popper"),
    # --- Digital inputs (46-49) ---
    Register(46, Access.R, Platform.BINARY_SENSOR, "di_speed_1",
             decode=decode_bool, icon="mdi:numeric-1-circle"),
    Register(47, Access.R, Platform.BINARY_SENSOR, "di_speed_3",
             decode=decode_bool, icon="mdi:numeric-3-circle"),
    Register(48, Access.R, Platform.BINARY_SENSOR, "di_hood",
             decode=decode_bool, icon="mdi:stove"),
    Register(49, Access.R, Platform.BINARY_SENSOR, "di_fire",
             decode=decode_bool, device_class="safety", icon="mdi:fire-alert"),
    # --- Controller clock: date (50) and time (51) as separate entities ---
    Register(50, Access.RW, Platform.DATE, "device_date",
             decode=decode_date, encode=encode_date,
             entity_category="diagnostic", icon="mdi:calendar"),
    Register(51, Access.RW, Platform.TIME, "device_time",
             decode=decode_time, encode=encode_time,
             entity_category="diagnostic", icon="mdi:clock-outline"),
    # --- Speed set-points (52-54): airflow m³/h ---
    Register(52, Access.RW, Platform.NUMBER, "speed_1_airflow",
             decode=_passthrough, encode=_identity_encode,
             min_value=10, max_value=1600, step=10, unit="m³/h",
             icon="mdi:numeric-1-circle"),
    Register(53, Access.RW, Platform.NUMBER, "speed_2_airflow",
             decode=_passthrough, encode=_identity_encode,
             min_value=10, max_value=1600, step=10, unit="m³/h",
             icon="mdi:numeric-2-circle"),
    Register(54, Access.RW, Platform.NUMBER, "speed_3_airflow",
             decode=_passthrough, encode=_identity_encode,
             min_value=10, max_value=1600, step=10, unit="m³/h",
             icon="mdi:numeric-3-circle"),
    # --- Humidity sensors (55-57), raw = 10 × %RH ---
    Register(55, Access.R, Platform.SENSOR, "humidity_room",
             decode=decode_humidity, min_value=0, max_value=100, unit="%",
             device_class="humidity", state_class="measurement"),
    Register(56, Access.R, Platform.SENSOR, "humidity_bathroom_1",
             decode=decode_humidity, min_value=0, max_value=100, unit="%",
             device_class="humidity", state_class="measurement"),
    Register(57, Access.R, Platform.SENSOR, "humidity_bathroom_2",
             decode=decode_humidity, min_value=0, max_value=100, unit="%",
             device_class="humidity", state_class="measurement"),
    # --- CO2 sensors (58-61) ---
    Register(58, Access.R, Platform.SENSOR, "co2_day_ppm",
             decode=_passthrough, min_value=0, max_value=9999, unit="ppm",
             device_class="carbon_dioxide", state_class="measurement"),
    Register(59, Access.R, Platform.SENSOR, "co2_night_ppm",
             decode=_passthrough, min_value=0, max_value=9999, unit="ppm",
             device_class="carbon_dioxide", state_class="measurement"),
    Register(60, Access.R, Platform.SENSOR, "co2_day_humidity",
             decode=decode_humidity, min_value=0, max_value=100, unit="%",
             device_class="humidity", state_class="measurement"),
    Register(61, Access.R, Platform.SENSOR, "co2_night_humidity",
             decode=decode_humidity, min_value=0, max_value=100, unit="%",
             device_class="humidity", state_class="measurement"),
    # --- Zone damper (62) ---
    Register(62, Access.RW, Platform.SWITCH, "zone_damper_enable",
             decode=decode_bool, encode=encode_bool, icon="mdi:valve"),
    # --- Status (63-64) ---
    Register(63, Access.R, Platform.BINARY_SENSOR, "antifreeze_status",
             decode=decode_bool, icon="mdi:snowflake-alert"),
    Register(64, Access.R, Platform.BINARY_SENSOR, "primary_heater_status",
             decode=decode_bool, icon="mdi:radiator"),
    # --- Extra temperature sensors (65-69) ---
    Register(65, Access.R, Platform.SENSOR, "room_temp_sensor",
             decode=decode_temperature, unit="°C",
             device_class="temperature", state_class="measurement"),
    Register(66, Access.R, Platform.SENSOR, "bathroom_1_temp",
             decode=decode_temperature, unit="°C",
             device_class="temperature", state_class="measurement"),
    Register(67, Access.R, Platform.SENSOR, "bathroom_2_temp",
             decode=decode_temperature, unit="°C",
             device_class="temperature", state_class="measurement"),
    Register(68, Access.R, Platform.SENSOR, "co2_day_temp",
             decode=decode_temperature, unit="°C",
             device_class="temperature", state_class="measurement"),
    Register(69, Access.R, Platform.SENSOR, "co2_night_temp",
             decode=decode_temperature, unit="°C",
             device_class="temperature", state_class="measurement"),
    # --- Zone damper status (70) ---
    Register(70, Access.R, Platform.BINARY_SENSOR, "zone_damper_status",
             decode=decode_bool, icon="mdi:valve"),
    # --- Service menu states bitmask (71) ---
    Register(71, Access.R, Platform.SENSOR, "service_menu_states",
             decode=_passthrough, entity_category="diagnostic",
             enabled_by_default=False),
    # --- Manual overrides (72-73) ---
    Register(72, Access.RW, Platform.SELECT, "manual_fan_speed",
             decode=_passthrough, encode=_identity_encode,
             options=FAN_SPEED_OPTIONS, icon="mdi:fan"),
    Register(73, Access.RW, Platform.NUMBER, "manual_target_temp",
             decode=_passthrough, encode=_identity_encode,
             min_value=10, max_value=30, step=1, unit="°C",
             device_class="temperature", icon="mdi:thermostat"),
    # --- Firmware version (74) ---
    Register(74, Access.R, Platform.SENSOR, "firmware_version",
             decode=_passthrough, entity_category="diagnostic",
             icon="mdi:chip"),
)


_HYUNDAI_FAN_SPEED_DECODE = value_map_decoder(HYUNDAI_FAN_SPEED_VALUES)
_HYUNDAI_FAN_SPEED_ENCODE = value_map_encoder(HYUNDAI_FAN_SPEED_VALUES)


# Hyundai HRS-PRO "Tabela MODBUS" (manual page 23), parameters 00-22 mapped to
# holding registers 0-22 on the main control board.
#
# Parameters 00 and 01 are documented as "Useless" over Modbus (they are
# panel-only settings: auto-restart and electric-heater presence) and are
# therefore not exposed. Registers 18 and 20 are bitmasks — the raw word is
# kept as a diagnostic sensor and each documented bit gets its own binary
# sensor sharing the same address.
HYUNDAI_HRS_PRO_REGISTERS: tuple[Register, ...] = (
    # --- Bypass thresholds (2-3) ---
    # Bypass opens while X < T_outside < X + Y.
    Register(2, Access.RW, Platform.NUMBER, "bypass_open_temp",
             decode=_passthrough, encode=_identity_encode,
             min_value=5, max_value=30, step=1, unit="°C",
             device_class="temperature", entity_category="config",
             icon="mdi:valve"),
    Register(3, Access.RW, Platform.NUMBER, "bypass_open_range",
             decode=_passthrough, encode=_identity_encode,
             min_value=2, max_value=15, step=1, unit="°C",
             entity_category="config", icon="mdi:valve"),
    # --- Defrost settings (4-6) ---
    Register(4, Access.RW, Platform.NUMBER, "defrost_interval",
             decode=_passthrough, encode=_identity_encode,
             min_value=15, max_value=99, step=1, unit="min",
             entity_category="config", icon="mdi:snowflake-melt"),
    Register(5, Access.RW, Platform.NUMBER, "defrost_start_temp",
             decode=decode_signed, encode=encode_signed,
             min_value=-9, max_value=5, step=1, unit="°C",
             device_class="temperature", entity_category="config",
             icon="mdi:snowflake-alert"),
    Register(6, Access.RW, Platform.NUMBER, "defrost_duration",
             decode=_passthrough, encode=_identity_encode,
             min_value=2, max_value=20, step=1, unit="min",
             entity_category="config", icon="mdi:snowflake-melt"),
    # --- CO2 set-point (7): raw 0x28-0xC8 ⇒ 392-1960 ppm ---
    Register(7, Access.RW, Platform.NUMBER, "co2_setpoint",
             decode=decode_co2_ppm, encode=encode_co2_ppm,
             min_value=392, max_value=1960, step=10, unit="ppm",
             device_class="carbon_dioxide", entity_category="config",
             icon="mdi:molecule-co2"),
    # --- ModBus / ERV address (8): read-only, writing it would drop comms ---
    Register(8, Access.R, Platform.SENSOR, "modbus_address",
             decode=_passthrough, entity_category="diagnostic",
             enabled_by_default=False),
    # --- Unit on/off (9) ---
    Register(9, Access.RW, Platform.SWITCH, "power",
             decode=decode_bool, encode=encode_bool, icon="mdi:power"),
    # --- Fan speeds (10-11): non-consecutive raw values ---
    Register(10, Access.RW, Platform.SELECT, "supply_fan_speed",
             decode=_HYUNDAI_FAN_SPEED_DECODE, encode=_HYUNDAI_FAN_SPEED_ENCODE,
             options=HYUNDAI_FAN_SPEED_OPTIONS, icon="mdi:fan-chevron-up"),
    Register(11, Access.RW, Platform.SELECT, "exhaust_fan_speed",
             decode=_HYUNDAI_FAN_SPEED_DECODE, encode=_HYUNDAI_FAN_SPEED_ENCODE,
             options=HYUNDAI_FAN_SPEED_OPTIONS, icon="mdi:fan-chevron-down"),
    # --- Temperatures (12-15): whole signed °C ---
    Register(12, Access.R, Platform.SENSOR, "room_temp",
             decode=decode_temperature_whole, unit="°C",
             device_class="temperature", state_class="measurement"),
    Register(13, Access.R, Platform.SENSOR, "outside_temp",
             decode=decode_temperature_whole, unit="°C",
             device_class="temperature", state_class="measurement"),
    Register(14, Access.R, Platform.SENSOR, "exhaust_temp",
             decode=decode_temperature_whole, unit="°C",
             device_class="temperature", state_class="measurement"),
    Register(15, Access.R, Platform.SENSOR, "defrost_temp",
             decode=decode_temperature_whole, unit="°C",
             device_class="temperature", state_class="measurement"),
    # --- External demand inputs (16-17) ---
    Register(16, Access.R, Platform.BINARY_SENSOR, "external_on_off",
             decode=decode_bool, icon="mdi:toggle-switch-outline"),
    Register(17, Access.R, Platform.BINARY_SENSOR, "co2_demand",
             decode=decode_bool, icon="mdi:molecule-co2"),
    # --- Status bitmask (18) + its documented bits ---
    Register(18, Access.R, Platform.SENSOR, "status_flags",
             decode=_passthrough, entity_category="diagnostic",
             enabled_by_default=False),
    Register(18, Access.R, Platform.BINARY_SENSOR, "fire_alarm",
             decode=bit_decoder(0), device_class="safety",
             icon="mdi:fire-alert"),
    Register(18, Access.R, Platform.BINARY_SENSOR, "bypass_status",
             decode=bit_decoder(1), icon="mdi:valve-open"),
    Register(18, Access.R, Platform.BINARY_SENSOR, "bypass_closed",
             decode=bit_decoder(2), icon="mdi:valve-closed"),
    Register(18, Access.R, Platform.BINARY_SENSOR, "defrosting",
             decode=bit_decoder(3), icon="mdi:snowflake-melt"),
    # --- Electrical heater stage (19) ---
    Register(19, Access.R, Platform.SENSOR, "heater_stage",
             decode=_passthrough, state_class="measurement",
             icon="mdi:radiator"),
    # --- Error bitmask (20) + its documented bits ---
    Register(20, Access.R, Platform.SENSOR, "error_code",
             decode=_passthrough, entity_category="diagnostic",
             icon="mdi:alert"),
    Register(20, Access.R, Platform.BINARY_SENSOR, "error_outside_temp",
             decode=bit_decoder(2), device_class="problem",
             entity_category="diagnostic", icon="mdi:thermometer-alert"),
    Register(20, Access.R, Platform.BINARY_SENSOR, "error_defrost_temp",
             decode=bit_decoder(3), device_class="problem",
             entity_category="diagnostic", icon="mdi:thermometer-alert"),
    Register(20, Access.R, Platform.BINARY_SENSOR, "error_room_temp",
             decode=bit_decoder(4), device_class="problem",
             entity_category="diagnostic", icon="mdi:thermometer-alert"),
    Register(20, Access.R, Platform.BINARY_SENSOR, "error_eeprom",
             decode=bit_decoder(5), device_class="problem",
             entity_category="diagnostic", icon="mdi:memory"),
    # --- Model configuration (21-22): read-only, ranges undocumented ---
    Register(21, Access.R, Platform.SENSOR, "erv_model",
             decode=_passthrough, entity_category="diagnostic",
             enabled_by_default=False),
    Register(22, Access.R, Platform.SENSOR, "defrost_model",
             decode=_passthrough, entity_category="diagnostic",
             enabled_by_default=False),
)


def index_by_key(regs: tuple[Register, ...]) -> dict[str, Register]:
    return {r.key: r for r in regs}


def index_by_address(regs: tuple[Register, ...]) -> dict[int, Register]:
    """Map address -> register.

    Several registers may share an address (a bitmask word plus one entry per
    bit). The first entry for an address wins, so list the whole-word register
    before its bit registers.
    """
    out: dict[int, Register] = {}
    for r in regs:
        out.setdefault(r.address, r)
    return out


# pymodbus limit per request is 125; keep margin. Model-agnostic.
MAX_CHUNK_SIZE: int = 60
