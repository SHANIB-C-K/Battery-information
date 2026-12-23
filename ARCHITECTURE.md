# Architecture & Working Strategy

This document explains how **`battery-info`** works internally across **Linux**, **Windows**, **Android (Termux)**, and **ADB**, how metrics are normalized, and how the responsive UI adapts to any terminal size.

## High-Level Data Flow

```mermaid
flowchart TD
    A["CLI Entry (main)"] --> B{"Platform Dispatch"}
    B -->|"--adb flag"| C["ADB Backend\ndumpsys battery + getprop"]
    B -->|"Windows (os.name == nt)"| D["Windows Backend\npowercfg XML (60s cache)\n+ PowerShell CIM/WMI"]
    B -->|"Termux (Android)"| E["Termux Backend\ntermux-battery-status\n+ optional sysfs"]
    B -->|"Linux"| F["Linux Backend\nupower -e / upower -i\n+ line_power_* AC check"]
    C --> G["Normalized Metrics Dict"]
    D --> G
    E --> G
    F --> G
    G --> H{"Output Mode"}
    H -->|"--json"| I["Flat JSON (stdout)"]
    H -->|"--compact"| J["Single-Line Summary"]
    H -->|"Default / --watch"| K["Responsive Rich Dashboard\n(36–100 cols)"]
```

## Platform Detection Order

`collect_metrics(device_name, use_adb)` selects the backend in this exact order:

1. **`--adb` flag** → ADB backend (works from Linux, Windows, and macOS).
2. **`os.name == "nt"`** → Windows backend.
3. **`TERMUX_VERSION` env var or `com.termux` in `PREFIX`** → Termux backend.
4. **Fallback:** if `upower` is missing and `termux-battery-status` exists → Termux backend.
5. **Default** → Linux `UPower` backend.

## Per-Platform Working Strategy

### 1. Linux (`UPower`)
- Runs `upower -e` to enumerate devices and selects the first `/battery_*` device (or the one matching `--device`).
- Parses `upower -i <path>` with a multi-word-safe regex so keys containing spaces (`time to empty`, `time to full`) are captured accurately.
- Queries `/line_power_*` devices to determine live AC adapter status (`online: yes/no`).
- Calculates:
  - `health = (energy_full / energy_design) * 100` (when both values are valid; otherwise falls back to `capacity`).
  - `wear = max(0, 100 - health)`
  - `loss_wh = max(0, energy_design - energy_full)`
- Compresses `updated` timestamps (e.g. `(12 seconds ago)` → `12s ago`) and ETA strings (e.g. `2.4 hours` → `2h 24m`).

### 2. Windows (`powercfg` XML + PowerShell CIM/WMI)
Windows splits battery data across two sources, so `battery-info` merges both:
- **Health & static metadata (`powercfg /batteryreport /xml`):**
  - Executed inside a `tempfile.TemporaryDirectory()` (auto-deleted immediately).
  - Extracts `Id`, `Manufacturer`, `Chemistry`, `DesignCapacity` (mWh → Wh), `FullChargeCapacity` (mWh → Wh), `CycleCount`, and `DesignVoltage` (mV → V).
  - Cached in memory for **60 seconds** (`_WIN_REPORT_TTL`) so `--watch` refreshes instantaneously without repeatedly spawning `powercfg`.
- **Live telemetry (`Get-CimInstance` via PowerShell):**
  - Queries `Win32_Battery` for live charge %, `BatteryStatus` code, `EstimatedRunTime`, `TimeToFullCharge`, and fallback voltage/chemistry.
  - Best-effort query of `root\wmi` `BatteryStatus` for live `RemainingCapacity`, `Voltage`, `ChargeRate`, `DischargeRate`, and booleans (`Charging`, `Discharging`, `PowerOnline`, `Critical`).
  - Filters out Windows sentinel values (`EstimatedRunTime >= 100000`, `TimeToFullCharge >= 65535`).
  - Computes fallback ETA from remaining energy and live charge/discharge rate when Windows omits it.
  - Reconfigures `stdout`/`stderr` to UTF-8 to avoid `cp1252` crashes on legacy `cmd.exe`.

### 3. Android (`Termux:API` + Optional `sysfs`)
- Executes `termux-battery-status` (timeout `8s`) to read JSON containing `percentage`, `status`, `health`, `plugged`, `temperature` (°C), and `current` (µA).
- Best-effort reads `/sys/class/power_supply/battery/{cycle_count,voltage_now,charge_full,charge_full_design,technology}` (silently skipped when denied on non-rooted devices).
- When exact numeric health % is unavailable (standard on non-rooted Android), the dashboard automatically replaces the Health bar with a **Temperature gauge (`0–60°C`)** and shows Android health state (`Good`, `Overheat`, `Cold`, etc.).

### 4. Android via ADB (`--adb`)
- Validates `--device` serial strictly (`^[A-Za-z0-9._:-]+$`, no leading `-`).
- Parses `adb shell dumpsys battery` (`level`, `scale`, `status`, `health`, `AC/USB/Wireless/Dock powered`, `voltage`, `temperature`, `technology`, `Charge counter`, `Cycle count`).
- Optionally queries `getprop ro.product.manufacturer` and `ro.product.model` to show the real phone brand and model.

## Normalized Telemetry Schema

All backends return the same unified dictionary structure (internal `*_color_key` fields are stripped from `--json`):

| Field | Type | Description |
| --- | --- | --- |
| `source` | `str` | `upower`, `windows`, `termux`, or `adb` |
| `device` | `str` | Battery ID (`BAT0`, `Battery`, or ADB serial) |
| `vendor` / `model` | `str` | Manufacturer and model name |
| `technology` | `str` | Normalized chemistry (e.g. `Lithium-ion`) |
| `state` | `str` | `charging`, `discharging`, `fully-charged`, `pending-charge`, `unknown` |
| `ac_online` | `bool \| None` | Whether external power is connected |
| `percentage` | `float \| None` | Current charge percentage (`0–100`) |
| `health` | `float \| None` | Capacity health % (`full / design * 100`) |
| `wear` / `loss_wh` | `float \| None` | Degradation % and Wh lost from design |
| `cycles` | `int \| None` | Charge cycle count |
| `energy_wh` / `energy_full_wh` / `energy_design_wh` | `float \| None` | Energy capacities in Wh |
| `energy_rate_w` / `voltage_v` | `float \| None` | Live power draw (W) and voltage (V) |
| `temperature_c` / `current_ma` / `charge_counter_mah` | `float \| None` | Android thermal & electrical readings |
| `time_to_empty` / `time_to_full` | `str \| None` | Compact ETA (e.g. `2h 24m`) |
| `warning_level` | `str` | `None`, `Low`, or `Critical` |
| `updated` | `str` | Concise update indicator |

## Responsive UI & Layout Strategy

The dashboard wraps its layout in `rich.constrain.Constrain(..., width=inner_width)` so it looks consistent even when `COLUMNS` env vars differ or on ultrawide monitors:

| Terminal Width | Layout |
| --- | --- |
| `>= 76` cols (Desktop) | 4-column KPI strip · full gauges with Wh/temp detail · side-by-side detail panels · full footer hints |
| `72–75` cols (Compact Desktop) | Same 4-column / side-by-side layout · shortened footer hints |
| `48–71` cols (Narrow Window / Split Pane) | `2×2` KPI grid · simplified gauges · stacked detail panels |
| `36–47` cols (Termux Phone Portrait) | Stacked header subtitle · compact `2×2` KPI grid · tight bars with zero ellipsis · minimal footer |

### Health & Temperature Classification Thresholds
- **Health %:** `>= 80%` Good (green) · `60–79.9%` Fair (yellow) · `< 60%` Weak (red)
- **Charge %:** `< 20%` red · `20–44%` yellow · `>= 45%` green · `charging` cyan
- **Temperature (°C, Android):** `< 10°C` Cold (cyan) · `10–35.9°C` Normal (green) · `36–42.9°C` Warm (yellow) · `>= 43°C` Hot (red)

## Error Handling & Resilience

- **Missing system binary (`upower`, `adb`, `termux-battery-status`)** → friendly message with exact install command.
- **Hung command** → explicit timeout with actionable hint (e.g. Termux:API battery optimization).
- **Desktop / no battery** → clean error message and exit code `1`.
- **Invalid `--interval`** → error to `stderr` and exit code `2`.
- **`Ctrl+C` (especially in `--watch`)** → exits cleanly with code `0` and restores the terminal screen.

## Testing & CI Strategy

- Unit tests live in [`tests/test_battery_info.py`](tests/test_battery_info.py) using Python's stdlib `unittest`.
- Tests cover Linux `upower` multi-word key parsing, Windows `powercfg` XML parsing & CIM/WMI fallback, Termux JSON + `sysfs` enrichment, ADB `dumpsys battery` parsing, and responsive rendering across `42`, `60`, and `80` columns.
- GitHub Actions ([`.github/workflows/tests.yml`](.github/workflows/tests.yml)) runs the suite automatically on every push and pull request across **`ubuntu-latest`** and **`windows-latest`** (Python `3.10` & `3.12`).
