# Android Setup Guide (`battery-info`)

Run **`battery-info`** directly on your Android phone using **Termux**, or monitor a connected phone from your Linux/Windows PC using **ADB**.

---

## Option A: Run Directly on Android (Termux)

### 1. Download Termux & Termux:API

> **Important:** Do **NOT** install Termux from the Google Play Store (that build is outdated and breaks package installs). Install **both** apps from the **same source** (both from F-Droid **or** both from GitHub Releases) so their signing keys match.

#### Recommended: F-Droid
| App | Official Download Link |
| --- | --- |
| **F-Droid Store** (optional) | [f-droid.org](https://f-droid.org/) |
| **Termux** | [f-droid.org/en/packages/com.termux](https://f-droid.org/en/packages/com.termux/) |
| **Termux:API** *(required companion app)* | [f-droid.org/en/packages/com.termux.api](https://f-droid.org/en/packages/com.termux.api/) |

#### Alternative: Official GitHub Releases
- **Termux APK:** [github.com/termux/termux-app/releases](https://github.com/termux/termux-app/releases)
- **Termux:API APK:** [github.com/termux/termux-api/releases](https://github.com/termux/termux-api/releases)

*(Download the `arm64-v8a` APK for modern Android phones, or `universal` if unsure.)*

### 2. Android App Permissions & Battery Setting

After installing both APKs:
1. Open **Termux:API** once so Android registers it.
2. Go to **Settings → Apps → Termux:API → Battery** and set it to **Unrestricted** (disable Battery Optimization).
3. Do the same for **Termux** if you plan to use `--watch` mode.

### 3. Install `battery-info` in Termux

Open **Termux** and run these commands:

```bash
pkg update -y && pkg upgrade -y
pkg install -y git python termux-api
git clone https://github.com/SHANIB-C-K/Battery-information.git
cd Battery-information
chmod +x install-termux.sh
./install-termux.sh
```

Then run:

```bash
battery-info
```

### 4. Quick Manual Install (Without Git)

```bash
pkg update -y && pkg install -y python termux-api curl
pip install --no-cache-dir "rich>=13.0.0"
curl -fsSL https://raw.githubusercontent.com/SHANIB-C-K/Battery-information/main/battery_info.py -o "$PREFIX/bin/battery-info"
chmod +x "$PREFIX/bin/battery-info"
battery-info
```

### 5. Android Usage Examples

```bash
# Full dashboard (auto-fits narrow phone screens!)
battery-info

# Live real-time monitor (Ctrl+C or Volume-Down + C to exit)
battery-info --watch

# Faster/slower refresh interval (seconds)
battery-info --watch --interval 5

# Compact one-line output
battery-info --compact

# Machine-readable JSON output
battery-info --json

# Disable colors
battery-info --no-color
```

### 6. Uninstall (Termux)

```bash
rm -f "$PREFIX/bin/battery-info"
```

*(Or run `./install-termux.sh --uninstall` from the cloned repo.)*

---

## Option B: Monitor Android from PC (ADB — No Root Needed)

You can inspect any Android phone's battery from **Linux** or **Windows** without installing Termux:

1. On your Android phone:
   - Go to **Settings → About phone** and tap **Build number** 7 times to enable **Developer options**.
   - Go to **Settings → System → Developer options** and enable **USB debugging** (or **Wireless debugging**).
2. Install **ADB** on your PC:
   - **Debian / Ubuntu:** `sudo apt install adb`
   - **Arch Linux:** `sudo pacman -S android-tools`
   - **Windows:** `winget install Google.PlatformTools`
3. Connect your phone via USB (and tap **Allow** on the USB debugging popup), then run:

```bash
# Check connection
adb devices

# Run battery-info for your Android phone
battery-info --adb

# Live monitoring over ADB
battery-info --adb --watch

# Specific phone when multiple devices are connected
battery-info --adb --device <SERIAL>
```

---

## What Data Is Available on Android?

| Metric | Termux (No Root) | ADB (No Root) | Notes |
| --- | :---: | :---: | --- |
| Charge % | Yes | Yes | Live |
| Status (Charging / Discharging / Full) | Yes | Yes | Live |
| Power Source (AC / USB / Wireless) | Yes | Yes | Live |
| Temperature (°C) | Yes | Yes | Live with thermal bar |
| Health Status (Good / Overheat / Cold) | Yes | Yes | Android status |
| Voltage (V) | Optional* | Yes | `*`via sysfs if readable |
| Current (mA) | Device-dependent | — | Supported HALs |
| Charge Counter (mAh) | — | Device-dependent | Android 5+ HALs |
| Cycle Count / Wear % | Optional* | Android 14+* | Restricted on most non-rooted devices |

> On non-rooted Android phones, Android restricts direct access to exact design capacity (Wh) and cycle count. `battery-info` automatically switches to a clean **Temperature gauge** and displays `N/A` where the OS hides a field.

---

## Troubleshooting

### `termux-battery-status` hangs or times out
- Confirm you installed the **Termux:API Android app**, not just `pkg install termux-api`.
- Verify **Termux** and **Termux:API** came from the **same source** (both F-Droid, or both GitHub Releases).
- Disable Battery Optimization (**Unrestricted**) for **Termux:API** in Android Settings.
- Test directly with: `termux-battery-status` (it should immediately print JSON).

### `Signature mismatch` error when installing Termux:API
- Uninstall both Termux and Termux:API, then reinstall both from [F-Droid](https://f-droid.org/en/packages/com.termux/).

### Dashboard looks wrapped on a small phone screen
- Pinch out slightly in Termux to shrink the font size by 1–2 steps so at least `42–50` columns fit. `battery-info` automatically adapts down to `36` columns!

### `battery-info: command not found`
- Confirm installation path: `ls -la "$PREFIX/bin/battery-info"`.
- Re-run `./install-termux.sh`.

---

## Author

Developed by **SHANIB C K** — [shanibck.futurinx.com](https://shanibck.futurinx.com/)
