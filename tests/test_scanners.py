"""Unit and integration tests for hardware scanners."""

import io
import json
import os
import tempfile
import unittest
import zipfile
from types import SimpleNamespace
from unittest.mock import patch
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
        self.assertGreaterEqual(info.base_clock_mhz, 0)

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

    def _run_mocked_linux_cpu_scan(self, lscpu_entries=None, sysfs_base_khz=None, cpuinfo_text=None, cpu_freq=None):
        """Run CPUScanner().scan() under simulated Linux telemetry sources."""
        import builtins
        from hwscan.scanners import cpu as cpu_mod

        lscpu_payload = ""
        if lscpu_entries is not None:
            lscpu_payload = json.dumps({
                "lscpu": [{"field": f"{k}:", "data": v} for k, v in lscpu_entries.items()]
            })

        orig_open = builtins.open
        orig_exists = os.path.exists

        def fake_open(path, *args, **kwargs):
            if path == "/sys/devices/system/cpu/cpu0/cpufreq/base_frequency":
                if sysfs_base_khz is None:
                    raise FileNotFoundError(path)
                return io.StringIO(str(sysfs_base_khz))
            if path == "/proc/cpuinfo":
                if cpuinfo_text is None:
                    raise FileNotFoundError(path)
                return io.StringIO(cpuinfo_text)
            return orig_open(path, *args, **kwargs)

        def fake_exists(path):
            if path == "/proc/cpuinfo":
                return cpuinfo_text is not None
            return orig_exists(path)

        fake_psutil = SimpleNamespace(
            cpu_percent=lambda interval=0.1: 5.0,
            cpu_count=lambda logical=True: 8 if logical else 4,
            cpu_freq=lambda: cpu_freq,
        )

        with (
            patch("platform.system", return_value="Linux"),
            patch("hwscan.scanners.cpu.psutil", fake_psutil),
            patch("hwscan.scanners.cpu.run_command", side_effect=lambda cmd, **kw: lscpu_payload if cmd[:2] == ["lscpu", "--json"] else ""),
            patch("builtins.open", side_effect=fake_open),
            patch("os.path.exists", side_effect=fake_exists),
            patch("os.path.isdir", return_value=False),
        ):
            return cpu_mod.CPUScanner().scan()

    def test_linux_cpu_base_clock_from_sysfs(self):
        info = self._run_mocked_linux_cpu_scan(
            lscpu_entries={
                "Model name": "AMD EPYC 7763 64-Core Processor",
                "Vendor ID": "AuthenticAMD",
                "Core(s) per socket": "4",
                "Socket(s)": "1",
                "CPU(s)": "8",
                "CPU max MHz": "3500.0000",
            },
            sysfs_base_khz="2450000\n",
        )
        self.assertEqual(info.base_clock_mhz, 2450.0)
        self.assertEqual(info.max_clock_mhz, 3500.0)

    def test_linux_cpu_base_clock_from_model_name(self):
        info = self._run_mocked_linux_cpu_scan(
            lscpu_entries={
                "Model name": "Intel(R) Xeon(R) Platinum 8370C CPU @ 2.80GHz",
                "Vendor ID": "GenuineIntel",
                "Core(s) per socket": "4",
                "Socket(s)": "1",
                "CPU(s)": "8",
                "CPU max MHz": "3500.0000",
            },
            sysfs_base_khz=None,
        )
        self.assertEqual(info.base_clock_mhz, 2800.0)
        self.assertEqual(info.max_clock_mhz, 3500.0)

    def test_linux_cpu_unknown_base_clock_not_substituted_and_displays_na(self):
        from hwscan.core.models import (
            BatteryInfo, GPUInfo, HardwareReport, MemoryInfo,
            MotherboardInfo, NetworkInfo, PeripheralInfo, SecurityInfo,
            StorageInfo, SystemInfo,
        )
        from hwscan.core.utils import format_hz
        from hwscan.reporters import (
            CSVReporter, ConsoleReporter, DiagnosticBundleReporter,
            HTMLReporter, JSONReporter, MarkdownReporter,
        )

        # Case A: lscpu gives max clock + psutil gives current & max, but neither sysfs base_frequency nor @ GHz exists
        info_lscpu = self._run_mocked_linux_cpu_scan(
            lscpu_entries={
                "Model name": "AMD EPYC 7763 64-Core Processor",
                "Vendor ID": "AuthenticAMD",
                "Core(s) per socket": "4",
                "Socket(s)": "1",
                "CPU(s)": "8",
                "CPU max MHz": "3500.0000",
            },
            sysfs_base_khz=None,
            cpu_freq=SimpleNamespace(current=2150.0, min=1500.0, max=3500.0),
        )
        self.assertEqual(info_lscpu.base_clock_mhz, 0.0)
        self.assertEqual(info_lscpu.max_clock_mhz, 3500.0)

        # Case B: /proc/cpuinfo fallback with current 'cpu MHz' and psutil.cpu_freq(), no real base clock
        info_cpuinfo = self._run_mocked_linux_cpu_scan(
            lscpu_entries=None,
            sysfs_base_khz=None,
            cpuinfo_text="model name\t: Virtual Cloud Processor\nvendor_id\t: AuthenticAMD\ncpu MHz\t\t: 2445.123\n",
            cpu_freq=SimpleNamespace(current=2445.1, min=1200.0, max=3600.0),
        )
        self.assertEqual(info_cpuinfo.base_clock_mhz, 0.0)

        # Verify GUI label formatting and all human-readable reports show "N/A", not "0 MHz"
        report = HardwareReport(
            system=SystemInfo(hostname="linux-vm", os_name="Ubuntu 24.04", kernel="6.8"),
            cpu=info_lscpu,
            memory=MemoryInfo(total_bytes=8 * 1024**3, available_bytes=4 * 1024**3, used_bytes=4 * 1024**3, percent=50.0),
            motherboard=MotherboardInfo(),
            gpu=GPUInfo(),
            storage=StorageInfo(),
            network=NetworkInfo(),
            battery=BatteryInfo(has_battery=False),
            peripherals=PeripheralInfo(),
            security=SecurityInfo(),
        )

        gui_freq_text = f"Max: {format_hz(report.cpu.max_clock_mhz)} (Base: {format_hz(report.cpu.base_clock_mhz)})"
        self.assertIn("Base: N/A", gui_freq_text)
        self.assertNotIn("0 MHz", gui_freq_text)

        md_text = MarkdownReporter().to_markdown(report)
        self.assertIn("- **Base Clock:** N/A", md_text)
        self.assertNotIn("0 MHz", md_text)

        html_text = HTMLReporter().to_html(report)
        self.assertIn("Base: N/A", html_text)
        self.assertNotIn("0 MHz", html_text)

        csv_text = CSVReporter().to_csv(report)
        self.assertIn("Processor,CPU,Base Clock,N/A,", csv_text)
        self.assertNotIn("Base Clock,0,MHz", csv_text)

        console_rep = ConsoleReporter()
        if console_rep.console is not None:
            console_rep.console.record = True
            console_rep.render(report)
            console_out = console_rep.console.export_text()
            self.assertIn("Base: N/A", console_out)
            self.assertNotIn("0 MHz", console_out)

        with tempfile.TemporaryDirectory() as tmpdir:
            zip_path = os.path.join(tmpdir, "bundle.zip")
            DiagnosticBundleReporter().create_bundle(report, zip_path)
            with zipfile.ZipFile(zip_path, "r") as zf:
                summary_txt = zf.read("system_summary.txt").decode("utf-8")
            self.assertIn("Clock Base : N/A", summary_txt)
            self.assertNotIn("0 MHz", summary_txt)

        parsed_json = json.loads(JSONReporter().to_json(report))
        self.assertEqual(parsed_json["cpu"]["base_clock_mhz"], 0.0)

    def test_windows_physical_disk_numeric_health_status_mapping(self):
        """Windows Get-PhysicalDisk numeric HealthStatus (0/1/2/5) must map to text labels."""
        from hwscan.core.models import StorageInfo

        cases = [
            (0, "Healthy"),
            (1, "Warning"),
            (2, "Unhealthy"),
            (5, "Unknown"),
            ("0", "Healthy"),
            ("1", "Warning"),
            ("2", "Unhealthy"),
            ("5", "Unknown"),
            ("Healthy", "Healthy"),
            ("Warning", "Warning"),
            ("Unhealthy", "Unhealthy"),
            ("Unknown", "Unknown"),
        ]
        scanner = StorageScanner()
        for raw_val, expected in cases:
            payload = json.dumps(
                [
                    {
                        "FriendlyName": "Test NVMe SSD",
                        "MediaType": "SSD",
                        "BusType": "NVMe",
                        "Size": 512 * 1024**3,
                        "SerialNumber": "SN-01",
                        "HealthStatus": raw_val,
                    }
                ]
            )
            info = StorageInfo()
            with patch("hwscan.scanners.storage.run_powershell_json", return_value=payload):
                scanner._scan_windows_drives(info)
            self.assertEqual(len(info.physical_disks), 1)
            self.assertEqual(
                info.physical_disks[0].smart_status,
                expected,
                msg=f"HealthStatus={raw_val!r} should map to {expected!r}",
            )


if __name__ == "__main__":
    unittest.main()
