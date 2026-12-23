# battery-info

A modern, lightweight terminal battery health and power dashboard for Linux, powered by `UPower` and `Rich`.

![Platform](https://img.shields.io/badge/platform-Linux-blue)
![Python](https://img.shields.io/badge/python-3.8%2B-3776AB)
![License](https://img.shields.io/badge/license-MIT-green)
![Dependency](https://img.shields.io/badge/requires-upower%20%7C%20rich-informational)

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
│ AC Adapter                Connected │ │ Updated                       4s ago │
╰─────────────────────────────────────╯ ╰──────────────────────────────────────╯
SHANIB C K · shanibck.futurinx.com             v1.0.0 · --watch --compact --json
```

> Renders with a cohesive dark color palette and smooth RGB gradient progress bars in truecolor terminals. Respects `NO_COLOR` and `--no-color`.

## Features

- **Modern dashboard UI** — clean rounded cards, gradient bars, and status indicator pill designed to fit comfortably in a standard `80×24` terminal.
- **Responsive layout** — adapts to narrow terminals (`< 72` cols) with a `2×2` grid and stacked panels, and caps width at `100` cols on ultrawide displays.
- **Battery health & wear tracking** — shows current vs. design capacity, degradation percentage, Wh lost, cycle count, voltage, power draw, AC adapter status, and ETA.
- **Multiple output modes** — live auto-refreshing monitor (`--watch`), single-line summary (`--compact`), and script-friendly JSON (`--json`).
- **Multi-battery support** — pick a specific battery with `--device` (e.g. `BAT0`, `BAT1`).

## Requirements

- **Linux** with [`upower`](https://upower.freedesktop.org/) installed
  - Debian / Ubuntu: `sudo apt install upower`
  - Fedora: `sudo dnf install upower`
  - Arch Linux: `sudo pacman -S upower`
- **Python 3.8+**
- **Rich** (`rich>=13.0.0`)
  - Debian / Ubuntu: `sudo apt install python3-rich`
  - Or via pip: `pip install -r requirements.txt`

## Installation

### Option 1: Install from Git clone (recommended)

```bash
git clone https://github.com/SHANIB-C-K/Battery-information.git
cd Battery-information
./install.sh
```

### Option 2: Manual install

```bash
git clone https://github.com/SHANIB-C-K/Battery-information.git
cd Battery-information
pip install --user -r requirements.txt
install -Dm755 battery-info ~/.local/bin/battery-info
```

If `~/.local/bin` is not in your `PATH`, add this to your `~/.bashrc` or `~/.zshrc`:

```bash
export PATH="$HOME/.local/bin:$PATH"
```

## Usage

```bash
# Show the battery dashboard
battery-info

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

```bash
./install.sh --uninstall
```

Or simply:

```bash
rm -f ~/.local/bin/battery-info
```

## Author

Developed by **SHANIB C K**

- Website: [shanibck.futurinx.com](https://shanibck.futurinx.com/)
- GitHub: [@SHANIB-C-K](https://github.com/SHANIB-C-K)

## Contributing

Issues and pull requests are welcome! Feel free to open an issue for bugs, feature requests, or compatibility improvements on different Linux laptops.

## License

Licensed under the [MIT License](LICENSE).
