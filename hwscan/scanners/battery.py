"""Battery and Power Scanner for Hardware Gauntlet."""

import json
import os
import platform
from typing import Optional

try:
    import psutil
except ImportError:
    psutil = None

from hwscan.scanners.base import BaseScanner
from hwscan.core.models import BatteryInfo
from hwscan.core.utils import run_command


class BatteryScanner(BaseScanner):
    """Scans battery health, charging status, and power supply."""

    def scan(self) -> BatteryInfo:
        info = BatteryInfo()

        if psutil:
            try:
                bat = psutil.sensors_battery()
                if bat is not None:
                    info.has_battery = True
                    info.percent = round(bat.percent, 1)
                    info.power_plugged = bool(bat.power_plugged)
                    info.is_charging = bool(bat.power_plugged) and bat.percent < 100
                    if bat.secsleft > 0 and bat.secsleft != psutil.POWER_TIME_UNLIMITED:
                        info.time_remaining_seconds = bat.secsleft
            except Exception:
                pass

        # Try OS specific extra details (cycle count, health)
        current_system = platform.system().lower()
        if current_system == "darwin" and info.has_battery:
            self._scan_macos_battery(info)
        elif current_system == "linux" and info.has_battery:
            self._scan_linux_battery(info)

        return info

    def _scan_macos_battery(self, info: BatteryInfo) -> None:
        out = run_command(["system_profiler", "-json", "SPPowerDataType"])
        if out:
            try:
                data = json.loads(out)
                items = data.get("SPPowerDataType", [])
                for item in items:
                    if "sppower_battery_cycle_count" in item and item["sppower_battery_cycle_count"] is not None:
                        try:
                            info.cycle_count = int(item["sppower_battery_cycle_count"])
                        except (ValueError, TypeError):
                            pass
                    if "sppower_battery_health" in item and item["sppower_battery_health"]:
                        info.health_status = str(item["sppower_battery_health"]).strip()
            except Exception:
                pass

    def _scan_linux_battery(self, info: BatteryInfo) -> None:
        bat_dir = "/sys/class/power_supply"
        if not os.path.exists(bat_dir):
            return
        for entry in sorted(os.listdir(bat_dir)):
            if not entry.startswith("BAT"):
                continue
            base = os.path.join(bat_dir, entry)

            def _read_int(filename: str, base_dir: str = base) -> Optional[int]:
                fp = os.path.join(base_dir, filename)
                if os.path.exists(fp):
                    try:
                        with open(fp, "r", encoding="utf-8", errors="replace") as f:
                            val = f.read().strip()
                            if val.lstrip("-").isdigit():
                                return int(val)
                    except Exception:
                        pass
                return None

            cycles = _read_int("cycle_count")
            if cycles is not None and cycles >= 0:
                info.cycle_count = cycles

            full = _read_int("energy_full") or _read_int("charge_full")
            design = _read_int("energy_full_design") or _read_int("charge_full_design")
            if full is not None and design is not None and design > 0 and full > 0:
                health_pct = min(100, int(round((full / design) * 100)))
                label = "Healthy" if health_pct >= 80 else ("Fair" if health_pct >= 60 else "Degraded")
                info.health_status = f"{label} ({health_pct}% design capacity)"
            break
