"""Unit tests for HardwareScannerEngine."""

import unittest
from hwscan.core.system_info import HardwareScannerEngine
from hwscan.core.models import (
    BatteryInfo,
    CPUInfo,
    HardwareReport,
    MemoryInfo,
    PhysicalDisk,
    SecurityInfo,
    StorageInfo,
    StoragePartition,
    SystemInfo,
)
from hwscan.reporters.html_reporter import HTMLReporter


class TestEngine(unittest.TestCase):
    def test_run_full_scan(self):
        engine = HardwareScannerEngine()
        report = engine.run_full_scan()

        self.assertIsInstance(report, HardwareReport)
        self.assertGreater(report.scan_duration_seconds, 0)
        self.assertGreaterEqual(report.health_score, 0)
        self.assertLessEqual(report.health_score, 100)
        self.assertIsInstance(report.warnings, list)

        # Check sub-models populated
        self.assertNotEqual(report.system.hostname, "")
        self.assertGreater(report.cpu.logical_cores, 0)
        self.assertGreater(report.memory.total_bytes, 0)
        self.assertGreater(len(report.storage.partitions), 0)

    def test_run_full_scan_caching(self):
        engine = HardwareScannerEngine(cache_ttl=5.0)
        rep1 = engine.run_full_scan()
        self.assertIsNotNone(rep1)

        # Immediate follow-up should hit cache in < 0.01 seconds
        rep2 = engine.run_full_scan()
        self.assertIs(rep1, rep2)

        # Force bypasses cache
        rep3 = engine.run_full_scan(force=True)
        self.assertIsNotNone(rep3)

    def test_unreadable_critical_data_marks_incomplete_not_100_or_healthy(self):
        engine = HardwareScannerEngine()
        engine.system_scanner.scan = lambda: SystemInfo()
        engine.cpu_scanner.scan = lambda: CPUInfo()
        engine.memory_scanner.scan = lambda: MemoryInfo()
        engine.storage_scanner.scan = lambda: StorageInfo()
        engine.security_scanner.scan = lambda: SecurityInfo()
        engine.battery_scanner.scan = lambda: BatteryInfo()

        report = engine.run_full_scan(force=True)
        self.assertEqual(report.health_status, "INCOMPLETE")
        self.assertLess(report.health_score, 100)
        # Missing critical telemetry must not be falsely flagged as a CRITICAL hardware fault
        self.assertFalse(any(w.level == "CRITICAL" for w in report.warnings))
        self.assertTrue(any("INCOMPLETE" in w.title.upper() and w.level == "INFO" for w in report.warnings))
        html_out = HTMLReporter().to_html(report)
        self.assertIn("INCOMPLETE", html_out)
        self.assertNotIn(">OPTIMAL<", html_out)

    def test_desktop_without_battery_is_healthy_and_complete(self):
        engine = HardwareScannerEngine()
        engine.system_scanner.scan = lambda: SystemInfo(hostname="WS-01", os_name="Windows 11")
        engine.cpu_scanner.scan = lambda: CPUInfo(model="Ryzen 7", physical_cores=8, logical_cores=16)
        engine.memory_scanner.scan = lambda: MemoryInfo(total_bytes=16 * 1024**3, percent=40.0)
        engine.storage_scanner.scan = lambda: StorageInfo(
            physical_disks=[PhysicalDisk(model="NVMe SSD", smart_status="Healthy")],
            partitions=[StoragePartition(mountpoint="C:\\", total_bytes=500 * 1024**3, free_formatted="300 GB", percent=40.0)],
        )
        engine.security_scanner.scan = lambda: SecurityInfo(secure_boot=True, tpm_present=True, virtualization_enabled=True)
        engine.battery_scanner.scan = lambda: BatteryInfo(has_battery=False)

        report = engine.run_full_scan(force=True)
        self.assertEqual(report.health_status, "HEALTHY")
        self.assertEqual(report.health_score, 100)
        self.assertEqual(report.warnings, [])

    def test_bad_smart_status_flagged(self):
        engine = HardwareScannerEngine()
        engine.system_scanner.scan = lambda: SystemInfo(hostname="WS-01", os_name="Windows 11")
        engine.cpu_scanner.scan = lambda: CPUInfo(model="Ryzen 7", physical_cores=8, logical_cores=16)
        engine.memory_scanner.scan = lambda: MemoryInfo(total_bytes=16 * 1024**3, percent=40.0)
        engine.storage_scanner.scan = lambda: StorageInfo(
            physical_disks=[PhysicalDisk(model="Bad SSD", smart_status="Unhealthy")],
            partitions=[StoragePartition(mountpoint="C:\\", total_bytes=500 * 1024**3, free_formatted="300 GB", percent=40.0)],
        )
        engine.security_scanner.scan = lambda: SecurityInfo(secure_boot=True, tpm_present=True, virtualization_enabled=True)
        engine.battery_scanner.scan = lambda: BatteryInfo(has_battery=False)

        report = engine.run_full_scan(force=True)
        self.assertLess(report.health_score, 100)
        self.assertTrue(any(w.category == "Storage" and w.level in ("CRITICAL", "WARNING") and "SMART" in w.title.upper() for w in report.warnings))

    def test_degraded_battery_flagged(self):
        engine = HardwareScannerEngine()
        engine.system_scanner.scan = lambda: SystemInfo(hostname="LT-01", os_name="Linux")
        engine.cpu_scanner.scan = lambda: CPUInfo(model="Core i7", physical_cores=8, logical_cores=16)
        engine.memory_scanner.scan = lambda: MemoryInfo(total_bytes=16 * 1024**3, percent=40.0)
        engine.storage_scanner.scan = lambda: StorageInfo(
            physical_disks=[PhysicalDisk(model="NVMe SSD", smart_status="Healthy")],
            partitions=[StoragePartition(mountpoint="/", total_bytes=500 * 1024**3, free_formatted="300 GB", percent=40.0)],
        )
        engine.security_scanner.scan = lambda: SecurityInfo(secure_boot=True, tpm_present=True, virtualization_enabled=True)
        engine.battery_scanner.scan = lambda: BatteryInfo(has_battery=True, percent=80.0, health_status="Degraded (52% design capacity)", cycle_count=200)

        report = engine.run_full_scan(force=True)
        self.assertLess(report.health_score, 100)
        self.assertTrue(any(w.category == "Battery" and w.level == "WARNING" and "degraded" in w.title.lower() for w in report.warnings))


if __name__ == "__main__":
    unittest.main()
