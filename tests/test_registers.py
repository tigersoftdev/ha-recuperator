"""Unit tests for register encoding/decoding and the register maps.

Loads ``registers.py`` / ``models.py`` directly via importlib so the tests do
not require Home Assistant to be installed (the package ``__init__.py`` imports
``homeassistant``).
"""

from __future__ import annotations

import importlib.util
import sys
import types
from datetime import date, datetime, time
from pathlib import Path

import pytest

_PKG_DIR = Path(__file__).resolve().parents[1] / "custom_components" / "recuperator"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


# Stub the package so the relative imports ("from .const import ...") resolve.
_pkg = types.ModuleType("custom_components.recuperator")
_pkg.__path__ = [str(_PKG_DIR)]
sys.modules.setdefault("custom_components", types.ModuleType("custom_components"))
sys.modules["custom_components"].__path__ = [str(_PKG_DIR.parent)]
sys.modules["custom_components.recuperator"] = _pkg

_load("custom_components.recuperator.const", _PKG_DIR / "const.py")
registers_mod = _load("custom_components.recuperator.registers", _PKG_DIR / "registers.py")
models_mod = _load("custom_components.recuperator.models", _PKG_DIR / "models.py")

WANAS_REGISTERS = registers_mod.WANAS_ST340_REGISTERS
HYUNDAI_REGISTERS = registers_mod.HYUNDAI_HRS_PRO_REGISTERS
index_by_address = registers_mod.index_by_address
index_by_key = registers_mod.index_by_key

WANAS_BY_KEY = index_by_key(WANAS_REGISTERS)
WANAS_BY_ADDRESS = index_by_address(WANAS_REGISTERS)
HYUNDAI_BY_KEY = index_by_key(HYUNDAI_REGISTERS)
HYUNDAI_BY_ADDRESS = index_by_address(HYUNDAI_REGISTERS)

bit_decoder = registers_mod.bit_decoder
compute_heat_recovery_efficiency = registers_mod.compute_heat_recovery_efficiency
decode_co2_ppm = registers_mod.decode_co2_ppm
decode_date = registers_mod.decode_date
decode_humidity = registers_mod.decode_humidity
decode_signed = registers_mod.decode_signed
decode_temperature = registers_mod.decode_temperature
decode_temperature_whole = registers_mod.decode_temperature_whole
decode_time = registers_mod.decode_time
encode_co2_ppm = registers_mod.encode_co2_ppm
encode_date = registers_mod.encode_date
encode_datetime_pair = registers_mod.encode_datetime_pair
encode_signed = registers_mod.encode_signed
encode_temperature = registers_mod.encode_temperature
encode_time = registers_mod.encode_time
value_map_decoder = registers_mod.value_map_decoder
value_map_encoder = registers_mod.value_map_encoder

HYUNDAI_FAN_SPEED_OPTIONS = registers_mod.HYUNDAI_FAN_SPEED_OPTIONS
HYUNDAI_FAN_SPEED_VALUES = registers_mod.HYUNDAI_FAN_SPEED_VALUES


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
            assert WANAS_BY_KEY[key].decode is decode_humidity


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
    def test_matches_individual_encoders(self):
        dt = datetime(2026, 4, 13, 14, 30)
        date_raw, time_raw = encode_datetime_pair(dt)
        assert date_raw == encode_date(dt.date())
        assert time_raw == encode_time(dt.time())

    def test_roundtrip(self):
        dt = datetime(2026, 4, 13, 14, 30)
        date_raw, time_raw = encode_datetime_pair(dt)
        assert decode_date(date_raw) == dt.date()
        assert decode_time(time_raw) == dt.time()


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


class TestSignedCodec:
    def test_positive(self):
        assert decode_signed(21) == 21

    def test_negative(self):
        assert decode_signed(65535) == -1
        assert decode_signed(65527) == -9

    def test_roundtrip(self):
        for v in (-9, -1, 0, 5, 30, 99):
            assert decode_signed(encode_signed(v)) == v


class TestBitDecoder:
    def test_extracts_documented_bits(self):
        # Hyundai register 18: B0 fire alarm, B1 bypass on, B2 bypass off,
        # B3 defrosting.  raw 0b1010 → bypass on + defrosting.
        raw = 0b1010
        assert bit_decoder(0)(raw) is False
        assert bit_decoder(1)(raw) is True
        assert bit_decoder(2)(raw) is False
        assert bit_decoder(3)(raw) is True

    def test_zero_clears_everything(self):
        assert all(bit_decoder(b)(0) is False for b in range(16))


class TestValueMap:
    def test_roundtrip_every_option(self):
        decode = value_map_decoder(HYUNDAI_FAN_SPEED_VALUES)
        encode = value_map_encoder(HYUNDAI_FAN_SPEED_VALUES)
        for index, raw in enumerate(HYUNDAI_FAN_SPEED_VALUES):
            assert decode(raw) == index
            assert encode(index) == raw

    def test_undocumented_raw_decodes_to_none(self):
        decode = value_map_decoder(HYUNDAI_FAN_SPEED_VALUES)
        # 1, 4, 6, 7 are gaps in the documented mapping
        for raw in (1, 4, 6, 7, 15, 65535):
            assert decode(raw) is None

    def test_out_of_range_index_raises(self):
        encode = value_map_encoder(HYUNDAI_FAN_SPEED_VALUES)
        with pytest.raises(ValueError):
            encode(len(HYUNDAI_FAN_SPEED_VALUES))
        with pytest.raises(ValueError):
            encode(-1)

    def test_options_and_values_line_up(self):
        assert len(HYUNDAI_FAN_SPEED_OPTIONS) == len(HYUNDAI_FAN_SPEED_VALUES)


class TestHyundaiTemperature:
    def test_whole_degrees(self):
        assert decode_temperature_whole(21) == 21

    def test_negative(self):
        assert decode_temperature_whole(65535) == -1
        assert decode_temperature_whole(65527) == -9

    def test_implausible_returns_none(self):
        assert decode_temperature_whole(100) is None       # above +99 °C
        assert decode_temperature_whole(65535 - 50) is None  # below −50 °C
        assert decode_temperature_whole(63066) is None     # garbage word


class TestHyundaiCo2:
    def test_documented_default(self):
        # manual: default 0x66 ⇒ ~1000 ppm
        assert decode_co2_ppm(0x66) == 1000

    def test_documented_range_endpoints(self):
        assert decode_co2_ppm(0x28) == 392
        assert decode_co2_ppm(0xC8) == 1960

    def test_out_of_range_returns_none(self):
        assert decode_co2_ppm(0x27) is None
        assert decode_co2_ppm(0xC9) is None

    def test_encode_roundtrip(self):
        for ppm in (392, 600, 1000, 1500, 1960):
            assert decode_co2_ppm(encode_co2_ppm(ppm)) == pytest.approx(ppm, abs=5)

    def test_encode_clamps_to_device_range(self):
        assert encode_co2_ppm(0) == 0x28
        assert encode_co2_ppm(9999) == 0xC8


class TestWanasRegisterMap:
    def test_no_duplicate_addresses(self):
        addresses = [r.address for r in WANAS_REGISTERS]
        assert len(addresses) == len(set(addresses))

    def test_no_duplicate_keys(self):
        keys = [r.key for r in WANAS_REGISTERS]
        assert len(keys) == len(set(keys))

    def test_addresses_in_valid_range(self):
        assert all(0 <= r.address <= 74 for r in WANAS_REGISTERS)

    def test_lookup_dicts(self):
        assert WANAS_BY_KEY["supply_airflow"].address == 0
        assert WANAS_BY_ADDRESS[0].key == "supply_airflow"

    def test_rw_registers_have_encoder(self):
        for r in WANAS_REGISTERS:
            if r.access == "rw":
                assert r.encode is not None, f"{r.key} is RW but has no encoder"


class TestHyundaiRegisterMap:
    """Mirrors the "HRS-PRO Tabela MODBUS" table on page 23 of the manual."""

    def test_no_duplicate_keys(self):
        keys = [r.key for r in HYUNDAI_REGISTERS]
        assert len(keys) == len(set(keys))

    def test_addresses_in_documented_range(self):
        # Parameters 00-22; 00 and 01 are documented as "Useless" over Modbus.
        assert all(2 <= r.address <= 22 for r in HYUNDAI_REGISTERS)

    def test_useless_parameters_not_exposed(self):
        assert 0 not in HYUNDAI_BY_ADDRESS
        assert 1 not in HYUNDAI_BY_ADDRESS

    def test_documented_addresses_present(self):
        assert set(HYUNDAI_BY_ADDRESS) == set(range(2, 23))

    def test_rw_registers_have_encoder(self):
        for r in HYUNDAI_REGISTERS:
            if r.access == "rw":
                assert r.encode is not None, f"{r.key} is RW but has no encoder"

    def test_writable_set_matches_manual(self):
        # Only the parameters with a documented Range/Default are settable;
        # the Modbus address (08) is deliberately left read-only.
        writable = {r.address for r in HYUNDAI_REGISTERS if r.access == "rw"}
        assert writable == {2, 3, 4, 5, 6, 7, 9, 10, 11}

    def test_bitmask_registers_share_their_address(self):
        for address, expected_word_key in ((18, "status_flags"), (20, "error_code")):
            sharing = [r for r in HYUNDAI_REGISTERS if r.address == address]
            assert len(sharing) > 1
            # index_by_address keeps the whole-word register, not a bit
            assert HYUNDAI_BY_ADDRESS[address].key == expected_word_key

    def test_status_bits_decode(self):
        # raw 0b0101 → fire alarm + bypass off
        raw = 0b0101
        assert HYUNDAI_BY_KEY["fire_alarm"].decode(raw) is True
        assert HYUNDAI_BY_KEY["bypass_status"].decode(raw) is False
        assert HYUNDAI_BY_KEY["bypass_closed"].decode(raw) is True
        assert HYUNDAI_BY_KEY["defrosting"].decode(raw) is False

    def test_error_bits_decode(self):
        # B2 OA, B3 Fr, B4 RA, B5 EEPROM → raw 0b100100 = OA + EEPROM
        raw = 0b100100
        assert HYUNDAI_BY_KEY["error_outside_temp"].decode(raw) is True
        assert HYUNDAI_BY_KEY["error_defrost_temp"].decode(raw) is False
        assert HYUNDAI_BY_KEY["error_room_temp"].decode(raw) is False
        assert HYUNDAI_BY_KEY["error_eeprom"].decode(raw) is True

    def test_fan_speed_selects_use_the_value_map(self):
        for key in ("supply_fan_speed", "exhaust_fan_speed"):
            reg = HYUNDAI_BY_KEY[key]
            assert reg.options == HYUNDAI_FAN_SPEED_OPTIONS
            # documented: raw 5 is "speed 3", i.e. option index 3
            assert reg.decode(5) == 3
            assert reg.encode(3) == 5

    def test_defrost_start_temp_supports_negative_setpoints(self):
        reg = HYUNDAI_BY_KEY["defrost_start_temp"]
        assert (reg.min_value, reg.max_value) == (-9, 5)
        assert reg.decode(reg.encode(-9)) == -9


class TestDeviceModels:
    def test_both_manufacturers_registered(self):
        assert set(models_mod.MANUFACTURERS) == {"Wanas", "Hyundai"}

    def test_hyundai_models_from_manual_page_1(self):
        assert [m.model for m in models_mod.HYUNDAI_MODELS] == [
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

    def test_hyundai_max_airflow_matches_model_name(self):
        for m in models_mod.HYUNDAI_MODELS:
            assert m.model == f"HRS-PRO{m.max_airflow}"

    def test_hyundai_block_size(self):
        # parameters 00-22 ⇒ 23 registers read per poll
        for m in models_mod.HYUNDAI_MODELS:
            assert m.total_registers == 23
            assert m.registers is HYUNDAI_REGISTERS

    def test_get_model_lookup(self):
        m = models_mod.get_model("Hyundai", "HRS-PRO650")
        assert m is not None and m.max_airflow == 650
        assert models_mod.get_model("Hyundai", "HRS-PRO999") is None

    def test_model_names(self):
        assert "HRS-PRO150" in models_mod.model_names("Hyundai")
        assert "COMBO 630 XF" in models_mod.model_names("Wanas")
        assert models_mod.model_names("Nope") == []
