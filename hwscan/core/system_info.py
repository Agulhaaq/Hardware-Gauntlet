"""Hardware Gauntlet core scanner orchestrator and health evaluation engine."""

import time
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import List, Tuple, Optional

from hwscan.core.models import HardwareReport, HealthWarning
from hwscan.scanners.system import SystemScanner
from hwscan.scanners.cpu import CPUScanner
from hwscan.scanners.memory import MemoryScanner
from hwscan.scanners.motherboard import MotherboardScanner
from hwscan.scanners.gpu import GPUScanner
from hwscan.scanners.storage import StorageScanner, normalize_disk_health_status
from hwscan.scanners.network import NetworkScanner
from hwscan.scanners.battery import BatteryScanner
from hwscan.scanners.peripherals import PeripheralScanner
from hwscan.scanners.security import SecurityScanner


class HardwareScannerEngine:
    """Coordinates all component scanners and produces comprehensive HardwareReport."""

    def __init__(self, cache_ttl: float = 10.0):
        self.cache_ttl = cache_ttl
        self._cached_report: Optional[HardwareReport] = None
        self._last_scan_time: float = 0.0
        self._cache_lock = threading.Lock()

        self.system_scanner = SystemScanner()
        self.cpu_scanner = CPUScanner()
        self.memory_scanner = MemoryScanner()
        self.motherboard_scanner = MotherboardScanner()
        self.gpu_scanner = GPUScanner()
        self.storage_scanner = StorageScanner()
        self.network_scanner = NetworkScanner()
        self.battery_scanner = BatteryScanner()
        self.peripheral_scanner = PeripheralScanner()
        self.security_scanner = SecurityScanner()

    def run_full_scan(self, force: bool = False, ttl_seconds: Optional[float] = None) -> HardwareReport:
        """Run all scanners concurrently in parallel threads, evaluate health, and return final report.
        
        If force is False and a cached report was generated within cache_ttl (or ttl_seconds),
        returns the cached report to prevent redundant hardware and shell queries.
        Thread-safe across concurrent web server requests and GUI threads.
        """
        now = time.time()
        effective_ttl = ttl_seconds if ttl_seconds is not None else self.cache_ttl
        with self._cache_lock:
            if not force and self._cached_report is not None and (now - self._last_scan_time) < effective_ttl:
                return self._cached_report

        t0 = time.time()

        # Execute all 10 hardware subsystem probes concurrently to cut total scan time from ~3s to <0.4s
        with ThreadPoolExecutor(max_workers=10) as executor:
            fut_system = executor.submit(self.system_scanner.scan)
            fut_cpu = executor.submit(self.cpu_scanner.scan)
            fut_memory = executor.submit(self.memory_scanner.scan)
            fut_motherboard = executor.submit(self.motherboard_scanner.scan)
            fut_gpu = executor.submit(self.gpu_scanner.scan)
            fut_storage = executor.submit(self.storage_scanner.scan)
            fut_network = executor.submit(self.network_scanner.scan)
            fut_battery = executor.submit(self.battery_scanner.scan)
            fut_peripherals = executor.submit(self.peripheral_scanner.scan)
            fut_security = executor.submit(self.security_scanner.scan)

            system = fut_system.result()
            cpu = fut_cpu.result()
            memory = fut_memory.result()
            motherboard = fut_motherboard.result()
            gpu = fut_gpu.result()
            storage = fut_storage.result()
            network = fut_network.result()
            battery = fut_battery.result()
            peripherals = fut_peripherals.result()
            security = fut_security.result()

        health_score, warnings, health_status, missing_critical = self._assess_health(
            system, cpu, memory, storage, security, battery
        )

        duration = round(time.time() - t0, 3)

        report = HardwareReport(
            system=system,
            cpu=cpu,
            memory=memory,
            motherboard=motherboard,
            gpu=gpu,
            storage=storage,
            network=network,
            battery=battery,
            peripherals=peripherals,
            security=security,
            health_score=health_score,
            health_status=health_status,
            missing_critical_data=missing_critical,
            warnings=warnings,
            scan_duration_seconds=duration
        )

        with self._cache_lock:
            self._cached_report = report
            self._last_scan_time = time.time()
        return report

    def _evaluate_health(
        self, system, cpu, memory, storage, security, battery
    ) -> Tuple[int, List[HealthWarning]]:
        """Compute health score (0-100) and identify optimization/security warnings."""
        score, warnings, _status, _missing = self._assess_health(
            system, cpu, memory, storage, security, battery
        )
        return score, warnings

    def _assess_health(
        self, system, cpu, memory, storage, security, battery
    ) -> Tuple[int, List[HealthWarning], str, List[str]]:
        """Compute health score (0-100), completeness status, missing fields, and warnings."""
        score = 100
        warnings: List[HealthWarning] = []

        # 1. Storage partition usage checks
        for part in storage.partitions:
            if part.percent >= 90.0:
                score -= 15
                warnings.append(HealthWarning(
                    category="Storage",
                    level="CRITICAL",
                    title=f"Critical Disk Usage on {part.mountpoint}",
                    description=f"Partition {part.mountpoint} is {part.percent}% full with only {part.free_formatted} remaining."
                ))
            elif part.percent >= 80.0:
                score -= 5
                warnings.append(HealthWarning(
                    category="Storage",
                    level="WARNING",
                    title=f"High Disk Usage on {part.mountpoint}",
                    description=f"Partition {part.mountpoint} is {part.percent}% full ({part.free_formatted} free)."
                ))

        # 1b. Physical disk SMART status and wear checks
        healthy_smart = {"healthy", "ok", "passed", "good"}
        unreadable_smart = {"", "unknown", "n/a", "unavailable"}
        critical_smart_tokens = ("unhealthy", "fail", "critical", "pred", "bad", "error")
        for disk in getattr(storage, "physical_disks", []):
            norm_status = normalize_disk_health_status(getattr(disk, "smart_status", ""))
            smart_norm = norm_status.strip().lower()
            if smart_norm not in healthy_smart and smart_norm not in unreadable_smart:
                is_crit = any(tok in smart_norm for tok in critical_smart_tokens)
                score -= 20 if is_crit else 10
                warnings.append(HealthWarning(
                    category="Storage",
                    level="CRITICAL" if is_crit else "WARNING",
                    title=f"Unhealthy Disk SMART Status ({disk.model})",
                    description=f"Physical drive '{disk.model}' reported SMART status '{norm_status}'."
                ))
            wear_pct = getattr(disk, "wear_percent", None)
            if wear_pct is not None and wear_pct >= 90.0:
                score -= 10
                warnings.append(HealthWarning(
                    category="Storage",
                    level="WARNING",
                    title=f"High SSD Wear Level ({disk.model})",
                    description=f"Physical drive '{disk.model}' reports {wear_pct:.0f}% rated endurance consumed."
                ))

        # 2. Memory checks
        if memory.percent >= 90.0:
            score -= 10
            warnings.append(HealthWarning(
                category="Memory",
                level="WARNING",
                title="High RAM Consumption",
                description=f"System RAM is at {memory.percent}% utilization."
            ))

        if len(memory.modules) > 1:
            speeds = set(m.speed_mhz for m in memory.modules if m.speed_mhz > 0)
            capacities = set(m.capacity_bytes for m in memory.modules if m.capacity_bytes > 0)
            if len(speeds) > 1:
                warnings.append(HealthWarning(
                    category="Memory",
                    level="INFO",
                    title="Mismatched RAM Speeds Detected",
                    description=f"Installed RAM modules have differing clock frequencies: {', '.join(str(s) + 'MHz' for s in speeds)}."
                ))
            if len(capacities) > 1:
                warnings.append(HealthWarning(
                    category="Memory",
                    level="INFO",
                    title="Asymmetric Memory Capacity",
                    description="Installed RAM modules have differing capacities (e.g. 16GB + 8GB), running in flex mode."
                ))

        # 3. Security checks
        if security.secure_boot is False:
            score -= 5
            warnings.append(HealthWarning(
                category="Security",
                level="WARNING",
                title="Secure Boot Disabled",
                description="UEFI Secure Boot is disabled. Enabling it protects boot integrity against rootkits."
            ))

        if security.tpm_present is False:
            warnings.append(HealthWarning(
                category="Security",
                level="INFO",
                title="TPM 2.0 Not Detected",
                description="Trusted Platform Module is missing or disabled in BIOS. Required for Windows 11 and BitLocker."
            ))

        if security.virtualization_enabled is False:
            warnings.append(HealthWarning(
                category="Security",
                level="INFO",
                title="Hardware Virtualization Disabled",
                description="VT-x / AMD-V is disabled in BIOS. Enable it to run WSL2, Docker, or Virtual Machines."
            ))

        # 4. Battery checks (desktops with no battery are normal and skipped)
        if battery.has_battery:
            if battery.cycle_count and battery.cycle_count > 800:
                score -= 10
                warnings.append(HealthWarning(
                    category="Battery",
                    level="WARNING",
                    title="High Battery Cycle Count",
                    description=f"Battery has reached {battery.cycle_count} charge cycles. Capacity may be degraded."
                ))
            b_health = (getattr(battery, "health_status", "") or "").strip().lower()
            degraded_tokens = ("degraded", "poor", "replace", "service", "bad", "critical", "fail")
            if any(tok in b_health for tok in degraded_tokens):
                score -= 10
                warnings.append(HealthWarning(
                    category="Battery",
                    level="WARNING",
                    title="Degraded Battery Health",
                    description=f"Laptop battery health reported as '{battery.health_status}'."
                ))
            elif "fair" in b_health:
                score -= 5
                warnings.append(HealthWarning(
                    category="Battery",
                    level="WARNING",
                    title="Fair / Aging Battery Health",
                    description=f"Laptop battery capacity is wearing down ('{battery.health_status}')."
                ))

        # 5. Critical telemetry completeness check (not treated as hardware fault)
        missing_critical: List[str] = []
        if not getattr(system, "os_name", "") or system.os_name in ("Unknown", ""):
            missing_critical.append("OS telemetry")
        if not getattr(cpu, "model", "") or cpu.model in ("Unknown", "") or getattr(cpu, "logical_cores", 0) <= 0:
            missing_critical.append("CPU telemetry")
        if getattr(memory, "total_bytes", 0) <= 0:
            missing_critical.append("Memory capacity")
        if not getattr(storage, "partitions", None):
            missing_critical.append("Storage partitions")
        if (
            getattr(security, "secure_boot", None) is None
            and getattr(security, "tpm_present", None) is None
            and getattr(security, "virtualization_enabled", None) is None
        ):
            missing_critical.append("Security firmware state")

        score = max(0, min(100, score))
        if missing_critical:
            # Cap score below 100 / Healthy without flagging as a hardware fault
            score = min(score, 84)
            health_status = "INCOMPLETE"
            warnings.append(HealthWarning(
                category="Telemetry",
                level="INFO",
                title="Incomplete Hardware Scan (INCOMPLETE)",
                description=(
                    f"Critical telemetry could not be read: {', '.join(missing_critical)}. "
                    "Incomplete visibility is not treated as a confirmed hardware fault."
                ),
            ))
        else:
            health_status = "HEALTHY" if score >= 85 else ("ATTENTION" if score >= 70 else "CRITICAL")

        return score, warnings, health_status, missing_critical
