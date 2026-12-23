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


if __name__ == "__main__":
    unittest.main()
