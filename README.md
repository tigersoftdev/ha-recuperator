<img src="logo.svg" alt="Recuperator logo" width="128" height="128">

# Recuperator — Home Assistant Integration

Custom Home Assistant integration for heat-recovery ventilation units that
speak **Modbus TCP**. Two manufacturers are supported; you pick yours in the
setup wizard.

### Wanas

- Wanas COMBO 430 XF
- Wanas COMBO 630 XF
- Wanas COMBO 830 XF
- Wanas COMBO 1330 XF

All four share the same Wanas ST-340 V2 controller register map (documented in
the installation manual, chapter "Modbus RTU") — 75 registers.

### Hyundai

Counter-flow PRO series (150–2000 m³/h):

- HRS-PRO150, HRS-PRO250, HRS-PRO350, HRS-PRO500, HRS-PRO650
- HRS-PRO800, HRS-PRO1000, HRS-PRO1500, HRS-PRO2000

All nine share the same HRS-PRO main control board — 23 registers, documented
as "HRS-PRO Tabela MODBUS" on page 23 of the manual. The number in the model
name is the nominal airflow in m³/h.

> Both controllers expose a serial **RS-485 Modbus RTU** port. To use this
> integration you need a Modbus TCP ↔ RTU gateway (e.g. USR-TCP232,
> Waveshare RS485 POE, Elfin-EW11) between Home Assistant and the recuperator.

## Features

- Config-flow wizard (manufacturer, model, then host, port, unit ID, polling
  interval, language)
- Connection probe before the entry is created — it reads the *last* register
  of the selected model's block, so a mismatched model is caught during setup
  instead of failing on the first poll
- Multiple recuperators supported — each becomes its own device, identified by
  `host:port:unit_id`
- English + Polish entity translations (default language per config entry)
- `DataUpdateCoordinator`-based polling (default every 15 s) reading the
  device's full register block in a single bulk TCP round-trip; the block
  size comes from the selected `DeviceModel`
- Entities auto-generated from the register map — Wanas ST-340 V2:
  - Sensors: 4 temperatures, extra temp, 3 humidity sensors, 4 CO₂ metrics,
    supply & exhaust airflow, fan speeds, filter days, firmware version,
    derived `System status` (ok / error), derived `Heat-recovery efficiency`
  - Binary sensors: 13 status flags (GWC, bypass, humidifier, heater, cooler,
    holiday, antifreeze, primary heater, zone damper, 4 digital inputs)
  - Switches: GWC, Bypass, Humidifier, Zone damper
  - Numbers: manual target temperature, heater/cooler/holiday timers,
    fireplace / party modes, per-speed airflow set-points (max airflow
    auto-clamped to the selected model). Whole-number steps render without a
    trailing `.0` in the UI.
  - Selects: manual fan speed, day of week, zone fan speeds
  - Date: controller calendar date (register 50)
  - Time: controller wall-clock time (register 51)
- …and Hyundai HRS-PRO:
  - Sensors: room / outdoor / exhaust-air / defrost temperature, electric
    heater stage, raw error code + derived `System status` (ok / error);
    diagnostic Modbus address, status word, ERV & defrost model (disabled by
    default)
  - Binary sensors: external on/off signal, CO₂ demand signal, and one entity
    per documented bit — fire alarm, bypass open, bypass closed, defrosting
    (register 18); outside-air / defrost / return-air sensor and EEPROM errors
    (register 20)
  - Switch: unit power (register 09)
  - Numbers: bypass opening temperature & range, defrost interval / start
    temperature / duration, CO₂ set-point in ppm
  - Selects: supply and exhaust fan speed — stop plus speeds 1-10, using the
    controller's non-consecutive raw values (`0, 2, 3, 5, 8, 9, 10 … 14`)
- Options flow to change `unit_id`, `scan_interval`, `language` after setup
- Diagnostics dump (host is redacted)
- Service `recuperator.resync_clock` to write HA's current time into the
  controller (atomic two-register write of date + time)

## Installation

### HACS (recommended)

1. In HACS → *Integrations* → `⋮` → *Custom repositories* → add
   `https://github.com/tigersoftdev/ha-recuperator` as category *Integration*.
2. Install **Recuperator (Modbus TCP)**.
3. Restart Home Assistant.
4. *Settings → Devices & Services → + Add Integration → Recuperator*.

### Manual

Copy the `custom_components/recuperator` folder into your HA config
directory (`/config/custom_components/recuperator`) and restart HA.

## Configuration wizard

| Step | Fields |
|------|--------|
| Manufacturer | Wanas / Hyundai |
| Model | Wanas: COMBO 430 / 630 / 830 / 1330 XF — Hyundai: HRS-PRO150 … HRS-PRO2000 |
| Connection | Host / IP, TCP port (default 502), Modbus unit ID (default 1), polling interval (default 15 s), language (default English) |

If the TCP connection probe fails you get a `cannot_connect` error — check
your gateway, port, the Modbus unit ID, and that the model you picked really
matches the controller (the probe reads a register only that model has). On
Wanas, also confirm the controller's jumper has been removed per the manual
("W razie braku komunikacji przez protokół Modbus RTU należy usunąć
zworkę").

## Ready-to-use dashboard card

A pre-built Lovelace YAML is provided at [`docs/card.yaml`](docs/card.yaml).
Copy, paste into any dashboard as a manual card, then replace `<DEVICE>` with
your recuperator's entity-id slug.

## Testing

The integration ships with a unit-test suite covering the register
encode/decode helpers and the register map:

```bash
python -m pip install pytest pymodbus
python -m pytest tests/
```

`tests/test_registers.py` loads `registers.py` / `models.py` directly and needs
neither Home Assistant nor pymodbus. The integration tests in `tests/ha/`
(config flow, coordinator) need `pytest-homeassistant-custom-component`, which
imports `fcntl` and therefore only runs on Linux/macOS. To run just the
standalone suite on Windows:

```bash
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 python -m pytest tests/test_registers.py
```

## Troubleshooting

- **"cannot_connect"** during setup — the gateway is not reachable on
  `host:port` or the controller's unit ID differs from the default `1`. Try
  unit ID `1`, port `502`, and confirm the jumper is removed.
- **Temperatures read as very large negatives (e.g. -6307 °C)** — this
  integration decodes the documented "65535 ⇒ -0.1 °C" encoding; if you see
  wrong values, please open an issue with a diagnostics dump.
- **Wanas register 37 error bits** are currently exposed as a raw `error_code`
  sensor + derived `System status`. Per-bit error entities will be added once
  the bit layout is validated against a real device. (Hyundai's register 20
  *is* documented per-bit and already has one entity per bit.)
- **Hyundai temperatures show as unavailable** — the HRS-PRO manual documents
  no sensor-error sentinel, so readings outside −50…+99 °C are treated as a
  faulty or disconnected probe. Check the sensor-error binary sensors under
  Diagnostics.
- **Hyundai fan speed shows no option** — the controller reported a raw value
  outside the documented set (`0, 2, 3, 5, 8, 9, 10, 11, 12, 13, 14`). Please
  open an issue with a diagnostics dump.
- **Hyundai parameters 00/01 are missing** — the manual marks them "Useless"
  over Modbus (auto-restart and electric-heater presence are panel-only
  settings), so they are not exposed.

## Architecture

The integration is structured so a new controller from any manufacturer can
be added without touching the coordinator or the entity platforms:

```
registers.py   ─ generic Register dataclass + decode/encode helpers
                 + one register tuple per controller
                   (WANAS_ST340_REGISTERS, HYUNDAI_HRS_PRO_REGISTERS)
models.py      ─ DeviceModel(manufacturer, model, max_airflow,
                              registers, total_registers)
                 + the MANUFACTURERS dict
coordinator.py ─ resolves the DeviceModel from the config entry and exposes
                 coordinator.registers / registers_by_key /
                 registers_by_address / total_registers / device_model
{platform}.py  ─ each platform iterates coordinator.registers (no globals)
```

### Adding a new manufacturer / model

1. Build a `tuple[Register, ...]` describing its Modbus registers (reuse the
   `decode_*` / `encode_*` helpers in `registers.py` or add new ones).
2. Declare a `DeviceModel` in `models.py` referencing that tuple and add it
   to `MANUFACTURERS`.
3. Add translations for any new register keys to
   `translations/<lang>.json`.

No changes to `coordinator.py` or any of the platform files are needed.

Two `registers.py` helpers cover the awkward cases the Hyundai map turned up,
and are reusable by future controllers:

- `bit_decoder(n)` — several `Register`s may share one address; give the whole
  word a diagnostic sensor and each documented bit its own entity. List the
  whole-word register first, since `index_by_address` keeps the first entry.
- `value_map_decoder(values)` / `value_map_encoder(values)` — for selects whose
  raw register values are not `0, 1, 2, …`. They translate raw ⇄ option index,
  so `select.py` needs no special-casing; undocumented raw values decode to
  `None` (no current option) rather than silently picking the wrong one.

## Development notes

- Modbus connection parameters (`host`, `port`, `unit_id`, `scan_interval`)
  are per config entry — multiple devices can be added independently
- Async client wrapper: `modbus_client.py` (uses `pymodbus>=3.6`)
- Language is chosen per config entry; Home Assistant picks up entity names
  from `translations/<lang>.json` via the `translation_key` attribute

## License

MIT — see [LICENSE](LICENSE).
