<img src="logo.svg" alt="Recuperator logo" width="128" height="128">

# Recuperator — Home Assistant Integration

Custom Home Assistant integration for heat-recovery ventilation units that
speak **Modbus TCP**. The first supported manufacturer is **Wanas** with the
following COMBO XF models:

- Wanas COMBO 430 XF
- Wanas COMBO 630 XF
- Wanas COMBO 830 XF
- Wanas COMBO 1330 XF

All four share the same Wanas ST-340 V2 controller register map (documented in
the installation manual, chapter "Modbus RTU").

> The Wanas controller exposes a serial **RS-485 Modbus RTU** port. To use
> this integration you need a Modbus TCP ↔ RTU gateway (e.g. USR-TCP232,
> Waveshare RS485 POE, Elfin-EW11) between Home Assistant and the recuperator.

## Features

- Config-flow wizard (host, port, unit ID, polling interval, language,
  manufacturer, model)
- Connection probe before the entry is created
- Multiple recuperators supported — each becomes its own device, identified by
  `host:port:unit_id`
- English + Polish entity translations (default language per config entry)
- `DataUpdateCoordinator`-based polling (default every 15 s) reading the
  device's full register block in a single bulk TCP round-trip; the block
  size comes from the selected `DeviceModel`
- Entities auto-generated from the register map:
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
| Connection | Host / IP, TCP port (default 502), Modbus unit ID (default 1), polling interval (default 15 s), language (default English) |
| Manufacturer | Wanas |
| Model | COMBO 430 XF / 630 XF / 830 XF / 1330 XF |

If the TCP connection probe fails you get a `cannot_connect` error — check
your gateway, port, and that the controller's jumper has been removed per the
manual ("W razie braku komunikacji przez protokół Modbus RTU należy usunąć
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

Full integration tests (config flow, coordinator) require
`pytest-homeassistant-custom-component` and are also in `tests/`.

## Troubleshooting

- **"cannot_connect"** during setup — the gateway is not reachable on
  `host:port` or the controller's unit ID differs from the default `1`. Try
  unit ID `1`, port `502`, and confirm the jumper is removed.
- **Temperatures read as very large negatives (e.g. -6307 °C)** — this
  integration decodes the documented "65535 ⇒ -0.1 °C" encoding; if you see
  wrong values, please open an issue with a diagnostics dump.
- **Register 37 error bits** are currently exposed as a raw `error_code`
  sensor + derived `System status`. Per-bit error entities will be added once
  the bit layout is validated against a real device.

## Architecture

The integration is structured so a new controller from any manufacturer can
be added without touching the coordinator or the entity platforms:

```
registers.py   ─ generic Register dataclass + decode/encode helpers
                 + the Wanas ST-340 V2 register tuple (WANAS_ST340_REGISTERS)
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

## Development notes

- Modbus connection parameters (`host`, `port`, `unit_id`, `scan_interval`)
  are per config entry — multiple devices can be added independently
- Async client wrapper: `modbus_client.py` (uses `pymodbus>=3.6`)
- Language is chosen per config entry; Home Assistant picks up entity names
  from `translations/<lang>.json` via the `translation_key` attribute

## License

MIT — see [LICENSE](LICENSE).
