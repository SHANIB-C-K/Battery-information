# battery-info — Terminal Battery Health, Cycle Count & Power Monitor

A modern, lightweight cross-platform CLI dashboard to check **battery health, wear level, cycle count, capacity, voltage, power draw, and temperature** right from your terminal on **Linux** (`UPower`), **Windows 10/11** (`powercfg` + CIM/WMI), and **Android** (`Termux:API` / `ADB`).

[![Tests](https://github.com/SHANIB-C-K/Battery-information/actions/workflows/tests.yml/badge.svg)](https://github.com/SHANIB-C-K/Battery-information/actions/workflows/tests.yml)
[![Latest Release](https://img.shields.io/github/v/release/SHANIB-C-K/Battery-information?label=release)](https://github.com/SHANIB-C-K/Battery-information/releases)
[![GitHub Stars](https://img.shields.io/github/stars/SHANIB-C-K/Battery-information?style=flat)](https://github.com/SHANIB-C-K/Battery-information/stargazers)
![Platform](https://img.shields.io/badge/platform-Linux%20%7C%20Windows%20%7C%20Android-blue)
![Python](https://img.shields.io/badge/python-3.8%2B-3776AB)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

> **Contents:** [Preview](#preview) · [Features](#features) · [How It Works](#how-it-works) · [Install](#installation) · [Usage](#usage) · [Android](ANDROID.md) · [Security](SECURITY.md) · [FAQ](#faq) · [Author](#author)

## Preview

```text
battery-info  BAT0 · HP Primary                                  ● Fully Charged
────────────────────────────────────────────────────────────────────────────────

╭─────────────────╮ ╭─────────────────╮ ╭─────────────────╮ ╭──────────────────╮
│ CHARGE          │ │ HEALTH          │ │ CYCLES          │ │ WEAR             │
│ 100%            │ │ 87.5%           │ │ 61              │ │ 12.5%            │
│ On AC power     │ │ Good condition  │ │ charge cycles   │ │ -5.1 Wh lost     │
╰─────────────────╯ ╰─────────────────╯ ╰─────────────────╯ ╰──────────────────╯
╭─ Energy Overview ────────────────────────────────────────────────────────────╮
│ Charge   ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━    100%   35.9 / 35.9 Wh │
│ Health   ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━─────   87.5%   35.9 / 41.0 Wh │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─ Power & Capacity ──────────────────╮ ╭─ Device Details ─────────────────────╮
│ Current Energy             35.90 Wh │ │ Vendor                            HP │
│ Full Capacity              35.90 Wh │ │ Model                        Primary │
│ Design Capacity            41.04 Wh │ │ Device                          BAT0 │
│ Voltage                     12.93 V │ │ Technology               Lithium-ion │
│ Power Draw                   0.00 W │ │ Warning                         None │
│ AC Adapter                Connected │ │ Updated                       2s ago │
╰─────────────────────────────────────╯ ╰──────────────────────────────────────╯
SHANIB C K · shanibck.futurinx.com             v1.2.0 · --watch --compact --json
```

> Renders with a cohesive dark color palette, smooth RGB gradient progress bars, and a clickable developer link in modern terminals (Windows Terminal, GNOME Terminal, Kitty, Alacritty, WezTerm, VS Code, Termux). Respects `NO_COLOR` and `--no-color`.

## Features

- **Cross-platform battery monitor** — native telemetry on **Linux** (`upower`), **Windows 10/11** (`powercfg /batteryreport /xml` + PowerShell CIM/WMI), **Android** (`termux-battery-status`), and connected phones via **ADB** (`--adb`).
- **Modern terminal dashboard UI** — clean rounded cards, RGB gradient bars, and status pill designed to fit comfortably inside a standard `80×24` terminal.
- **Responsive layout** — adapts cleanly to narrow Termux phone screens (down to `36` columns) and caps width at `100` columns on ultrawide monitors.
- **Battery health & degradation tracking** — full charge vs. design capacity (Wh), wear percentage, lost Wh, cycle count, voltage, power draw (W), AC/USB/Wireless source, temperature (°C on Android), and ETA.
- **Script & status-bar friendly** — live auto-refreshing monitor (`--watch`), compact one-line summary (`--compact`), and structured JSON output (`--json`).
- **Multi-battery support** — select a specific battery or Android serial with `--device` (e.g. `BAT0`, `BAT1`).
- **Minimal dependencies** — pure Python standard library + `rich`.

## How It Works

`battery-info` detects your platform automatically, reads local read-only telemetry, normalizes it into a single schema, and renders a responsive Rich dashboard (or `--compact` / `--json`):

- **Linux:** `upower -e` / `upower -i` + AC adapter status from `line_power_*`
- **Windows:** `powercfg /batteryreport /xml` (cached 60s in an auto-cleaned temp directory) + PowerShell `Get-CimInstance` (`Win32_Battery` / optional `root\wmi BatteryStatus`)
- **Android (Termux):** `termux-battery-status` + optional `/sys/class/power_supply/battery/*` enrichment
- **Android (ADB):** `adb shell dumpsys battery` + `getprop` brand/model

See **[ARCHITECTURE.md](ARCHITECTURE.md)** for the complete flowchart, data schema, layout breakpoints, and error-handling strategy.

## Security & Privacy

- **Zero network requests / zero telemetry** — strictly local read-only hardware queries.
- **No root or Administrator rights required** on Linux, Windows, or Android.
- **Safe execution** — `shell=False` everywhere, strict input validation on `--device` / ADB serials, subprocess timeouts, and auto-deleted temporary files on Windows.
- **Minimal dependencies** — Python standard library + `rich`.

Read the full policy and vulnerability reporting process in **[SECURITY.md](SECURITY.md)**.

## Requirements

- **Python 3.8+**
- **Rich** (`rich>=13.0.0`)
- **Linux**: [`upower`](https://upower.freedesktop.org/)
  - Debian / Ubuntu: `sudo apt install upower python3-rich`
  - Fedora: `sudo dnf install upower python3-rich`
  - Arch Linux: `sudo pacman -S upower python-rich`
- **Windows 10 / 11**: uses built-in `powercfg` and PowerShell (`Get-CimInstance`). Recommended terminal: [Windows Terminal](https://aka.ms/terminal).
- **Android**: [Termux](https://f-droid.org/en/packages/com.termux/) + [Termux:API](https://f-droid.org/en/packages/com.termux.api/) (from F-Droid), or `adb` from a PC. See the full [Android Setup Guide](ANDROID.md).

## Installation

### Option 1: pip (Linux & Windows)

```bash
pip install git+https://github.com/SHANIB-C-K/Battery-information.git
```

### Option 2: Windows Installer (PowerShell)

```powershell
git clone https://github.com/SHANIB-C-K/Battery-information.git
cd Battery-information
.\install.ps1
```

Or run directly without installing:

```powershell
pip install rich
python battery_info.py
```

### Option 3: Linux Installer (Bash)

```bash
git clone https://github.com/SHANIB-C-K/Battery-information.git
cd Battery-information
./install.sh
```

If `~/.local/bin` is not in your `PATH`, add this to `~/.bashrc` or `~/.zshrc`:

```bash
export PATH="$HOME/.local/bin:$PATH"
```

### Option 4: Android (Termux)

Install **both** [Termux](https://f-droid.org/en/packages/com.termux/) and [Termux:API](https://f-droid.org/en/packages/com.termux.api/) from **F-Droid** (do not use the outdated Play Store build), then run:

```bash
pkg update -y && pkg upgrade -y
pkg install -y git python termux-api
git clone https://github.com/SHANIB-C-K/Battery-information.git
cd Battery-information
chmod +x install-termux.sh
./install-termux.sh
```

See **[ANDROID.md](ANDROID.md)** for full step-by-step Android instructions, direct APK download links, ADB setup, and troubleshooting.

## Usage

```bash
# Show the battery dashboard
battery-info

# Monitor a connected Android phone via ADB (no root needed)
battery-info --adb

# Live monitoring mode (refresh every 2 seconds by default)
battery-info --watch

# Custom refresh interval (e.g. 5 seconds)
battery-info --watch --interval 5

# One-line compact summary (great for shell prompts or status bars)
battery-info --compact
# Example: BAT0  100%  ● Fully Charged  ·  87.5% health  ·  61 cycles

# JSON output for scripts, automation, Waybar, or Polybar
battery-info --json

# Select a specific battery device (or ADB serial)
battery-info --device BAT1

# Disable ANSI colors
battery-info --no-color

# Show help or version
battery-info --help
battery-info --version
```

## FAQ

### How do I check laptop battery health and cycle count on Linux terminal?
Run `battery-info` after installing with `./install.sh` or `pip`. It reads live telemetry from `upower` and displays battery health %, wear %, lost Wh, cycle count, voltage, power draw, and remaining time.

### How do I check laptop battery health and wear level on Windows without generating an HTML report?
Run `battery-info` in PowerShell or Windows Terminal. It reads `powercfg /batteryreport /xml` into a temporary directory (auto-cleaned) plus live CIM/WMI readings so you get a clean instant dashboard with zero leftover files.

### How do I check Android battery temperature and health without root?
Use [Termux](ANDROID.md) directly on your phone (`battery-info`) or connect your phone to a PC via USB/Wireless debugging and run `battery-info --adb`.

### Can I use `battery-info` in scripts or status bars like Waybar / Polybar?
Yes! Use `battery-info --json` for structured machine-readable JSON, or `battery-info --compact` for a concise one-line status string.

## Uninstall

- **pip**: `pip uninstall battery-info-cli`
- **Windows (`install.ps1`)**: `.\install.ps1 -Uninstall`
- **Linux (`install.sh`)**: `./install.sh --uninstall`
- **Android (`install-termux.sh`)**: `./install-termux.sh --uninstall`

## Author

Developed by **SHANIB C K**

- Website: [shanibck.futurinx.com](https://shanibck.futurinx.com/)
- GitHub: [@SHANIB-C-K](https://github.com/SHANIB-C-K)

## Contributing

Issues, feature requests, and pull requests are welcome! If this tool helps you, consider giving the repo a star so more Linux, Windows, and Android users can discover it.

## License

Licensed under the [MIT License](LICENSE).
