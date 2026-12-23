# battery-info

A modern, lightweight cross-platform terminal battery health and power dashboard for **Linux** (`UPower`), **Windows** (`powercfg` + CIM/WMI), and **Android** (`Termux:API` / `ADB`), powered by `Rich`.

![Platform](https://img.shields.io/badge/platform-Linux%20%7C%20Windows%20%7C%20Android-blue)
![Python](https://img.shields.io/badge/python-3.8%2B-3776AB)
![License](https://img.shields.io/badge/license-MIT-green)
![Dependency](https://img.shields.io/badge/requires-rich-informational)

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

> Renders with a cohesive dark color palette, smooth RGB gradient progress bars, and a clickable developer link in modern terminals (Windows Terminal, GNOME Terminal, Kitty, Alacritty, WezTerm, VS Code). Respects `NO_COLOR` and `--no-color`.

## Features

- **Cross-platform** — native telemetry on **Linux** (`upower`), **Windows 10/11** (`powercfg /batteryreport /xml` + PowerShell CIM/WMI), **Android** (`termux-battery-status`), and connected phones via **ADB** (`--adb`).
- **Modern dashboard UI** — clean rounded cards, gradient bars, and status indicator pill designed to fit comfortably in a standard `80×24` terminal.
- **Responsive layout** — adapts to narrow terminals (`< 72` cols) with a `2×2` grid and stacked panels, and caps width at `100` cols on ultrawide displays.
- **Battery health & wear tracking** — current vs. design capacity, degradation percentage, Wh lost, cycle count, voltage, power draw, AC adapter status, and ETA.
- **Multiple output modes** — live auto-refreshing monitor (`--watch`), single-line summary (`--compact`), and script-friendly JSON (`--json`).
- **Multi-battery support** — pick a specific battery with `--device` (e.g. `BAT0`, `BAT1`).

## Requirements

- **Python 3.8+**
- **Rich** (`rich>=13.0.0`)
- **Linux**: [`upower`](https://upower.freedesktop.org/)
  - Debian / Ubuntu: `sudo apt install upower python3-rich`
  - Fedora: `sudo dnf install upower python3-rich`
  - Arch Linux: `sudo pacman -S upower python-rich`
- **Windows 10 / 11**: uses built-in `powercfg` and PowerShell (`Get-CimInstance`). Recommended terminal: [Windows Terminal](https://aka.ms/terminal) for best Unicode and truecolor rendering.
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

# Monitor a connected Android phone via ADB
battery-info --adb

# Live monitoring mode (refresh every 2 seconds by default)
battery-info --watch

# Custom refresh interval (e.g. 5 seconds)
battery-info --watch --interval 5

# One-line compact summary
battery-info --compact
# Example: BAT0  100%  ● Fully Charged  ·  87.5% health  ·  61 cycles

# JSON output for scripts or status bars
battery-info --json

# Select a specific battery device
battery-info --device BAT1

# Disable ANSI colors
battery-info --no-color

# Show help or version
battery-info --help
battery-info --version
```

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

Issues and pull requests are welcome! Feel free to open an issue for bugs, feature requests, or compatibility improvements on different laptops.

## License

Licensed under the [MIT License](LICENSE).
