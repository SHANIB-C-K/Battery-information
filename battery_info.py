#!/usr/bin/env python3
"""Cross-platform terminal battery health and power dashboard.

Supports Linux (UPower), Windows (powercfg XML + CIM/WMI), Android
(Termux:API), and connected Android devices via ADB (`--adb`).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from typing import Any

from rich import box
from rich.console import Console, Group
from rich.constrain import Constrain
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

__version__ = "1.2.0"
__author__ = "SHANIB C K"
__website__ = "https://shanibck.futurinx.com/"

# Cohesive GitHub-Dark inspired palette
THEME = {
    "border": "#30363d",
    "border_accent": "#384152",
    "track": "#2d333b",
    "text": "#e6edf3",
    "muted": "#8b949e",
    "dim": "#6e7681",
    "accent": "#58a6ff",
    "cyan": "#39c5cf",
    "green": "#3fb950",
    "yellow": "#d29922",
    "red": "#f85149",
    "purple": "#bc8cff",
}

GRADIENTS = {
    "green": ((46, 160, 67), (86, 211, 100)),
    "cyan": ((56, 139, 253), (57, 197, 207)),
    "yellow": ((210, 153, 34), (242, 204, 96)),
    "red": ((218, 54, 51), (248, 81, 73)),
}

CHEMISTRY_MAP = {
    "lion": "Lithium-ion",
    "li-ion": "Lithium-ion",
    "lip": "Lithium-polymer",
    "li-p": "Lithium-polymer",
    "lipo": "Lithium-polymer",
    "nimh": "NiMH",
    "nicd": "NiCd",
    "pbac": "Lead-acid",
    "lead": "Lead-acid",
}

MAX_DASHBOARD_WIDTH = 100

# Windows subprocess flag to suppress flashing console windows during --watch
_SUBPROCESS_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# Cache for powercfg /batteryreport XML so --watch stays fast
_WIN_REPORT_CACHE: dict[str, Any] = {"ts": 0.0, "batteries": [], "scan_time": ""}
_WIN_REPORT_TTL = 60.0

_WIN_PS_QUERY = r"""
$ErrorActionPreference = 'SilentlyContinue'
$win32 = @(Get-CimInstance -ClassName Win32_Battery | ForEach-Object {
    @{
        DeviceID = [string]$_.DeviceID
        Name = [string]$_.Name
        EstimatedChargeRemaining = $_.EstimatedChargeRemaining
        BatteryStatus = $_.BatteryStatus
        EstimatedRunTime = $_.EstimatedRunTime
        TimeToFullCharge = $_.TimeToFullCharge
        DesignVoltage = $_.DesignVoltage
        Chemistry = $_.Chemistry
    }
})
$wmiStatus = @(Get-CimInstance -Namespace root\wmi -ClassName BatteryStatus | ForEach-Object {
    @{
        InstanceName = [string]$_.InstanceName
        PowerOnline = $_.PowerOnline
        Charging = $_.Charging
        Discharging = $_.Discharging
        Critical = $_.Critical
        Voltage = $_.Voltage
        RemainingCapacity = $_.RemainingCapacity
        ChargeRate = $_.ChargeRate
        DischargeRate = $_.DischargeRate
    }
})
@{
    win32 = $win32
    wmiStatus = $wmiStatus
} | ConvertTo-Json -Depth 4 -Compress
"""


def _configure_stdio() -> None:
    """Ensure UTF-8 output on Windows consoles to avoid cp1252 encoding errors."""
    if os.name == "nt":
        for stream_name in ("stdout", "stderr"):
            stream = getattr(sys, stream_name, None)
            if stream is not None and hasattr(stream, "reconfigure"):
                try:
                    stream.reconfigure(encoding="utf-8", errors="replace")
                except Exception:  # noqa: BLE001
                    pass


def _classify_health(health: float | None) -> tuple[str, str]:
    if health is None:
        return "Unknown", "yellow"
    if health >= 80:
        return "Good", "green"
    if health >= 60:
        return "Fair", "yellow"
    return "Weak", "red"


def _classify_charge(percentage: float | None, state: str) -> str:
    if percentage is None:
        return "cyan"
    if state == "charging":
        return "cyan"
    if state == "fully-charged":
        return "green"
    if percentage < 20:
        return "red"
    if percentage < 45:
        return "yellow"
    return "green"


def _format_chemistry(raw: str | None) -> str:
    if not raw:
        return "Unknown"
    cleaned = raw.strip()
    mapped = CHEMISTRY_MAP.get(cleaned.lower())
    if mapped:
        return mapped
    return cleaned.capitalize() if cleaned.islower() else cleaned


def _format_eta_minutes(minutes: float | None) -> str | None:
    """Format a duration in minutes compactly (e.g. 144 -> '2h 24m')."""
    if minutes is None or minutes <= 0:
        return None
    total_min = int(round(minutes))
    if total_min <= 0:
        return None
    if total_min >= 60:
        hrs, mins = divmod(total_min, 60)
        return f"{hrs}h {mins:02d}m"
    return f"{total_min}m"


def format_eta(raw: str | None) -> str | None:
    """Format UPower ETA text compactly (e.g. '2.4 hours' -> '2h 24m')."""
    if not raw:
        return None
    match = re.match(r"([\d.]+)\s*(second|minute|hour|day)s?", raw.strip().lower())
    if not match:
        return raw.strip()
    amount = float(match.group(1))
    unit = match.group(2)
    if unit == "hour":
        return _format_eta_minutes(amount * 60)
    if unit == "minute":
        return _format_eta_minutes(amount)
    if unit == "second":
        return f"{int(round(amount))}s"
    return f"{amount:.1f}d"


def format_relative_updated(raw: str) -> str:
    """Shorten UPower's verbose updated timestamp to a concise relative string."""
    if not raw:
        return "N/A"
    match = re.search(r"\(([^)]+)\)", raw)
    if not match:
        return raw[:20]
    rel = match.group(1).strip()
    rel = re.sub(r"\s+seconds?\s+ago$", "s ago", rel)
    rel = re.sub(r"\s+minutes?\s+ago$", "m ago", rel)
    rel = re.sub(r"\s+hours?\s+ago$", "h ago", rel)
    return rel


# ---------------------------------------------------------------------------
# Linux backend (UPower)
# ---------------------------------------------------------------------------

def _run_upower(args: list[str]) -> str:
    """Execute a upower command and return stdout."""
    if shutil.which("upower") is None:
        raise RuntimeError(
            "upower is not installed. Install it via your package manager "
            "(e.g. 'sudo apt install upower')."
        )
    try:
        return subprocess.check_output(
            ["upower", *args],
            text=True,
            stderr=subprocess.PIPE,
            timeout=10,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("upower command timed out.") from exc
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or "").strip() or str(exc)
        raise RuntimeError(f"upower command failed: {detail}") from exc


def parse_upower_block(output: str) -> dict[str, str]:
    """Parse key-value pairs from `upower -i` output, preserving multi-word keys."""
    data: dict[str, str] = {}
    for line in output.splitlines():
        match = re.match(r"^\s*([a-zA-Z0-9][a-zA-Z0-9 _-]*?):\s+(.*)$", line)
        if match:
            key = match.group(1).strip().lower()
            value = match.group(2).strip().strip("'")
            data[key] = value
    return data


def list_batteries() -> list[str]:
    """Return UPower object paths for all detected batteries."""
    devices = _run_upower(["-e"]).splitlines()
    return [d.strip() for d in devices if "/battery_" in d]


def read_ac_online() -> bool | None:
    """Return True if any AC line-power supply is online, False if offline, None if unknown."""
    try:
        devices = _run_upower(["-e"]).splitlines()
        ac_devices = [d.strip() for d in devices if "/line_power_" in d]
        if not ac_devices:
            return None
        for dev in ac_devices:
            info = parse_upower_block(_run_upower(["-i", dev]))
            if info.get("online", "").lower() == "yes":
                return True
        return False
    except RuntimeError:
        return None


def parse_float(data: dict[str, str], key: str) -> float | None:
    """Extract the first numeric value from a field."""
    match = re.search(r"-?\d+(?:\.\d+)?", data.get(key, ""))
    return float(match.group()) if match else None


def parse_int(data: dict[str, str], key: str) -> int | None:
    """Extract an integer value from a field."""
    val = parse_float(data, key)
    return int(round(val)) if val is not None else None


def _collect_linux(device_name: str | None = None) -> dict[str, Any]:
    """Gather and normalize battery telemetry from UPower on Linux."""
    batteries = list_batteries()
    if not batteries:
        raise RuntimeError("No battery detected on this system.")

    if device_name:
        target = next(
            (b for b in batteries if b.endswith(f"/battery_{device_name}") or b == device_name),
            None,
        )
        if not target:
            available = ", ".join(b.split("/battery_")[-1] for b in batteries)
            raise RuntimeError(
                f"Battery '{device_name}' not found. Available: {available}"
            )
    else:
        target = batteries[0]

    raw = parse_upower_block(_run_upower(["-i", target]))
    ac_online = read_ac_online()

    energy = parse_float(raw, "energy")
    energy_full = parse_float(raw, "energy-full")
    energy_design = parse_float(raw, "energy-full-design")
    energy_rate = parse_float(raw, "energy-rate")
    voltage = parse_float(raw, "voltage")
    percentage = parse_float(raw, "percentage")
    cycles = parse_int(raw, "charge-cycles")
    health = parse_float(raw, "capacity")

    if energy_full is not None and energy_design and energy_design > 0:
        health = (energy_full / energy_design) * 100.0

    wear = max(0.0, 100.0 - health) if health is not None else None
    loss_wh = (
        max(0.0, energy_design - energy_full)
        if energy_design is not None and energy_full is not None
        else None
    )

    state = raw.get("state", "unknown").lower()
    condition, health_key = _classify_health(health)
    charge_key = _classify_charge(percentage, state)

    return {
        "source": "upower",
        "device_path": target,
        "device": raw.get("native-path") or target.split("/battery_")[-1],
        "vendor": raw.get("vendor") or "Unknown",
        "model": raw.get("model") or "Unknown",
        "technology": _format_chemistry(raw.get("technology")),
        "state": state,
        "warning_level": (raw.get("warning-level") or "none").title(),
        "ac_online": ac_online,
        "percentage": percentage,
        "health": health,
        "condition": condition,
        "wear": wear,
        "loss_wh": loss_wh,
        "cycles": cycles,
        "energy_wh": energy,
        "energy_full_wh": energy_full,
        "energy_design_wh": energy_design,
        "energy_rate_w": energy_rate,
        "voltage_v": voltage,
        "time_to_empty": format_eta(raw.get("time to empty")),
        "time_to_full": format_eta(raw.get("time to full")),
        "updated": format_relative_updated(raw.get("updated", "")),
        "updated_raw": raw.get("updated", ""),
        "charge_color_key": charge_key,
        "health_color_key": health_key,
    }


# ---------------------------------------------------------------------------
# Windows backend (powercfg XML + PowerShell CIM/WMI)
# ---------------------------------------------------------------------------

def _strip_xml_ns(tag: str) -> str:
    return tag.split("}", 1)[1] if "}" in tag else tag


def _xml_child_text(elem: ET.Element, name: str) -> str:
    for child in elem:
        if _strip_xml_ns(child.tag) == name and child.text:
            return child.text.strip()
    return ""


def _safe_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        num = float(str(value).strip())
        return num if num >= 0 else None
    except ValueError:
        return None


def _safe_int(value: Any) -> int | None:
    num = _safe_float(value)
    return int(round(num)) if num is not None else None


def parse_windows_battery_report_xml(xml_text: str) -> tuple[list[dict[str, Any]], str]:
    """Parse batteries and scan time from `powercfg /batteryreport /xml` output."""
    root = ET.fromstring(xml_text)
    batteries: list[dict[str, Any]] = []
    scan_time = ""

    for elem in root.iter():
        tag = _strip_xml_ns(elem.tag)
        if tag == "ScanTime" and elem.text and not scan_time:
            scan_time = elem.text.strip()
        elif tag == "Battery":
            design_mwh = _safe_float(_xml_child_text(elem, "DesignCapacity"))
            full_mwh = _safe_float(_xml_child_text(elem, "FullChargeCapacity"))
            cycles = _safe_int(_xml_child_text(elem, "CycleCount"))
            voltage_mv = _safe_float(_xml_child_text(elem, "DesignVoltage"))

            batteries.append({
                "id": _xml_child_text(elem, "Id"),
                "manufacturer": _xml_child_text(elem, "Manufacturer"),
                "chemistry": _xml_child_text(elem, "Chemistry"),
                "design_wh": design_mwh / 1000.0 if design_mwh is not None and design_mwh > 0 else None,
                "full_wh": full_mwh / 1000.0 if full_mwh is not None and full_mwh > 0 else None,
                "cycles": cycles,
                "voltage_v": voltage_mv / 1000.0 if voltage_mv is not None and voltage_mv > 0 else None,
            })

    return batteries, scan_time


def _read_windows_report(force_refresh: bool = False) -> tuple[list[dict[str, Any]], str]:
    """Run `powercfg /batteryreport /xml` into a temporary directory with short caching."""
    now = time.monotonic()
    if (
        not force_refresh
        and _WIN_REPORT_CACHE["batteries"]
        and (now - _WIN_REPORT_CACHE["ts"]) < _WIN_REPORT_TTL
    ):
        return _WIN_REPORT_CACHE["batteries"], _WIN_REPORT_CACHE["scan_time"]

    if shutil.which("powercfg") is None:
        return [], ""

    try:
        with tempfile.TemporaryDirectory(prefix="battery_info_") as tmp_dir:
            report_path = os.path.join(tmp_dir, "battery-report.xml")
            subprocess.run(
                ["powercfg", "/batteryreport", "/xml", "/output", report_path],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=True,
                timeout=15,
                creationflags=_SUBPROCESS_FLAGS,
            )
            with open(report_path, "r", encoding="utf-8", errors="replace") as fh:
                batteries, scan_time = parse_windows_battery_report_xml(fh.read())
            _WIN_REPORT_CACHE["ts"] = now
            _WIN_REPORT_CACHE["batteries"] = batteries
            _WIN_REPORT_CACHE["scan_time"] = scan_time
            return batteries, scan_time
    except (OSError, subprocess.SubprocessError, ET.ParseError):
        return [], ""


def _as_list(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, dict):
        return [value]
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    return []


def _read_windows_live() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Query Win32_Battery and optional root\\wmi BatteryStatus via PowerShell."""
    shell = shutil.which("pwsh") or shutil.which("powershell")
    if shell is None:
        return [], []
    try:
        raw = subprocess.check_output(
            [shell, "-NoProfile", "-NonInteractive", "-Command", _WIN_PS_QUERY],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=15,
            creationflags=_SUBPROCESS_FLAGS,
        ).strip()
        if not raw:
            return [], []
        payload = json.loads(raw)
        return _as_list(payload.get("win32")), _as_list(payload.get("wmiStatus"))
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return [], []


def _format_win_timestamp(raw: str) -> str:
    if not raw:
        return "Just now"
    # Example: 2026-12-23T18:00:00Z -> 18:00
    match = re.search(r"T(\d{2}:\d{2})", raw)
    return f"Report {match.group(1)}" if match else raw[:16]


def build_windows_metrics(
    report_batteries: list[dict[str, Any]],
    win32_list: list[dict[str, Any]],
    wmi_list: list[dict[str, Any]],
    scan_time: str = "",
    device_name: str | None = None,
) -> dict[str, Any]:
    """Merge Windows powercfg XML + CIM/WMI readings into normalized metrics."""
    count = max(len(report_batteries), len(win32_list), len(wmi_list))
    if count == 0:
        raise RuntimeError("No battery detected on this Windows system.")

    candidates: list[str] = []
    for idx in range(count):
        rep = report_batteries[idx] if idx < len(report_batteries) else {}
        w32 = win32_list[idx] if idx < len(win32_list) else {}
        dev_id = (rep.get("id") or w32.get("DeviceID") or f"BAT{idx}").strip()
        candidates.append(dev_id)

    selected_idx = 0
    if device_name:
        target_lower = device_name.strip().lower()
        found = None
        for idx, cid in enumerate(candidates):
            rep = report_batteries[idx] if idx < len(report_batteries) else {}
            w32 = win32_list[idx] if idx < len(win32_list) else {}
            aliases = {
                cid.lower(),
                f"bat{idx}",
                str(idx),
                (rep.get("id") or "").lower(),
                (w32.get("Name") or "").lower(),
                (w32.get("DeviceID") or "").lower(),
            }
            if target_lower in aliases:
                found = idx
                break
        if found is None:
            available = ", ".join(candidates)
            raise RuntimeError(
                f"Battery '{device_name}' not found. Available: {available}"
            )
        selected_idx = found

    rep = report_batteries[selected_idx] if selected_idx < len(report_batteries) else {}
    w32 = win32_list[selected_idx] if selected_idx < len(win32_list) else {}
    wmi = wmi_list[selected_idx] if selected_idx < len(wmi_list) else {}

    percentage = _safe_float(w32.get("EstimatedChargeRemaining"))
    energy_full = rep.get("full_wh")
    energy_design = rep.get("design_wh")

    rem_mwh = _safe_float(wmi.get("RemainingCapacity"))
    energy = (
        rem_mwh / 1000.0
        if rem_mwh is not None and rem_mwh > 0
        else (energy_full * (percentage / 100.0) if energy_full is not None and percentage is not None else None)
    )

    if percentage is None and energy is not None and energy_full and energy_full > 0:
        percentage = min(100.0, (energy / energy_full) * 100.0)

    health = (
        (energy_full / energy_design) * 100.0
        if energy_full is not None and energy_design and energy_design > 0
        else None
    )
    wear = max(0.0, 100.0 - health) if health is not None else None
    loss_wh = (
        max(0.0, energy_design - energy_full)
        if energy_design is not None and energy_full is not None
        else None
    )

    # Power draw & voltage (prefer live WMI BatteryStatus, fallback to report/Win32)
    charge_mw = _safe_float(wmi.get("ChargeRate")) or 0.0
    discharge_mw = _safe_float(wmi.get("DischargeRate")) or 0.0
    if wmi:
        energy_rate = max(charge_mw, discharge_mw) / 1000.0
    else:
        energy_rate = None

    wmi_voltage_mv = _safe_float(wmi.get("Voltage"))
    w32_voltage_mv = _safe_float(w32.get("DesignVoltage"))
    if wmi_voltage_mv and wmi_voltage_mv > 0:
        voltage = wmi_voltage_mv / 1000.0
    elif w32_voltage_mv and w32_voltage_mv > 0:
        voltage = w32_voltage_mv / 1000.0
    else:
        voltage = rep.get("voltage_v")

    # Determine battery state & AC status
    status_code = _safe_int(w32.get("BatteryStatus"))
    ac_online: bool | None = None
    if isinstance(wmi.get("PowerOnline"), bool):
        ac_online = wmi["PowerOnline"]
    elif status_code in {2, 3, 6, 7, 8, 9, 11}:
        ac_online = True
    elif status_code in {1, 4, 5}:
        ac_online = False

    warning_level = "None"
    if wmi.get("Critical") is True or status_code == 5:
        warning_level = "Critical"
    elif status_code == 4:
        warning_level = "Low"

    if wmi.get("Charging") is True or status_code in {6, 7, 8, 9}:
        state = "charging"
    elif wmi.get("Discharging") is True or status_code in {1, 4, 5}:
        state = "discharging"
    elif status_code == 3 or (ac_online is True and percentage is not None and percentage >= 99):
        state = "fully-charged"
    elif status_code in {2, 11}:
        state = "pending-charge" if (percentage is not None and percentage < 99) else "fully-charged"
    else:
        state = "unknown"

    # Estimate ETA (ignore sentinel values like 71582788 or 65535)
    run_min = _safe_float(w32.get("EstimatedRunTime"))
    if run_min is not None and (run_min <= 0 or run_min >= 100000):
        run_min = None
    full_min = _safe_float(w32.get("TimeToFullCharge"))
    if full_min is not None and (full_min <= 0 or full_min >= 65535):
        full_min = None

    if state == "discharging" and run_min is None and energy and discharge_mw > 0:
        run_min = (energy / (discharge_mw / 1000.0)) * 60.0
    if state == "charging" and full_min is None and energy is not None and energy_full and charge_mw > 0:
        remaining = max(0.0, energy_full - energy)
        if remaining > 0:
            full_min = (remaining / (charge_mw / 1000.0)) * 60.0

    # Win32_Battery.Chemistry numeric code fallback if powercfg chemistry is missing
    win32_chem_map = {
        3: "Lead-acid",
        4: "NiCd",
        5: "NiMH",
        6: "Lithium-ion",
        7: "Zinc-air",
        8: "Lithium-polymer",
    }
    chem_raw = rep.get("chemistry")
    if chem_raw:
        technology = _format_chemistry(chem_raw)
    else:
        chem_code = _safe_int(w32.get("Chemistry"))
        technology = win32_chem_map.get(chem_code, "Unknown") if chem_code else "Unknown"

    device_id = (rep.get("id") or w32.get("DeviceID") or f"BAT{selected_idx}").strip()
    model = (w32.get("Name") or rep.get("id") or "Primary").strip()
    vendor = (rep.get("manufacturer") or "Unknown").strip()
    condition, health_key = _classify_health(health)
    charge_key = _classify_charge(percentage, state)

    return {
        "source": "windows",
        "device_path": device_id,
        "device": device_id,
        "vendor": vendor,
        "model": model,
        "technology": technology,
        "state": state,
        "warning_level": warning_level,
        "ac_online": ac_online,
        "percentage": percentage,
        "health": health,
        "condition": condition,
        "wear": wear,
        "loss_wh": loss_wh,
        "cycles": rep.get("cycles"),
        "energy_wh": energy,
        "energy_full_wh": energy_full,
        "energy_design_wh": energy_design,
        "energy_rate_w": energy_rate,
        "voltage_v": voltage,
        "time_to_empty": _format_eta_minutes(run_min) if state == "discharging" else None,
        "time_to_full": _format_eta_minutes(full_min) if state == "charging" else None,
        "updated": _format_win_timestamp(scan_time),
        "updated_raw": scan_time,
        "charge_color_key": charge_key,
        "health_color_key": health_key,
    }


def _collect_windows(device_name: str | None = None) -> dict[str, Any]:
    """Gather battery telemetry on Windows via powercfg XML and PowerShell CIM/WMI."""
    report_batteries, scan_time = _read_windows_report()
    win32_list, wmi_list = _read_windows_live()
    return build_windows_metrics(
        report_batteries=report_batteries,
        win32_list=win32_list,
        wmi_list=wmi_list,
        scan_time=scan_time,
        device_name=device_name,
    )


def _is_termux() -> bool:
    """Detect whether running inside Termux on Android."""
    return (
        "TERMUX_VERSION" in os.environ
        or "com.termux" in os.environ.get("PREFIX", "")
    )


def _read_sysfs_text(path: str) -> str | None:
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as fh:
            return fh.read().strip()
    except OSError:
        return None


def _classify_temp(temp_c: float | None) -> tuple[str, str]:
    if temp_c is None:
        return "Unknown", "yellow"
    if temp_c < 10:
        return "Cold", "cyan"
    if temp_c < 36:
        return "Normal", "green"
    if temp_c < 43:
        return "Warm", "yellow"
    return "Hot", "red"


def _health_key_from_label(label: str) -> str:
    low = label.lower()
    if low == "good":
        return "green"
    if low in {"overheat", "dead", "over voltage", "failure"}:
        return "red"
    if low in {"cold", "warm"}:
        return "cyan"
    return "yellow"


# ---------------------------------------------------------------------------
# Android backend (Termux:API + optional sysfs)
# ---------------------------------------------------------------------------

def parse_termux_battery_json(
    raw_json: str,
    sysfs: dict[str, str | None] | None = None,
) -> dict[str, Any]:
    """Parse `termux-battery-status` JSON output with optional sysfs enrichment."""
    data = json.loads(raw_json)
    sysfs = sysfs or {}

    percentage = _safe_float(data.get("percentage"))
    temp_c = _safe_float(data.get("temperature"))
    raw_status = str(data.get("status", "UNKNOWN")).strip().upper()
    raw_health = str(data.get("health", "UNKNOWN")).strip().upper()
    raw_plugged = str(data.get("plugged", "UNPLUGGED")).strip().upper()

    status_map = {
        "CHARGING": "charging",
        "DISCHARGING": "discharging",
        "FULL": "fully-charged",
        "NOT_CHARGING": "pending-charge",
        "UNKNOWN": "unknown",
    }
    state = status_map.get(raw_status, "unknown")

    plugged_map = {
        "UNPLUGGED": ("Battery", False),
        "PLUGGED_AC": ("AC", True),
        "PLUGGED_USB": ("USB", True),
        "PLUGGED_WIRELESS": ("Wireless", True),
    }
    power_source, ac_online = plugged_map.get(raw_plugged, ("Unknown", None))

    health_label_map = {
        "GOOD": "Good",
        "OVERHEAT": "Overheat",
        "DEAD": "Dead",
        "OVER_VOLTAGE": "Over Voltage",
        "UNSPECIFIED_FAILURE": "Failure",
        "COLD": "Cold",
        "UNKNOWN": "Unknown",
    }
    health_state = health_label_map.get(raw_health, raw_health.replace("_", " ").title())

    # Current in microamps from Termux:API (signed on many devices)
    current_ma: float | None = None
    raw_current = data.get("current")
    if isinstance(raw_current, (int, float)) and not isinstance(raw_current, bool):
        # Termux reports microamps (µA) on standard Android HALs
        current_ma = abs(float(raw_current)) / 1000.0 if abs(raw_current) >= 1000 else abs(float(raw_current))

    # Optional sysfs enrichment (available on rooted devices or permissive kernels)
    voltage_v: float | None = None
    volt_raw = _safe_float(sysfs.get("voltage_now"))
    if volt_raw and volt_raw > 0:
        voltage_v = volt_raw / 1_000_000.0 if volt_raw > 100_000 else volt_raw / 1000.0

    cycles = _safe_int(sysfs.get("cycle_count"))
    technology = _format_chemistry(sysfs.get("technology"))

    energy_full_wh: float | None = None
    energy_design_wh: float | None = None
    health_pct: float | None = None
    wear_pct: float | None = None
    loss_wh: float | None = None

    c_full = _safe_float(sysfs.get("charge_full"))
    c_design = _safe_float(sysfs.get("charge_full_design"))
    if c_full and c_design and c_design > 0:
        health_pct = (c_full / c_design) * 100.0
        wear_pct = max(0.0, 100.0 - health_pct)
        if voltage_v:
            # µAh -> Wh via nominal voltage
            scale = 1_000_000.0 if c_design > 100_000 else 1000.0
            energy_full_wh = (c_full / scale) * voltage_v
            energy_design_wh = (c_design / scale) * voltage_v
            loss_wh = max(0.0, energy_design_wh - energy_full_wh)

    energy_rate_w = (
        (voltage_v * (current_ma / 1000.0))
        if voltage_v is not None and current_ma is not None and current_ma > 0
        else None
    )

    condition = _classify_health(health_pct)[0] if health_pct is not None else health_state
    health_key = (
        _classify_health(health_pct)[1]
        if health_pct is not None
        else _health_key_from_label(health_state)
    )
    warning_level = (
        "Critical" if raw_health in {"OVERHEAT", "DEAD", "OVER_VOLTAGE"}
        else "Low" if (percentage is not None and percentage <= 15 and state == "discharging")
        else "None"
    )

    return {
        "source": "termux",
        "device_path": "termux-battery-status",
        "device": "Battery",
        "vendor": "Android",
        "model": "Termux",
        "technology": technology,
        "state": state,
        "power_source": power_source,
        "health_state": health_state,
        "temperature_c": temp_c,
        "current_ma": current_ma,
        "charge_counter_mah": None,
        "warning_level": warning_level,
        "ac_online": ac_online,
        "percentage": percentage,
        "health": health_pct,
        "condition": condition,
        "wear": wear_pct,
        "loss_wh": loss_wh,
        "cycles": cycles,
        "energy_wh": None,
        "energy_full_wh": energy_full_wh,
        "energy_design_wh": energy_design_wh,
        "energy_rate_w": energy_rate_w,
        "voltage_v": voltage_v,
        "time_to_empty": None,
        "time_to_full": None,
        "updated": "Just now",
        "updated_raw": "",
        "charge_color_key": _classify_charge(percentage, state),
        "health_color_key": health_key,
    }


def _collect_termux() -> dict[str, Any]:
    """Gather battery telemetry inside Termux using `termux-battery-status`."""
    if shutil.which("termux-battery-status") is None:
        raise RuntimeError(
            "termux-battery-status not found. Install it in Termux:\n"
            "  pkg install termux-api\n"
            "And install the Termux:API app from F-Droid:\n"
            "  https://f-droid.org/en/packages/com.termux.api/"
        )
    try:
        raw = subprocess.check_output(
            ["termux-battery-status"],
            text=True,
            stderr=subprocess.PIPE,
            timeout=8,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            "termux-battery-status timed out. Make sure the Termux:API Android "
            "app is installed from the same source as Termux (F-Droid recommended) "
            "and battery optimization is disabled for it."
        ) from exc
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or "").strip() or str(exc)
        raise RuntimeError(f"termux-battery-status failed: {detail}") from exc

    base = "/sys/class/power_supply/battery"
    sysfs = {
        "cycle_count": _read_sysfs_text(f"{base}/cycle_count"),
        "voltage_now": _read_sysfs_text(f"{base}/voltage_now"),
        "charge_full": _read_sysfs_text(f"{base}/charge_full"),
        "charge_full_design": _read_sysfs_text(f"{base}/charge_full_design"),
        "technology": _read_sysfs_text(f"{base}/technology"),
    }
    return parse_termux_battery_json(raw, sysfs)


# ---------------------------------------------------------------------------
# Android via ADB backend (`battery-info --adb`)
# ---------------------------------------------------------------------------

def parse_dumpsys_battery(
    output: str,
    vendor: str = "Android",
    model: str = "Device",
    serial: str = "ADB",
) -> dict[str, Any]:
    """Parse `adb shell dumpsys battery` output into normalized metrics."""
    kv: dict[str, str] = {}
    for line in output.splitlines():
        match = re.match(r"^\s*([A-Za-z][A-Za-z0-9 _-]*?):\s*(.*)$", line)
        if match:
            kv[match.group(1).strip().lower()] = match.group(2).strip()

    if "level" not in kv and "status" not in kv:
        raise RuntimeError("Could not parse battery info from `adb shell dumpsys battery`.")

    level = _safe_float(kv.get("level"))
    scale = _safe_float(kv.get("scale")) or 100.0
    percentage = round((level / scale) * 100.0, 2) if level is not None and scale > 0 else None

    status_code = _safe_int(kv.get("status"))
    status_map = {
        2: "charging",
        3: "discharging",
        4: "pending-charge",
        5: "fully-charged",
    }
    state = status_map.get(status_code or 0, "unknown")

    health_code = _safe_int(kv.get("health"))
    health_map = {
        2: "Good",
        3: "Overheat",
        4: "Dead",
        5: "Over Voltage",
        6: "Failure",
        7: "Cold",
    }
    health_state = health_map.get(health_code or 0, "Unknown")

    ac_powered = kv.get("ac powered", "").lower() == "true"
    usb_powered = kv.get("usb powered", "").lower() == "true"
    wireless_powered = kv.get("wireless powered", "").lower() == "true"
    dock_powered = kv.get("dock powered", "").lower() == "true"

    if ac_powered:
        power_source, ac_online = "AC", True
    elif wireless_powered:
        power_source, ac_online = "Wireless", True
    elif usb_powered:
        power_source, ac_online = "USB", True
    elif dock_powered:
        power_source, ac_online = "Dock", True
    else:
        power_source, ac_online = "Battery", False

    raw_volt = _safe_float(kv.get("voltage"))
    voltage_v = None
    if raw_volt is not None and raw_volt > 0:
        voltage_v = raw_volt / 1000.0 if raw_volt > 100 else raw_volt

    raw_temp = _safe_float(kv.get("temperature"))
    temp_c = (raw_temp / 10.0) if raw_temp is not None else None

    raw_counter = _safe_float(kv.get("charge counter"))
    charge_counter_mah = (
        raw_counter / 1000.0
        if raw_counter is not None and raw_counter > 0
        else None
    )

    cycles = _safe_int(kv.get("cycle count"))
    technology = _format_chemistry(kv.get("technology"))
    warning_level = (
        "Critical" if health_code in {3, 4, 5}
        else "Low" if (percentage is not None and percentage <= 15 and state == "discharging")
        else "None"
    )

    return {
        "source": "adb",
        "device_path": serial,
        "device": serial,
        "vendor": vendor or "Android",
        "model": model or "Device",
        "technology": technology,
        "state": state,
        "power_source": power_source,
        "health_state": health_state,
        "temperature_c": temp_c,
        "current_ma": None,
        "charge_counter_mah": charge_counter_mah,
        "warning_level": warning_level,
        "ac_online": ac_online,
        "percentage": percentage,
        "health": None,
        "condition": health_state,
        "wear": None,
        "loss_wh": None,
        "cycles": cycles,
        "energy_wh": None,
        "energy_full_wh": None,
        "energy_design_wh": None,
        "energy_rate_w": None,
        "voltage_v": voltage_v,
        "time_to_empty": None,
        "time_to_full": None,
        "updated": "Just now",
        "updated_raw": "",
        "charge_color_key": _classify_charge(percentage, state),
        "health_color_key": _health_key_from_label(health_state),
    }


def _collect_adb(serial: str | None = None) -> dict[str, Any]:
    """Gather battery telemetry from a connected Android phone via ADB."""
    if shutil.which("adb") is None:
        raise RuntimeError(
            "adb is not installed. Install Android platform-tools:\n"
            "  Debian/Ubuntu: sudo apt install adb\n"
            "  Windows:       winget install Google.PlatformTools"
        )

    base_cmd = ["adb"]
    if serial:
        if not re.match(r"^[A-Za-z0-9._:-]+$", serial) or serial.startswith("-"):
            raise RuntimeError(
                f"Invalid ADB device serial '{serial}'."
            )
        base_cmd.extend(["-s", serial])

    try:
        output = subprocess.check_output(
            [*base_cmd, "shell", "dumpsys", "battery"],
            text=True,
            stderr=subprocess.PIPE,
            timeout=10,
            creationflags=_SUBPROCESS_FLAGS,
        )
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or "").strip() or str(exc)
        raise RuntimeError(
            f"adb failed: {detail}\n"
            "Ensure USB Debugging is enabled and the phone is authorized."
        ) from exc

    vendor = "Android"
    model = "Device"
    dev_label = serial or "ADB"
    try:
        vendor_out = subprocess.check_output(
            [*base_cmd, "shell", "getprop", "ro.product.manufacturer"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=5,
            creationflags=_SUBPROCESS_FLAGS,
        ).strip()
        model_out = subprocess.check_output(
            [*base_cmd, "shell", "getprop", "ro.product.model"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=5,
            creationflags=_SUBPROCESS_FLAGS,
        ).strip()
        if vendor_out:
            vendor = vendor_out.capitalize() if vendor_out.islower() else vendor_out
        if model_out:
            model = model_out
    except (OSError, subprocess.SubprocessError):
        pass

    return parse_dumpsys_battery(output, vendor=vendor, model=model, serial=dev_label)


def collect_metrics(device_name: str | None = None, use_adb: bool = False) -> dict[str, Any]:
    """Dispatch battery telemetry collection for the current operating system."""
    if use_adb:
        return _collect_adb(device_name)
    if os.name == "nt":
        return _collect_windows(device_name)
    if _is_termux():
        return _collect_termux()
    if shutil.which("upower") is None and shutil.which("termux-battery-status") is not None:
        return _collect_termux()
    return _collect_linux(device_name)


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------

def status_meta(state: str) -> tuple[str, str, str]:
    """Return (glyph, label, color_hex) for a battery state."""
    mapping = {
        "charging": ("⚡", "Charging", THEME["cyan"]),
        "discharging": ("●", "Discharging", THEME["yellow"]),
        "fully-charged": ("●", "Fully Charged", THEME["green"]),
        "pending-charge": ("◐", "Pending Charge", THEME["accent"]),
        "pending-discharge": ("◐", "Pending Discharge", THEME["yellow"]),
        "empty": ("○", "Empty", THEME["red"]),
    }
    if state in mapping:
        return mapping[state]
    return ("●", state.replace("-", " ").title(), THEME["muted"])


def gradient_bar(value: float | None, width: int, palette_key: str) -> Text:
    """Render a sleek horizontal gradient gauge bar."""
    bar_text = Text()
    if value is None:
        bar_text.append("─" * width, style=THEME["track"])
        return bar_text

    clamped = max(0.0, min(100.0, value))
    filled = round((clamped / 100.0) * width)
    start_rgb, end_rgb = GRADIENTS.get(palette_key, GRADIENTS["cyan"])

    for i in range(filled):
        t = i / max(1, filled - 1)
        r = round(start_rgb[0] + (end_rgb[0] - start_rgb[0]) * t)
        g = round(start_rgb[1] + (end_rgb[1] - start_rgb[1]) * t)
        b = round(start_rgb[2] + (end_rgb[2] - start_rgb[2]) * t)
        bar_text.append("━", style=f"rgb({r},{g},{b})")

    if filled < width:
        bar_text.append("─" * (width - filled), style=THEME["track"])
    return bar_text


def kpi_card(label: str, value: str, subtitle: str, accent_hex: str) -> Panel:
    """Build a crisp rounded KPI metric card."""
    body = Text(no_wrap=True, overflow="ellipsis")
    body.append(label.upper(), style=f"bold {THEME['muted']}")
    body.append("\n")
    body.append(value, style=f"bold {accent_hex}")
    body.append("\n")
    body.append(subtitle, style=THEME["dim"])
    return Panel(
        body,
        box=box.ROUNDED,
        border_style=THEME["border"],
        padding=(0, 1),
    )


def kv_table(rows: list[tuple[str, str, str]]) -> Table:
    """Build a compact two-column key/value table."""
    table = Table.grid(expand=True, padding=(0, 1))
    table.add_column(style=THEME["muted"], no_wrap=True)
    table.add_column(justify="right", no_wrap=True, overflow="ellipsis")
    for label, value, value_style in rows:
        table.add_row(label, Text(value, style=value_style))
    return table


def _eta_summary(m: dict[str, Any]) -> str:
    """Short contextual subtitle for charge status."""
    state = m["state"]
    if state == "charging":
        return f"{m['time_to_full']} to full" if m["time_to_full"] else "Charging on AC"
    if state == "discharging":
        return f"{m['time_to_empty']} left" if m["time_to_empty"] else "On battery"
    if state == "fully-charged":
        return "On AC power" if m["ac_online"] else "Ready"
    if state == "pending-charge":
        return "Waiting to charge"
    return state.replace("-", " ").title()


def _wear_color(wear: float | None) -> str:
    if wear is None:
        return THEME["muted"]
    if wear < 15:
        return THEME["green"]
    if wear < 30:
        return THEME["yellow"]
    return THEME["red"]


def render_dashboard(m: dict[str, Any], width: int) -> Constrain:
    """Compose the full modern terminal dashboard."""
    inner_width = max(36, min(width, MAX_DASHBOARD_WIDTH))
    wide = inner_width >= 72
    tiny = inner_width < 48
    is_android = m.get("source") in {"termux", "adb"}
    glyph, status_label, status_color = status_meta(m["state"])

    # 1. Clean borderless header bar
    header = Table.grid(expand=True)
    header.add_column(ratio=1)
    header.add_column(justify="right", no_wrap=True)

    title = Text()
    title.append("battery-info", style=f"bold {THEME['text']}")
    if not tiny:
        title.append("  ", style="")
        title.append(f"{m['device']} · {m['vendor']} {m['model']}", style=THEME["muted"])

    pill = Text()
    pill.append(f"{glyph} ", style=f"bold {status_color}")
    pill.append(status_label, style=f"bold {status_color}")

    header.add_row(title, pill)

    header_parts: list[Any] = [header]
    if tiny:
        header_parts.append(
            Text(f"{m['vendor']} {m['model']} · {m['device']}", style=THEME["muted"], no_wrap=True, overflow="ellipsis")
        )
    header_parts.append(Text("─" * inner_width, style=THEME["border"]))
    header_parts.append(Text(""))

    # 2. KPI metric cards
    charge_val = f"{m['percentage']:.0f}%" if m["percentage"] is not None else "N/A"
    charge_accent = THEME[m["charge_color_key"]]
    health_accent = THEME[m["health_color_key"]]

    if is_android:
        health_val = f"{m['health']:.1f}%" if m["health"] is not None else (m.get("health_state") or "N/A")
        health_sub = f"{m['condition']} condition" if m["health"] is not None else "Android status"
        temp_c = m.get("temperature_c")
        temp_label, temp_key = _classify_temp(temp_c)
        temp_val = f"{temp_c:.1f}°C" if temp_c is not None else "N/A"
        power_src = m.get("power_source") or "Battery"
        charge_sub = f"via {power_src}" if m["ac_online"] else _eta_summary(m)

        if m["cycles"] is not None:
            fourth_card = kpi_card("Cycles", str(m["cycles"]), "charge cycles", THEME["purple"])
        elif m["voltage_v"] is not None:
            fourth_card = kpi_card("Voltage", f"{m['voltage_v']:.2f} V", "battery volt", THEME["purple"])
        elif m.get("current_ma") is not None:
            fourth_card = kpi_card("Current", f"{m['current_ma']:.0f} mA", "live draw", THEME["purple"])
        else:
            fourth_card = kpi_card("Power", power_src, "input source", THEME["purple"])

        cards = [
            kpi_card("Charge", charge_val, charge_sub, charge_accent),
            kpi_card("Health", health_val, health_sub, health_accent),
            kpi_card("Temp", temp_val, temp_label, THEME[temp_key]),
            fourth_card,
        ]
    else:
        health_val = f"{m['health']:.1f}%" if m["health"] is not None else "N/A"
        cycles_val = str(m["cycles"]) if m["cycles"] is not None else "N/A"
        wear_val = f"{m['wear']:.1f}%" if m["wear"] is not None else "N/A"
        wear_accent = _wear_color(m["wear"])
        wear_sub = f"-{m['loss_wh']:.1f} Wh lost" if m["loss_wh"] is not None else "degradation"
        cards = [
            kpi_card("Charge", charge_val, _eta_summary(m), charge_accent),
            kpi_card("Health", health_val, f"{m['condition']} condition", health_accent),
            kpi_card("Cycles", cycles_val, "charge cycles", THEME["purple"]),
            kpi_card("Wear", wear_val, wear_sub, wear_accent),
        ]

    if wide:
        kpi_grid = Table.grid(expand=True, padding=(0, 1))
        for _ in range(4):
            kpi_grid.add_column(ratio=1)
        kpi_grid.add_row(*cards)
    else:
        kpi_grid = Table.grid(expand=True, padding=(0, 1))
        kpi_grid.add_column(ratio=1)
        kpi_grid.add_column(ratio=1)
        kpi_grid.add_row(cards[0], cards[1])
        kpi_grid.add_row(cards[2], cards[3])

    # 3. Sleek energy & health/temperature gauge panel
    bar_width = max(10, inner_width - (39 if wide else 23))
    gauges = Table.grid(expand=True, padding=(0, 1))
    gauges.add_column(width=7, no_wrap=True)
    gauges.add_column(ratio=1, no_wrap=True)
    gauges.add_column(width=7 if is_android and m["health"] is None else 6, justify="right", no_wrap=True)
    if wide:
        gauges.add_column(width=15, justify="right", style=THEME["muted"], no_wrap=True)

    charge_detail = (
        f"{m['energy_wh']:.1f} / {m['energy_full_wh']:.1f} Wh"
        if m["energy_wh"] is not None and m["energy_full_wh"] is not None
        else (f"{m['charge_counter_mah']:.0f} mAh" if m.get("charge_counter_mah") else "N/A")
    )
    charge_row = [
        Text("Charge", style=f"bold {THEME['text']}"),
        gradient_bar(m["percentage"], bar_width, m["charge_color_key"]),
        Text(charge_val, style=f"bold {charge_accent}"),
    ]
    if wide:
        charge_row.append(charge_detail)
    gauges.add_row(*charge_row)

    if is_android and m["health"] is None:
        temp_c = m.get("temperature_c")
        temp_label, temp_key = _classify_temp(temp_c)
        temp_pct = max(0.0, min(100.0, (temp_c / 60.0) * 100.0)) if temp_c is not None else None
        temp_val = f"{temp_c:.1f}°C" if temp_c is not None else "N/A"
        second_row = [
            Text("Temp", style=f"bold {THEME['text']}"),
            gradient_bar(temp_pct, bar_width, temp_key),
            Text(temp_val, style=f"bold {THEME[temp_key]}"),
        ]
        if wide:
            second_row.append(f"{temp_label} (0-60°C)")
        gauges.add_row(*second_row)
    else:
        health_detail = (
            f"{m['energy_full_wh']:.1f} / {m['energy_design_wh']:.1f} Wh"
            if m["energy_full_wh"] is not None and m["energy_design_wh"] is not None
            else "N/A"
        )
        health_row = [
            Text("Health", style=f"bold {THEME['text']}"),
            gradient_bar(m["health"], bar_width, m["health_color_key"]),
            Text(f"{m['health']:.1f}%" if m["health"] is not None else "N/A", style=f"bold {health_accent}"),
        ]
        if wide:
            health_row.append(health_detail)
        gauges.add_row(*health_row)

    gauge_panel = Panel(
        gauges,
        title=f"[bold {THEME['accent']}]Energy Overview[/]",
        title_align="left",
        box=box.ROUNDED,
        border_style=THEME["border"],
        padding=(0, 1),
    )

    # 4. Power & Device detail panels
    warn_style = (
        THEME["green"] if m["warning_level"].lower() == "none"
        else f"bold {THEME['yellow']}" if m["warning_level"].lower() == "low"
        else f"bold {THEME['red']}"
    )

    if is_android:
        power_src = m.get("power_source") or "Battery"
        temp_c = m.get("temperature_c")
        _, temp_key = _classify_temp(temp_c)
        current_ma = m.get("current_ma")
        charge_mah = m.get("charge_counter_mah")

        power_rows = [
            ("Power Source", power_src, f"bold {THEME['green']}" if m["ac_online"] else THEME["muted"]),
            ("Temperature", f"{temp_c:.1f} °C" if temp_c is not None else "N/A", THEME[temp_key] if temp_c is not None else THEME["muted"]),
            ("Voltage", f"{m['voltage_v']:.2f} V" if m["voltage_v"] is not None else "N/A", THEME["text"]),
            (
                "Current" if current_ma is not None or charge_mah is None else "Charge Left",
                f"{current_ma:.0f} mA" if current_ma is not None else (f"{charge_mah:.0f} mAh" if charge_mah is not None else "N/A"),
                THEME["text"],
            ),
            ("Power Draw", f"{m['energy_rate_w']:.2f} W" if m["energy_rate_w"] is not None else "N/A", THEME["text"]),
            ("Warning", m["warning_level"], warn_style),
        ]

        device_rows = [
            ("Source", "Termux:API" if m["source"] == "termux" else "ADB", THEME["cyan"]),
            ("Vendor", m["vendor"], THEME["text"]),
            ("Model", m["model"], THEME["text"]),
            ("Health State", m.get("health_state") or m["condition"], THEME[m["health_color_key"]]),
            ("Technology", m["technology"], THEME["text"]),
            ("Cycles", str(m["cycles"]) if m["cycles"] is not None else "N/A", THEME["text"]),
        ]
        power_title = "Power & Thermal"
    else:
        ac_text = (
            "Connected" if m["ac_online"] is True
            else "Disconnected" if m["ac_online"] is False
            else "Unknown"
        )
        ac_style = (
            f"bold {THEME['green']}" if m["ac_online"] is True
            else f"{THEME['muted']}"
        )
        power_rows = [
            (
                "Current Energy",
                f"{m['energy_wh']:.2f} Wh" if m["energy_wh"] is not None else "N/A",
                THEME["text"],
            ),
            (
                "Full Capacity",
                f"{m['energy_full_wh']:.2f} Wh" if m["energy_full_wh"] is not None else "N/A",
                THEME["text"],
            ),
            (
                "Design Capacity",
                f"{m['energy_design_wh']:.2f} Wh" if m["energy_design_wh"] is not None else "N/A",
                THEME["text"],
            ),
            (
                "Voltage",
                f"{m['voltage_v']:.2f} V" if m["voltage_v"] is not None else "N/A",
                THEME["text"],
            ),
            (
                "Power Draw",
                f"{m['energy_rate_w']:.2f} W" if m["energy_rate_w"] is not None else "N/A",
                THEME["yellow"] if (m["energy_rate_w"] or 0) > 0 else THEME["text"],
            ),
            ("AC Adapter", ac_text, ac_style),
        ]
        device_rows = [
            ("Vendor", m["vendor"], THEME["text"]),
            ("Model", m["model"], THEME["text"]),
            ("Device", m["device"], THEME["text"]),
            ("Technology", m["technology"], THEME["text"]),
            ("Warning", m["warning_level"], warn_style),
            ("Updated", m["updated"], THEME["muted"]),
        ]
        power_title = "Power & Capacity"

    power_panel = Panel(
        kv_table(power_rows),
        title=f"[bold {THEME['cyan']}]{power_title}[/]",
        title_align="left",
        box=box.ROUNDED,
        border_style=THEME["border"],
        padding=(0, 1),
    )
    device_panel = Panel(
        kv_table(device_rows),
        title=f"[bold {THEME['purple']}]Device Details[/]",
        title_align="left",
        box=box.ROUNDED,
        border_style=THEME["border"],
        padding=(0, 1),
    )

    if wide:
        details_grid = Table.grid(expand=True, padding=(0, 1))
        details_grid.add_column(ratio=1)
        details_grid.add_column(ratio=1)
        details_grid.add_row(power_panel, device_panel)
    else:
        details_grid = Group(power_panel, device_panel)

    # 5. Subtle footer with clickable developer link
    author_text = Text()
    if not tiny:
        author_text.append(f"{__author__} · ", style=THEME["dim"])
    website_label = re.sub(r"^https?://", "", __website__).rstrip("/")
    author_text.append(
        website_label,
        style=f"{THEME['muted']} link {__website__}",
    )

    if inner_width >= 76:
        hints = f"v{__version__} · --watch --compact --json"
    elif inner_width >= 50:
        hints = f"v{__version__} · --help"
    else:
        hints = f"v{__version__}"

    footer = Table.grid(expand=True)
    footer.add_column(ratio=1, no_wrap=True)
    footer.add_column(justify="right", no_wrap=True)
    footer.add_row(author_text, Text(hints, style=THEME["dim"]))

    return Constrain(
        Group(
            *header_parts,
            kpi_grid,
            gauge_panel,
            details_grid,
            footer,
        ),
        width=inner_width,
    )


def render_compact(m: dict[str, Any]) -> Text:
    """Render a sleek single-line battery summary."""
    glyph, status_label, status_color = status_meta(m["state"])
    line = Text()
    line.append(m["device"], style=f"bold {THEME['text']}")
    line.append("  ")
    if m["percentage"] is not None:
        line.append(
            f"{m['percentage']:.0f}%",
            style=f"bold {THEME[m['charge_color_key']]}",
        )
    else:
        line.append("N/A", style=THEME["muted"])
    line.append(f"  {glyph} {status_label}", style=status_color)
    if m["health"] is not None:
        line.append("  ·  ", style=THEME["dim"])
        line.append(
            f"{m['health']:.1f}% health",
            style=THEME[m["health_color_key"]],
        )
    elif m.get("temperature_c") is not None:
        _, temp_key = _classify_temp(m["temperature_c"])
        line.append("  ·  ", style=THEME["dim"])
        line.append(f"{m['temperature_c']:.1f}°C", style=THEME[temp_key])
    if m["cycles"] is not None:
        line.append("  ·  ", style=THEME["dim"])
        line.append(f"{m['cycles']} cycles", style=THEME["muted"])
    eta = _eta_summary(m)
    if eta and m["state"] in {"charging", "discharging"}:
        line.append("  ·  ", style=THEME["dim"])
        line.append(eta, style=THEME["muted"])
    return line


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="battery-info",
        description=(
            "Modern terminal battery health and power dashboard for "
            "Linux (UPower), Windows (powercfg / WMI), and Android (Termux / ADB)."
        ),
        epilog=f"Developed by {__author__} ({__website__})",
    )
    parser.add_argument(
        "--adb",
        action="store_true",
        help="read battery info from a connected Android device via ADB",
    )
    parser.add_argument(
        "-w", "--watch",
        action="store_true",
        help="continuously refresh the dashboard in real time",
    )
    parser.add_argument(
        "-i", "--interval",
        type=float,
        default=2.0,
        metavar="SEC",
        help="refresh interval in seconds for --watch mode (default: 2.0)",
    )
    parser.add_argument(
        "-d", "--device",
        metavar="NAME",
        help="battery device name (e.g. BAT0, BAT1)",
    )
    parser.add_argument(
        "-c", "--compact",
        action="store_true",
        help="print a concise one-line summary",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="output battery metrics as JSON",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="disable colored terminal output",
    )
    parser.add_argument(
        "-v", "--version",
        action="version",
        version=f"%(prog)s {__version__} — {__author__} ({__website__})",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    args = build_parser().parse_args(argv)
    if args.interval <= 0:
        print("Error: --interval must be greater than 0.", file=sys.stderr)
        return 2

    console = Console(no_color=args.no_color)
    display_width = max(36, min(console.size.width, MAX_DASHBOARD_WIDTH))

    try:
        if args.json:
            metrics = collect_metrics(args.device, use_adb=args.adb)
            output = {
                k: v for k, v in metrics.items()
                if not k.endswith("_color_key")
            }
            print(json.dumps(output, indent=2))
            return 0

        if args.compact:
            console.print(render_compact(collect_metrics(args.device, use_adb=args.adb)))
            return 0

        if args.watch:
            with Live(
                render_dashboard(collect_metrics(args.device, use_adb=args.adb), display_width),
                console=console,
                screen=True,
                auto_refresh=False,
            ) as live:
                while True:
                    time.sleep(args.interval)
                    display_width = max(36, min(console.size.width, MAX_DASHBOARD_WIDTH))
                    live.update(
                        render_dashboard(collect_metrics(args.device, use_adb=args.adb), display_width),
                        refresh=True,
                    )
        else:
            console.print(render_dashboard(collect_metrics(args.device, use_adb=args.adb), display_width))
            return 0

    except KeyboardInterrupt:
        return 0
    except Exception as exc:  # noqa: BLE001
        console.print(f"[bold {THEME['red']}]error:[/] {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
