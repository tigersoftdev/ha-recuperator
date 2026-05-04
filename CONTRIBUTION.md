# Contributing — adding new devices and translations

This document is a hands-on guide for two of the most common contributions to
this integration:

1. [Adding a new device model from a new manufacturer](#adding-a-new-device-model)
2. [Adding translations for a new language](#adding-a-new-language)

Both flows are designed to require **no changes** to the `coordinator.py`
or any of the entity platform files (`sensor.py`, `binary_sensor.py`,
`switch.py`, `number.py`, `select.py`, `date.py`, `time.py`).

---

## Architecture refresher

```
custom_components/recuperator/
├── const.py          ─ domain-wide constants (manufacturer names, languages…)
├── registers.py      ─ generic Register dataclass + decode/encode helpers
│                       + every manufacturer's register tuple
├── models.py         ─ DeviceModel dataclass + MANUFACTURERS catalogue
├── coordinator.py    ─ resolves DeviceModel → exposes per-instance register map
├── entity.py         ─ shared base class for all entities
├── {sensor,binary_sensor,switch,number,select,date,time}.py
│                     ─ platform files; each iterates coordinator.registers
├── config_flow.py    ─ wizard (Connection → Manufacturer → Model)
└── translations/
    ├── en.json
    └── pl.json
```

The two pieces a new device hooks into are **`registers.py`** (its register
tuple) and **`models.py`** (the `DeviceModel` entry). Everything else picks
the right registers up automatically through the coordinator.

---

## Adding a new device model

Below is a worked example for a hypothetical `Acme Pure 500` recuperator
exposing a Modbus TCP interface. Replace the names and addresses with the
real values from the controller's documentation.

### 1. Gather the Modbus documentation

You need the manufacturer's register map: address, access mode (R / RW),
data type, scaling factor, valid range. Most controllers publish a PDF or
spreadsheet.

For each register decide:

| Field          | Meaning                                            |
|----------------|----------------------------------------------------|
| `address`      | Modbus holding-register address (0-based)          |
| `access`       | `Access.R` or `Access.RW`                          |
| `platform`     | Which HA platform — `SENSOR`, `NUMBER`, `SWITCH`…  |
| `key`          | Stable snake_case identifier; used as translation key and unique-id suffix |
| `decode`       | Function `int → value` (helpers below)             |
| `encode`       | Function `value → int` for writable registers      |
| `min_value` / `max_value` / `step` | for `NUMBER` controls          |
| `unit`         | e.g. `°C`, `m³/h`, `%`, `ppm`                      |
| `device_class` | HA device class string                             |
| `state_class`  | HA state class string                              |
| `options`      | Tuple of strings, for `SELECT`                     |

### 2. Reuse or add encode/decode helpers

`registers.py` already provides:

- `_passthrough` / `_identity_encode` — plain integer registers
- `decode_temperature` / `encode_temperature` — `raw × 0.1` °C with a
  sentinel for sensor errors
- `decode_humidity` — `raw × 0.1` %RH with a >100 % bad-sensor guard
- `decode_bool` / `encode_bool`
- `decode_date` / `encode_date` / `decode_time` / `encode_time` — bit-packed
  date/time registers (Wanas convention)

If your device uses a different scaling, add a new pair of functions next
to the existing ones:

```python
def decode_pressure(raw: int) -> float | None:
    """raw × 0.01 bar; 0xFFFF means sensor disconnected."""
    if raw == 0xFFFF:
        return None
    return round(raw * 0.01, 2)


def encode_pressure(value: float) -> int:
    return int(round(value * 100)) & 0xFFFF
```

Keep helpers pure — no I/O, no logging — they are also called from unit
tests.

### 3. Build the register tuple

Add a new constant in `registers.py`:

```python
ACME_PURE_500_REGISTERS: tuple[Register, ...] = (
    Register(0, Access.R, Platform.SENSOR, "supply_temp",
             decode=decode_temperature, unit="°C",
             device_class="temperature", state_class="measurement"),
    Register(1, Access.R, Platform.SENSOR, "exhaust_temp",
             decode=decode_temperature, unit="°C",
             device_class="temperature", state_class="measurement"),
    Register(10, Access.RW, Platform.SWITCH, "bypass_enable",
             decode=decode_bool, encode=encode_bool, icon="mdi:valve"),
    Register(20, Access.RW, Platform.NUMBER, "speed_1_airflow",
             decode=_passthrough, encode=_identity_encode,
             min_value=10, max_value=500, step=10, unit="m³/h",
             icon="mdi:numeric-1-circle"),
    Register(30, Access.RW, Platform.SELECT, "manual_fan_speed",
             decode=_passthrough, encode=_identity_encode,
             options=FAN_SPEED_OPTIONS, icon="mdi:fan"),
    # … one Register(...) per documented address
)
```

Tips:

- Group registers by feature with comment headers — easier review.
- Reuse the predefined options tuples (`FAN_SPEED_OPTIONS`,
  `DAY_OF_WEEK_OPTIONS`, …) when the semantics match.
- For airflow set-points (keys like `speed_*_airflow`), `number.py` will
  automatically clamp `max_value` to `DeviceModel.max_airflow` — no need to
  hard-code per-model maxima in the register tuple.
- `enabled_by_default=False` for advanced/diagnostic registers keeps the UI
  uncluttered while still letting users enable them.

### 4. Add the manufacturer constant

In `const.py`:

```python
MANUFACTURER_ACME: Final = "Acme"
```

(Existing example: `MANUFACTURER_WANAS = "Wanas"`.)

### 5. Declare the model(s) in `models.py`

```python
from .const import MANUFACTURER_ACME, MANUFACTURER_WANAS
from .registers import ACME_PURE_500_REGISTERS, WANAS_ST340_REGISTERS, Register

# …

_ACME_PURE_500_TOTAL: Final[int] = _total_from_registers(ACME_PURE_500_REGISTERS)

ACME_MODELS: Final[tuple[DeviceModel, ...]] = (
    DeviceModel(MANUFACTURER_ACME, "Pure 500", 500,
                ACME_PURE_500_REGISTERS, _ACME_PURE_500_TOTAL),
    DeviceModel(MANUFACTURER_ACME, "Pure 800", 800,
                ACME_PURE_500_REGISTERS, _ACME_PURE_500_TOTAL),
)

MANUFACTURERS: Final[dict[str, tuple[DeviceModel, ...]]] = {
    MANUFACTURER_WANAS: WANAS_MODELS,
    MANUFACTURER_ACME: ACME_MODELS,
}
```

If two models from the same manufacturer share the controller (and so the
register map), point both at the same tuple — only `max_airflow` differs.
If they have genuinely different registers, give each its own
`tuple[Register, ...]`.

### 6. Add translations for new register keys

For every **new** `key` you introduced in step 3 that is not already
translated, add an entry in each language file under the matching platform
section. See [Adding a new language](#adding-a-new-language) below for the
full file layout. Minimum required:

```jsonc
// translations/en.json (excerpt)
"entity": {
  "sensor": {
    "supply_temp": {"name": "Supply temperature"},
    …
  },
  "switch": {
    "bypass_enable": {"name": "Bypass"},
    …
  },
  "number": {
    "speed_1_airflow": {"name": "Speed 1 airflow"}
  },
  "select": {
    "manual_fan_speed": {
      "name": "Manual fan speed",
      "state": {"stop": "Stop", "empty_house": "Empty house",
                "work": "Work", "airing": "Airing"}
    }
  }
}
```

For `select` entities, also translate every option in `options` to a
human-readable label under `state`.

### 7. Tests

Add a unit test that:

- Builds the new register tuple and asserts unique addresses + keys.
- Covers any new `decode_*` / `encode_*` helpers with round-trip
  assertions.
- Verifies `get_model("Acme", "Pure 500")` returns the expected
  `DeviceModel`.

```bash
python -m pytest tests/ -k acme
```

### 8. Manual end-to-end check

1. Restart Home Assistant.
2. *Settings → Devices & Services → + Add Integration → Recuperator*.
3. Pick the new manufacturer + model in the wizard.
4. Verify entities appear and update on the configured polling interval.
5. Run *Developer Tools → Services → recuperator.resync_clock* (if your
   device exposes the date/time registers) to confirm RW access.

### Common pitfalls

- **Wrong `total_registers`** — `_total_from_registers` returns
  `max(address) + 1`. If your controller exposes registers in non-contiguous
  blocks, the polling loop will still issue one bulk read up to the last
  address. That is intentional. If the controller throws on missing
  addresses inside the range, split the loop into per-block reads in
  `coordinator._read_all` and gate it by model — open an issue first.
- **Float unit confusion** — `decode_temperature` already rounds to 0.1.
  Don't multiply twice.
- **Translations missing** — entities will show their `key` (e.g.
  `supply_temp`) instead of a localized name. That is the symptom; check
  the JSON.

---

## Adding a new language

Home Assistant looks up entity names through `translation_key`. The
recuperator integration sets `translation_key = register.key` for every
entity, so adding a language is a copy-and-translate job — no Python
changes are required for entity labels themselves.

### 1. Create the file

Copy the canonical English file:

```bash
cp custom_components/recuperator/translations/en.json \
   custom_components/recuperator/translations/<lang>.json
```

`<lang>` must be a Home Assistant language code (the ISO 639-1 two-letter
code, optionally with a region — e.g. `de`, `cs`, `fr`, `pt-BR`).

### 2. Translate every string

The file has four top-level sections. Translate the **values**, never the
**keys**:

| Section            | What to translate                                  |
|--------------------|----------------------------------------------------|
| `config.step.*`    | Setup wizard titles, descriptions, field labels   |
| `config.error.*`   | Error messages shown if the wizard fails           |
| `config.abort.*`   | Abort messages (e.g. duplicate device)             |
| `options.step.init`| Options dialog labels                              |
| `entity.<platform>.<key>.name` | Entity display names                   |
| `entity.select.<key>.state.<option>` | Translated option labels for select entities |

Example slice (German):

```jsonc
{
  "config": {
    "step": {
      "user": {
        "title": "Mit Rekuperator verbinden",
        "description": "Modbus-TCP-Verbindungsdaten Ihres Reglers eingeben.",
        "data": {
          "host": "Host / IP-Adresse",
          "port": "TCP-Port",
          …
        }
      },
      …
    },
    …
  },
  "entity": {
    "sensor": {
      "supply_temp": {"name": "Zulufttemperatur"},
      "exhaust_temp": {"name": "Ablufttemperatur"}
      …
    },
    "select": {
      "manual_fan_speed": {
        "name": "Manuelle Lüfterstufe",
        "state": {
          "stop": "Aus",
          "empty_house": "Leeres Haus",
          "work": "Betrieb",
          "airing": "Lüften"
        }
      }
    }
  }
}
```

Rules:

- Never translate JSON keys — only the strings to the right of the colons.
- Keep technical units (`°C`, `m³/h`, `%`, `ppm`) untranslated unless the
  target locale uses different glyphs.
- For `select` entities, translate **every** option from the corresponding
  `options=(…)` tuple in `registers.py` (e.g. `FAN_SPEED_OPTIONS`,
  `DAY_OF_WEEK_OPTIONS`, `BAUD_OPTIONS`, `COMM_PARAM_OPTIONS`).

### 3. Register the language code in `const.py`

```python
LANGUAGES: Final = ["en", "pl", "de"]
```

This list drives the language dropdown in the setup wizard
(`config_flow.py`). Without this entry the user cannot pick the new
language even though the JSON file exists.

If you want the new locale to be the default for new installs in your
fork, also change:

```python
DEFAULT_LANGUAGE: Final = "de"
```

(Otherwise leave `"en"` as the safe fallback.)

### 4. Validate the JSON

Both files must be syntactically valid:

```bash
python -m json.tool custom_components/recuperator/translations/de.json > /dev/null
```

A typo in a comma or a brace silently disables the entire language for HA.

### 5. End-to-end check

1. Restart Home Assistant (translation files are loaded once at startup).
2. Reconfigure the integration through *Options* and select the new
   language.
3. Verify the wizard, options dialog, and entity names all render in the
   new locale.
4. Re-check `select` entities — option labels are easy to forget.

### Keeping translations in sync

When a contributor adds a new register key (per the previous section),
**every** existing language file needs the corresponding `entity.*.<key>`
entry. The CI test suite enforces this — running `pytest` will fail for
any language file that is missing keys present in `en.json`.

---

## Pull request checklist

Before opening a PR:

- [ ] `python -m pytest tests/` passes locally.
- [ ] `python -m json.tool` accepts every file in `translations/`.
- [ ] Every new register `key` has a translation in **every** language file.
- [ ] `manifest.json` `version` bumped if the change is user-visible.
- [ ] README updated if you added a manufacturer, a language, or a feature.
- [ ] You ran the integration against a real device (or recorded Modbus
      replay) and confirmed entities update and writes succeed.
