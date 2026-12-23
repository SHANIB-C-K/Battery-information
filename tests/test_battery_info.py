"""Unit tests for cross-platform battery_info parsers and rendering."""

from __future__ import annotations

import unittest
from rich.console import Console

import battery_info

SAMPLE_WIN_XML = """<?xml version="1.0" encoding="utf-8"?>
<BatteryReport xmlns="http://schemas.microsoft.com/battery/2012">
  <ReportInformation>
    <ScanTime>2026-12-23T18:00:00Z</ScanTime>
  </ReportInformation>
  <Batteries>
    <Battery>
      <Id>BAT0</Id>
      <Manufacturer>HP</Manufacturer>
      <Chemistry>LION</Chemistry>
      <DesignCapacity>41040</DesignCapacity>
      <FullChargeCapacity>35898</FullChargeCapacity>
      <CycleCount>61</CycleCount>
      <DesignVoltage>11550</DesignVoltage>
    </Battery>
  </Batteries>
</BatteryReport>
"""

SAMPLE_UPOWER = """
  native-path:          BAT0
  vendor:               HP
  model:                Primary
  updated:              Wednesday 23 December 2026 05:54:34 PM (12 seconds ago)
  battery
    state:               discharging
    warning-level:       none
    energy:              15.1 Wh
    energy-full:         35.898 Wh
    energy-full-design:  41.04 Wh
    energy-rate:         6.2 W
    voltage:             11.8 V
    time to empty:       2.4 hours
    charge-cycles:       61
    percentage:          42%
    technology:          lithium-ion
"""


class TestBatteryInfoParsers(unittest.TestCase):
    def test_parse_upower_multiword_keys(self) -> None:
        data = battery_info.parse_upower_block(SAMPLE_UPOWER)
        self.assertEqual(data["time to empty"], "2.4 hours")
        self.assertEqual(battery_info.format_eta(data["time to empty"]), "2h 24m")
        self.assertEqual(battery_info.format_relative_updated(data["updated"]), "12s ago")

    def test_parse_windows_xml(self) -> None:
        batteries, scan_time = battery_info.parse_windows_battery_report_xml(SAMPLE_WIN_XML)
        self.assertEqual(scan_time, "2026-12-23T18:00:00Z")
        self.assertEqual(len(batteries), 1)
        bat = batteries[0]
        self.assertEqual(bat["id"], "BAT0")
        self.assertEqual(bat["manufacturer"], "HP")
        self.assertEqual(bat["chemistry"], "LION")
        self.assertAlmostEqual(bat["design_wh"], 41.04, places=3)
        self.assertAlmostEqual(bat["full_wh"], 35.898, places=3)
        self.assertEqual(bat["cycles"], 61)
        self.assertAlmostEqual(bat["voltage_v"], 11.55, places=3)

    def test_build_windows_metrics_discharging(self) -> None:
        batteries, scan_time = battery_info.parse_windows_battery_report_xml(SAMPLE_WIN_XML)
        win32 = [{
            "DeviceID": "BAT0",
            "Name": "Primary",
            "EstimatedChargeRemaining": 42,
            "BatteryStatus": 1,
            "EstimatedRunTime": 144,
            "TimeToFullCharge": 65535,
            "DesignVoltage": 11550,
            "Chemistry": 6,
        }]
        wmi = [{
            "PowerOnline": False,
            "Charging": False,
            "Discharging": True,
            "Critical": False,
            "Voltage": 11800,
            "RemainingCapacity": 15077,
            "ChargeRate": 0,
            "DischargeRate": 6200,
        }]
        metrics = battery_info.build_windows_metrics(batteries, win32, wmi, scan_time)
        self.assertEqual(metrics["source"], "windows")
        self.assertEqual(metrics["state"], "discharging")
        self.assertFalse(metrics["ac_online"])
        self.assertEqual(metrics["percentage"], 42.0)
        self.assertEqual(metrics["technology"], "Lithium-ion")
        self.assertEqual(metrics["time_to_empty"], "2h 24m")
        self.assertIsNone(metrics["time_to_full"])
        self.assertAlmostEqual(metrics["energy_rate_w"], 6.2, places=2)
        self.assertAlmostEqual(metrics["voltage_v"], 11.8, places=2)
        self.assertAlmostEqual(metrics["health"], 87.47, places=1)
        self.assertEqual(metrics["cycles"], 61)

        # Render both 60 and 80 cols cleanly with developer link
        for width in (60, 80):
            console = Console(no_color=True)
            with console.capture() as cap:
                console.print(battery_info.render_dashboard(metrics, width))
            out = cap.get()
            self.assertIn("shanibck.futurinx.com", out)
            self.assertLessEqual(max(len(line) for line in out.splitlines()), width)

    def test_build_windows_metrics_fallback_without_wmi(self) -> None:
        batteries, scan_time = battery_info.parse_windows_battery_report_xml(SAMPLE_WIN_XML)
        win32 = [{
            "DeviceID": "BAT0",
            "Name": "Primary",
            "EstimatedChargeRemaining": 100,
            "BatteryStatus": 2,
            "EstimatedRunTime": 71582788,
            "DesignVoltage": 11550,
            "Chemistry": 6,
        }]
        metrics = battery_info.build_windows_metrics(batteries, win32, [], scan_time)
        self.assertEqual(metrics["state"], "fully-charged")
        self.assertTrue(metrics["ac_online"])
        self.assertIsNone(metrics["time_to_empty"])
        self.assertIsNone(metrics["energy_rate_w"])
        self.assertAlmostEqual(metrics["energy_wh"], 35.898, places=3)

    def test_build_windows_metrics_no_battery_raises(self) -> None:
        with self.assertRaises(RuntimeError):
            battery_info.build_windows_metrics([], [], [])

    def test_parse_termux_battery_json_and_narrow_phone_render(self) -> None:
        raw = """{
            "health": "GOOD",
            "percentage": 78,
            "plugged": "PLUGGED_AC",
            "status": "CHARGING",
            "temperature": 33.4,
            "current": -1450000
        }"""
        metrics = battery_info.parse_termux_battery_json(raw)
        self.assertEqual(metrics["source"], "termux")
        self.assertEqual(metrics["percentage"], 78.0)
        self.assertEqual(metrics["state"], "charging")
        self.assertEqual(metrics["power_source"], "AC")
        self.assertTrue(metrics["ac_online"])
        self.assertEqual(metrics["health_state"], "Good")
        self.assertAlmostEqual(metrics["temperature_c"], 33.4, places=1)
        self.assertAlmostEqual(metrics["current_ma"], 1450.0, places=1)

        # Phone screen narrow widths (42 and 80 cols)
        for width in (42, 80):
            console = Console(no_color=True)
            with console.capture() as cap:
                console.print(battery_info.render_dashboard(metrics, width))
            out = cap.get()
            self.assertIn("shanibck.futurinx.com", out)
            self.assertLessEqual(max(len(line) for line in out.splitlines()), width)

    def test_parse_termux_with_sysfs_enrichment(self) -> None:
        raw = """{
            "health": "GOOD",
            "percentage": 64,
            "plugged": "UNPLUGGED",
            "status": "DISCHARGING",
            "temperature": 29.8,
            "current": 420000
        }"""
        sysfs = {
            "cycle_count": "214",
            "voltage_now": "3920000",
            "charge_full": "4500000",
            "charge_full_design": "5000000",
            "technology": "Li-poly",
        }
        metrics = battery_info.parse_termux_battery_json(raw, sysfs)
        self.assertEqual(metrics["cycles"], 214)
        self.assertAlmostEqual(metrics["voltage_v"], 3.92, places=2)
        self.assertAlmostEqual(metrics["health"], 90.0, places=1)
        self.assertEqual(metrics["condition"], "Good")

    def test_parse_dumpsys_battery(self) -> None:
        sample = """
Current Battery Service state:
  AC powered: false
  USB powered: true
  Wireless powered: false
  status: 2
  health: 2
  present: true
  level: 55
  scale: 100
  voltage: 4050
  temperature: 312
  technology: Li-ion
  Charge counter: 2450000
  Cycle count: 88
"""
        metrics = battery_info.parse_dumpsys_battery(
            sample, vendor="Google", model="Pixel 8", serial="ABC123"
        )
        self.assertEqual(metrics["source"], "adb")
        self.assertEqual(metrics["vendor"], "Google")
        self.assertEqual(metrics["model"], "Pixel 8")
        self.assertEqual(metrics["power_source"], "USB")
        self.assertEqual(metrics["state"], "charging")
        self.assertEqual(metrics["percentage"], 55.0)
        self.assertAlmostEqual(metrics["voltage_v"], 4.05, places=2)
        self.assertAlmostEqual(metrics["temperature_c"], 31.2, places=1)
        self.assertAlmostEqual(metrics["charge_counter_mah"], 2450.0, places=1)
        self.assertEqual(metrics["cycles"], 88)

    def test_adb_rejects_invalid_serial(self) -> None:
        from unittest.mock import patch
        with patch("shutil.which", return_value="/usr/bin/adb"):
            for bad_serial in ("-e", "abc;id", "phone$(whoami)", "a b"):
                with self.assertRaises(RuntimeError):
                    battery_info._collect_adb(bad_serial)


if __name__ == "__main__":
    unittest.main()
