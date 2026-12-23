import subprocess
import unittest
from unittest.mock import patch

from led_matrix.system_stats import SystemMonitor, client_readings, throttle_label


class SystemStatsTests(unittest.TestCase):
    def test_client_readings_ignore_invalid_and_unknown_fields(self):
        empty = SystemMonitor().snapshot
        self.assertEqual(client_readings(None), empty)
        self.assertEqual(client_readings("offline"), empty)
        data = dict(cpu_percent=True, ram_percent=101, temperature_c=float("nan"),
                    disk_free_gb=8.42, throttle_flags=1.5, core_voltage_v="bad", other=42)
        self.assertEqual(client_readings(data), dict(empty, disk_free_gb=8.42))

    @patch("led_matrix.system_stats.read_cpu", side_effect=[(100, 40), (200, 65), (50, 20)])
    def test_cpu_uses_interval_and_recovers_from_counter_reset(self, read_cpu):
        monitor = SystemMonitor()
        self.assertIsNone(monitor.cpu_percent())
        self.assertEqual(monitor.cpu_percent(), 75)
        self.assertIsNone(monitor.cpu_percent())

    @patch("led_matrix.system_stats.Path")
    @patch("led_matrix.system_stats.disk_usage")
    @patch("led_matrix.system_stats.subprocess.run")
    def test_snapshot_keeps_other_readings_when_firmware_times_out(self, command, disk, path):
        path.return_value.open.side_effect = FileNotFoundError
        path.return_value.read_text.side_effect = ["42100", "MemTotal: 100 kB\nMemAvailable: 62 kB\n"]
        disk.return_value.free = 12_345_000_000
        command.side_effect = [subprocess.TimeoutExpired("vcgencmd", 0.25),
                               subprocess.CompletedProcess([], 0, stdout="throttled=0x10000\n")]
        monitor = SystemMonitor()
        initial = monitor.snapshot
        monitor.sample()
        self.assertEqual(monitor.snapshot, {
            "temperature_c": 42.1, "core_voltage_v": None, "cpu_percent": None,
            "ram_percent": 38, "disk_free_gb": 12.35, "throttle_flags": 0x10000,
        })
        self.assertTrue(all(value is None for value in initial.values()))
        self.assertEqual(throttle_label(monitor.snapshot["throttle_flags"]), "Low V before")
        self.assertEqual(throttle_label(0x10001), "Undervoltage")
