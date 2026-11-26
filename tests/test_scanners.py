"""Unit and integration tests for hardware scanners."""

import unittest
from hwscan.scanners.system import SystemScanner
from hwscan.scanners.cpu import CPUScanner
from hwscan.scanners.memory import MemoryScanner
from hwscan.scanners.storage import StorageScanner
from hwscan.scanners.gpu import GPUScanner
from hwscan.scanners.motherboard import MotherboardScanner
from hwscan.scanners.network import NetworkScanner
from hwscan.scanners.security import SecurityScanner
from hwscan.scanners.battery import BatteryScanner
from hwscan.scanners.peripherals import PeripheralScanner


class TestScanners(unittest.TestCase):
    def test_system_scanner(self):
        scanner = SystemScanner()
        info = scanner.scan()
        self.assertIsNotNone(info.hostname)
        self.assertNotEqual(info.hostname, "")
        self.assertIsNotNone(info.os_name)
        self.assertGreaterEqual(info.uptime_seconds, 0)

    def test_cpu_scanner(self):
        scanner = CPUScanner()
        info = scanner.scan()
        self.assertIsNotNone(info.model)
        self.assertNotEqual(info.model, "")
        self.assertGreater(info.logical_cores, 0)
        self.assertGreater(info.physical_cores, 0)
        self.assertIsInstance(info.features, list)
        self.assertGreater(info.base_clock_mhz, 0)

    def test_memory_scanner(self):
        scanner = MemoryScanner()
        info = scanner.scan()
        self.assertGreater(info.total_bytes, 0)
        self.assertGreaterEqual(info.available_bytes, 0)
        self.assertGreaterEqual(info.percent, 0.0)
        self.assertLessEqual(info.percent, 100.0)

    def test_storage_scanner(self):
        scanner = StorageScanner()
        info = scanner.scan()
        self.assertIsInstance(info.partitions, list)
        self.assertIsInstance(info.physical_disks, list)
        # On any normal system at least one partition exists
        self.assertGreater(len(info.partitions), 0)
        if info.physical_disks:
            d = info.physical_disks[0]
            self.assertIsNotNone(d.model)
            self.assertIsNotNone(d.smart_status)

    def test_gpu_scanner(self):
        scanner = GPUScanner()
        info = scanner.scan()
        self.assertIsInstance(info.devices, list)

    def test_motherboard_scanner(self):
        scanner = MotherboardScanner()
        info = scanner.scan()
        self.assertIsNotNone(info.manufacturer)
        self.assertIsNotNone(info.bios_vendor)

    def test_network_scanner(self):
        scanner = NetworkScanner()
        info = scanner.scan()
        self.assertIsInstance(info.interfaces, list)

    def test_security_scanner(self):
        scanner = SecurityScanner()
        info = scanner.scan()
        self.assertIsNotNone(info)

    def test_battery_scanner(self):
        scanner = BatteryScanner()
        info = scanner.scan()
        self.assertIsInstance(info.has_battery, bool)

    def test_peripherals_scanner(self):
        scanner = PeripheralScanner()
        info = scanner.scan()
        self.assertIsInstance(info.usb_devices, list)
        self.assertIsInstance(info.audio_devices, list)

    def test_linux_dmidecode_parses_size_and_sodimm(self):
        from hwscan.core.models import MemoryInfo
        sample = """# dmidecode 3.4
Handle 0x0010, DMI type 17, 92 bytes
Memory Device
\tTotal Width: 64 bits
\tData Width: 64 bits
\tSize: 16 GB
\tForm Factor: SODIMM
\tLocator: DIMM 0
\tType: DDR5
\tSpeed: 5600 MT/s
\tManufacturer: Samsung
\tPart Number: M425R2GA3BB0-CQK
"""
        scanner = MemoryScanner()
        info = MemoryInfo()
        scanner._parse_dmidecode(sample, info)
        self.assertEqual(len(info.modules), 1)
        mod = info.modules[0]
        self.assertEqual(mod.capacity_bytes, 16 * 1024 ** 3)
        self.assertEqual(mod.form_factor, "SODIMM (Laptop)")
        self.assertEqual(mod.speed_mhz, 5600)

    def test_linux_battery_wear_parsing(self):
        import os
        import tempfile
        from unittest.mock import patch
        from hwscan.core.models import BatteryInfo

        with tempfile.TemporaryDirectory() as tmpdir:
            bat0 = os.path.join(tmpdir, "BAT0")
            os.makedirs(bat0)
            with open(os.path.join(bat0, "cycle_count"), "w") as f:
                f.write("142")
            with open(os.path.join(bat0, "energy_full"), "w") as f:
                f.write("45000000")
            with open(os.path.join(bat0, "energy_full_design"), "w") as f:
                f.write("50000000")

            orig_exists = os.path.exists
            orig_listdir = os.listdir

            def mock_exists(p):
                if p == "/sys/class/power_supply":
                    return True
                return orig_exists(p)

            def mock_listdir(p):
                if p == "/sys/class/power_supply":
                    return ["BAT0"]
                return orig_listdir(p)

            orig_join = os.path.join

            def mock_join(a, *p):
                if a == "/sys/class/power_supply":
                    return orig_join(tmpdir, *p)
                return orig_join(a, *p)

            scanner = BatteryScanner()
            info = BatteryInfo(has_battery=True)
            with patch("os.path.exists", side_effect=mock_exists), \
                 patch("os.listdir", side_effect=mock_listdir), \
                 patch("os.path.join", side_effect=mock_join):
                scanner._scan_linux_battery(info)

            self.assertEqual(info.cycle_count, 142)
            self.assertIn("Healthy", info.health_status)
            self.assertIn("90%", info.health_status)


if __name__ == "__main__":
    unittest.main()
