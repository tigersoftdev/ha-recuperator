"""Unit tests for register encoding/decoding.

Loads ``registers.py`` directly via importlib so the test does not require
Home Assistant to be installed (the package ``__init__.py`` imports
``homeassistant``).
"""

from __future__ import annotations

import importlib.util
import sys
from datetime import date, datetime, time
from pathlib import Path

import pytest

# Load const.py first (registers.py imports from it via ``from .const import ...``).
_PKG_DIR = Path(__file__).resolve().parents[1] / "custom_components" / "recuperator"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


_const = _load("_recuperator_const", _PKG_DIR / "const.py")
sys.modules["custom_components.recuperator.const"] = _const

# Stub the package so the relative import "from .const" resolves.
import types

_pkg = types.ModuleType("custom_components.recuperator")
_pkg.__path__ = [str(_PKG_DIR)]
sys.modules.setdefault("custom_components", types.ModuleType("custom_components"))
sys.modules["custom_components"].__path__ = [str(_PKG_DIR.parent)]
sys.modules["custom_components.recuperator"] = _pkg
sys.modules["custom_components.recuperator.const"] = _const

registers_mod = _load("custom_components.recuperator.registers", _PKG_DIR / "registers.py")

REGISTERS = registers_mod.REGISTERS
REGISTERS_BY_ADDRESS = registers_mod.REGISTERS_BY_ADDRESS
REGISTERS_BY_KEY = registers_mod.REGISTERS_BY_KEY
compute_heat_recovery_efficiency = registers_mod.compute_heat_recovery_efficiency
decode_date = registers_mod.decode_date
decode_datetime_pair = registers_mod.decode_datetime_pair
decode_humidity = registers_mod.decode_humidity
decode_temperature = registers_mod.decode_temperature
decode_time = registers_mod.decode_time
encode_date = registers_mod.encode_date
encode_datetime_pair = registers_mod.encode_datetime_pair
encode_temperature = registers_mod.encode_temperature
encode_time = registers_mod.encode_time


class TestTemperature:
    def test_zero(self):
        assert decode_temperature(0) == 0.0

    def test_positive(self):
        assert decode_temperature(215) == 21.5

    def test_negative_boundary(self):
        assert decode_temperature(65535) == -0.1

    def test_negative_five(self):
        assert decode_temperature(65486) == pytest.approx(-5.0, abs=0.01)

    def test_sensor_error_returns_none(self):
        assert decode_temperature(63066) is None

    def test_encode_decode_roundtrip_positive(self):
        for t in (0.0, 0.1, 21.5, 30.0, 300.5):
            assert decode_temperature(encode_temperature(t)) == pytest.approx(t, abs=0.05)

    def test_encode_decode_roundtrip_negative(self):
        for t in (-0.1, -5.0, -20.3):
            assert decode_temperature(encode_temperature(t)) == pytest.approx(t, abs=0.05)


class TestHumidity:
    def test_zero(self):
        assert decode_humidity(0) == 0.0

    def test_typical(self):
        assert decode_humidity(455) == 45.5

    def test_full_scale(self):
        assert decode_humidity(1000) == 100.0

    def test_disconnected_sensor_returns_none(self):
        # real-hardware report: raw=63982 on unused CO2-zone humidity inputs
        assert decode_humidity(63982) is None

    def test_above_full_scale_returns_none(self):
        assert decode_humidity(1001) is None
        assert decode_humidity(65535) is None

    def test_humidity_registers_use_decoder(self):
        for key in (
            "humidity_room",
            "humidity_bathroom_1",
            "humidity_bathroom_2",
            "co2_day_humidity",
            "co2_night_humidity",
        ):
            assert REGISTERS_BY_KEY[key].decode is decode_humidity


class TestDate:
    def test_encode_example_from_pdf(self):
        # PDF example: 31.01.2022 -> 63638
        assert encode_date(date(2022, 1, 31)) == 63638

    def test_decode_example_from_pdf(self):
        assert decode_date(63638) == date(2022, 1, 31)

    def test_roundtrip(self):
        for d in (date(2000, 1, 1), date(2026, 4, 13), date(2099, 12, 31)):
            assert decode_date(encode_date(d)) == d

    def test_invalid_returns_none(self):
        assert decode_date(0) is None  # day=0, month=0


class TestTime:
    def test_encode_example_from_pdf(self):
        # PDF example: 01:30 -> 158
        assert encode_time(time(1, 30)) == 158

    def test_decode_example_from_pdf(self):
        assert decode_time(158) == time(1, 30)

    def test_roundtrip(self):
        for t in (time(0, 0), time(12, 55), time(23, 59)):
            assert decode_time(encode_time(t)) == t


class TestDateTimePair:
    def test_roundtrip(self):
        dt = datetime(2026, 4, 13, 14, 30)
        date_raw, time_raw = encode_datetime_pair(dt)
        assert decode_datetime_pair(date_raw, time_raw) == dt

    def test_invalid_date_returns_none(self):
        assert decode_datetime_pair(0, 158) is None


class TestHeatRecoveryEfficiency:
    def test_typical_winter(self):
        # outside -5, supply 18, return 22 → (18 − (−5)) / (22 − (−5)) = 23/27
        assert compute_heat_recovery_efficiency(-5.0, 18.0, 22.0, False) == 85.2

    def test_perfect_recovery(self):
        assert compute_heat_recovery_efficiency(0.0, 22.0, 22.0, False) == 100.0

    def test_no_recovery(self):
        assert compute_heat_recovery_efficiency(0.0, 0.0, 22.0, False) == 0.0

    def test_bypass_open_returns_none(self):
        assert compute_heat_recovery_efficiency(-5.0, 18.0, 22.0, True) is None

    def test_missing_sensor_returns_none(self):
        assert compute_heat_recovery_efficiency(None, 18.0, 22.0, False) is None
        assert compute_heat_recovery_efficiency(-5.0, None, 22.0, False) is None
        assert compute_heat_recovery_efficiency(-5.0, 18.0, None, False) is None

    def test_small_delta_returns_none(self):
        # |22 − 20| = 2 °C < 5 °C threshold
        assert compute_heat_recovery_efficiency(20.0, 21.0, 22.0, False) is None

    def test_result_clamped_to_0_100(self):
        # Crazy supply value → would compute >100%, clamp to 100
        assert compute_heat_recovery_efficiency(-5.0, 40.0, 22.0, False) == 100.0
        # Negative "recovery" (e.g. fans off, heat loss) → clamp to 0
        assert compute_heat_recovery_efficiency(-5.0, -10.0, 22.0, False) == 0.0


class TestRegisterMap:
    def test_no_duplicate_addresses(self):
        addresses = [r.address for r in REGISTERS]
        assert len(addresses) == len(set(addresses))

    def test_no_duplicate_keys(self):
        keys = [r.key for r in REGISTERS]
        assert len(keys) == len(set(keys))

    def test_addresses_in_valid_range(self):
        assert all(0 <= r.address <= 74 for r in REGISTERS)

    def test_lookup_dicts(self):
        assert REGISTERS_BY_KEY["supply_airflow"].address == 0
        assert REGISTERS_BY_ADDRESS[0].key == "supply_airflow"

    def test_rw_registers_have_encoder(self):
        for r in REGISTERS:
            if r.access == "rw" and r.platform != "datetime":
                assert r.encode is not None, f"{r.key} is RW but has no encoder"
