"""CPU Scanner for Hardware Gauntlet."""

import os
import re
import platform
import json
from typing import Any

try:
    import psutil
except ImportError:
    psutil = None

from hwscan.scanners.base import BaseScanner
from hwscan.core.models import CPUInfo
from hwscan.core.utils import run_command, run_powershell_json, format_bytes, parse_wmi_thermal_temperatures


class CPUScanner(BaseScanner):
    """Scans CPU processor specifications across Windows, Linux, and macOS."""

    def scan(self) -> CPUInfo:
        info = CPUInfo()
        info.architecture = platform.machine()
        
        # Current CPU usage
        if psutil:
            try:
                info.current_usage_percent = psutil.cpu_percent(interval=0.1)
                phys = psutil.cpu_count(logical=False)
                if phys:
                    info.physical_cores = phys
                logical = psutil.cpu_count(logical=True)
                if logical:
                    info.logical_cores = logical
            except Exception:
                pass

        current_system = platform.system().lower()
        if current_system == "windows":
            self._scan_windows(info)
        elif current_system == "linux":
            self._scan_linux(info)
        elif current_system == "darwin":
            self._scan_macos(info)
        else:
            info.model = platform.processor() or "Generic CPU"

        # Final sanity fallbacks: VM/cloud instances without physical topology inherit logical cores
        if not info.physical_cores or info.physical_cores <= 0:
            info.physical_cores = info.logical_cores if (info.logical_cores and info.logical_cores > 0) else 1
        if not info.logical_cores or info.logical_cores <= 0:
            info.logical_cores = info.physical_cores or 1

        return info

    def _scan_windows(self, info: CPUInfo) -> None:
        # Fast-path Windows Registry probe (<0.5ms)
        try:
            import winreg
            winreg_api: Any = winreg
            with winreg_api.OpenKey(winreg_api.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
                name, _ = winreg_api.QueryValueEx(key, "ProcessorNameString")
                if name and isinstance(name, str) and name.strip():
                    info.model = name.strip()
                try:
                    mhz, _ = winreg_api.QueryValueEx(key, "~MHz")
                    if mhz and isinstance(mhz, (int, float)) and mhz > 0:
                        info.base_clock_mhz = float(mhz)
                        if not info.max_clock_mhz:
                            info.max_clock_mhz = float(mhz)
                except Exception:
                    pass
                try:
                    vendor, _ = winreg_api.QueryValueEx(key, "VendorIdentifier")
                    if vendor and isinstance(vendor, str) and vendor.strip():
                        info.vendor = vendor.strip()
                except Exception:
                    pass
                try:
                    ident, _ = winreg_api.QueryValueEx(key, "Identifier")
                    if ident and not info.architecture:
                        info.architecture = str(ident)
                except Exception:
                    pass
        except Exception:
            pass

        try:
            raw_json = run_powershell_json(
                "Get-CimInstance Win32_Processor | Select-Object Name, Manufacturer, NumberOfCores, NumberOfLogicalProcessors, MaxClockSpeed, L2CacheSize, L3CacheSize"
            )
            if raw_json:
                data = json.loads(raw_json)
                if isinstance(data, list) and len(data) > 0:
                    data = data[0]

                wmi_name = data.get("Name", "").strip()
                if wmi_name:
                    info.model = wmi_name
                wmi_vendor = data.get("Manufacturer", "").strip()
                if wmi_vendor:
                    info.vendor = wmi_vendor
                if data.get("NumberOfCores"):
                    info.physical_cores = int(data.get("NumberOfCores"))
                if data.get("NumberOfLogicalProcessors"):
                    info.logical_cores = int(data.get("NumberOfLogicalProcessors"))

                speed = data.get("MaxClockSpeed")
                if speed:
                    info.max_clock_mhz = float(speed)
                    if not info.base_clock_mhz:
                        info.base_clock_mhz = float(speed)

                l2 = data.get("L2CacheSize")
                if l2:
                    info.cache_l2 = format_bytes(int(l2) * 1024)
                l3 = data.get("L3CacheSize")
                if l3:
                    info.cache_l3 = format_bytes(int(l3) * 1024)
        except Exception:
            if not info.model or info.model == "Unknown":
                info.model = platform.processor()

        # Check features
        features = ["x86_64" if "64" in platform.machine() else "x86"]
        if "AMD" in (info.vendor or "").upper() or "AMD" in (info.model or "").upper():
            features.extend(["AMD-V", "AVX2", "SSE4.2", "AES-NI"])
        elif "INTEL" in (info.vendor or "").upper() or "INTEL" in (info.model or "").upper():
            features.extend(["VT-x", "AVX2", "SSE4.2", "AES-NI"])
        info.features = features

        # Query CPU package temperature if available
        try:
            if psutil and hasattr(psutil, "sensors_temperatures"):
                temps = psutil.sensors_temperatures()
                if temps:
                    for name in ["coretemp", "cpu_thermal", "k10temp", "zenpower", "cpu"]:
                        if name in temps and temps[name]:
                            info.temperature_c = float(temps[name][0].current)
                            break
            if info.temperature_c is None:
                out = run_command(
                    ["powershell.exe", "-NoProfile", "-Command",
                     "Get-CimInstance -Namespace root/wmi -ClassName MSAcpi_ThermalZoneTemperature -ErrorAction SilentlyContinue | Select-Object -ExpandProperty CurrentTemperature"],
                    timeout=3
                )
                parsed_temp = parse_wmi_thermal_temperatures(out)
                if parsed_temp is not None:
                    info.temperature_c = parsed_temp
        except Exception:
            pass

    def _scan_linux(self, info: CPUInfo) -> None:
        # Try lscpu --json first
        lscpu_out = run_command(["lscpu", "--json"])
        if lscpu_out:
            try:
                lscpu_data = json.loads(lscpu_out)
                entries = {item["field"].rstrip(":"): item["data"] for item in lscpu_data.get("lscpu", []) if "field" in item}
                info.model = entries.get("Model name", info.model)
                info.vendor = entries.get("Vendor ID", info.vendor)
                if "Core(s) per socket" in entries and "Socket(s)" in entries:
                    info.physical_cores = int(entries["Core(s) per socket"]) * int(entries["Socket(s)"])
                if "CPU(s)" in entries:
                    info.logical_cores = int(entries["CPU(s)"])
                if "CPU max MHz" in entries:
                    info.max_clock_mhz = float(entries["CPU max MHz"])
                if "L2 cache" in entries:
                    info.cache_l2 = entries["L2 cache"]
                if "L3 cache" in entries:
                    info.cache_l3 = entries["L3 cache"]
                if "Flags" in entries:
                    flags = entries["Flags"].split()
                    key_flags = [f for f in ["avx", "avx2", "avx512f", "sse4_2", "aes", "vmx", "svm"] if f in flags]
                    info.features = [f.upper() for f in key_flags]
            except Exception:
                pass

        # Fallback to /proc/cpuinfo
        if not info.model or info.model == "Unknown":
            if os.path.exists("/proc/cpuinfo"):
                try:
                    with open("/proc/cpuinfo", "r", encoding="utf-8", errors="replace") as f:
                        for line in f:
                            if ":" in line:
                                k, v = [x.strip() for x in line.split(":", 1)]
                                if k == "model name" and info.model == "Unknown":
                                    info.model = v
                                elif k == "vendor_id" and info.vendor == "Unknown":
                                    info.vendor = v
                                elif k == "flags" and not info.features:
                                    flags = v.split()
                                    info.features = [f.upper() for f in ["avx", "avx2", "sse4_2", "aes", "vmx", "svm"] if f in flags]
                except Exception:
                    pass

        # Set base_clock_mhz only from a real base-frequency source (never current or max frequency).
        sysfs_base_path = "/sys/devices/system/cpu/cpu0/cpufreq/base_frequency"
        try:
            with open(sysfs_base_path, "r", encoding="utf-8", errors="replace") as bf:
                khz = float(bf.read().strip())
            if khz > 0:
                info.base_clock_mhz = round(khz / 1000.0, 2)
        except Exception:
            pass

        if info.base_clock_mhz <= 0 and info.model:
            match = re.search(r"@\s*(\d+(?:\.\d+)?)\s*GHz\b", info.model, re.IGNORECASE)
            if match:
                try:
                    ghz = float(match.group(1))
                    if ghz > 0:
                        info.base_clock_mhz = round(ghz * 1000.0, 2)
                except ValueError:
                    pass

        try:
            if psutil and hasattr(psutil, "sensors_temperatures"):
                temps = psutil.sensors_temperatures()
                if temps:
                    for name in ["coretemp", "cpu_thermal", "k10temp", "zenpower", "cpu"]:
                        if name in temps and temps[name]:
                            info.temperature_c = float(temps[name][0].current)
                            break
        except Exception:
            pass

        if info.temperature_c is None and os.path.isdir("/sys/class/thermal"):
            try:
                for entry in sorted(os.listdir("/sys/class/thermal")):
                    if not entry.startswith("thermal_zone"):
                        continue
                    temp_path = os.path.join("/sys/class/thermal", entry, "temp")
                    if os.path.isfile(temp_path):
                        with open(temp_path, "r", encoding="utf-8", errors="replace") as tf:
                            raw_t = tf.read().strip()
                        if raw_t.isdigit():
                            c = int(raw_t) / 1000.0
                            if 10.0 < c < 120.0:
                                info.temperature_c = round(c, 1)
                                break
            except Exception:
                pass

    def _scan_macos(self, info: CPUInfo) -> None:
        brand = run_command(["sysctl", "-n", "machdep.cpu.brand_string"])
        if brand:
            info.model = brand
        else:
            # Apple Silicon fallback
            chip = run_command(["sysctl", "-n", "hw.model"])
            info.model = f"Apple Silicon ({chip})" if chip else "Apple Silicon"

        vendor = run_command(["sysctl", "-n", "machdep.cpu.vendor"])
        info.vendor = vendor if vendor else ("Apple" if "arm" in platform.machine().lower() else "Intel")

        p_cores = run_command(["sysctl", "-n", "hw.physicalcpu"])
        if p_cores and p_cores.isdigit():
            info.physical_cores = int(p_cores)

        l_cores = run_command(["sysctl", "-n", "hw.logicalcpu"])
        if l_cores and l_cores.isdigit():
            info.logical_cores = int(l_cores)

        max_hz = run_command(["sysctl", "-n", "hw.cpufrequency_max"])
        if max_hz and max_hz.isdigit():
            info.max_clock_mhz = float(max_hz) / 1_000_000.0

        features_str = run_command(["sysctl", "-n", "machdep.cpu.features"])
        if features_str:
            flags = features_str.split()
            info.features = [f for f in ["AVX1.0", "AVX2", "SSE4.2", "AES", "VMM"] if f in flags]
        elif "arm" in platform.machine().lower():
            info.features = ["ARMv8-A/ARMv9-A", "NEON", "Apple Neural Engine"]
