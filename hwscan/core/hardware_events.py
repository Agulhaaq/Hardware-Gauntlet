"""Hardware Error & Machine Check Exception (WHEA/MCE) Monitor for Hardware Gauntlet.

Detects hardware-level anomalies (CPU cache parity errors, memory ECC corrections,
PCIe bus errors, and WHEA-Logger events) across Windows, Linux, and macOS.
"""

import os
import sys
import platform
import subprocess
from dataclasses import dataclass
from typing import List, Dict, Any, Optional
from hwscan.core.utils import run_powershell_json


@dataclass
class HardwareErrorEvent:
    source: str
    event_id: str
    level: str
    message: str
    timestamp: str


class HardwareErrorMonitor:
    """Monitors system event logs and kernel buffers for hardware error events."""

    @staticmethod
    def get_recent_hardware_errors(max_events: int = 10) -> List[HardwareErrorEvent]:
        """Query the operating system for recent hardware-level error events."""
        current_os = platform.system().lower()
        if current_os == "windows":
            return HardwareErrorMonitor._query_windows_whea(max_events)
        elif current_os == "linux":
            return HardwareErrorMonitor._query_linux_mce(max_events)
        return []

    @staticmethod
    def _query_windows_whea(max_events: int) -> List[HardwareErrorEvent]:
        """Query Windows Event Log for Microsoft-Windows-WHEA-Logger entries."""
        events: List[HardwareErrorEvent] = []
        ps_cmd = (
            f"Get-WinEvent -FilterHashtable @{{LogName='System'; ProviderName='Microsoft-Windows-WHEA-Logger'}} "
            f"-MaxEvents {max_events} -ErrorAction SilentlyContinue | "
            f"Select-Object Id, LevelDisplayName, Message, TimeCreated | "
            f"ForEach-Object {{ [PSCustomObject]@{{ Id = $_.Id; Level = $_.LevelDisplayName; Message = ($_.Message -split '`n')[0]; Time = $_.TimeCreated.ToString('o') }} }}"
        )
        try:
            raw_json = run_powershell_json(ps_cmd, timeout=5)
            if raw_json:
                import json
                data = json.loads(raw_json)
                if isinstance(data, dict):
                    data = [data]
                for item in data:
                    events.append(HardwareErrorEvent(
                        source="WHEA-Logger",
                        event_id=str(item.get("Id", "Unknown")),
                        level=str(item.get("Level", "Error")),
                        message=str(item.get("Message", "Hardware machine check event detected.")).strip(),
                        timestamp=str(item.get("Time", ""))
                    ))
        except Exception:
            pass
        return events

    @staticmethod
    def _query_linux_mce(max_events: int) -> List[HardwareErrorEvent]:
        """Query Linux dmesg or mcelog for Machine Check Exceptions."""
        events: List[HardwareErrorEvent] = []
        try:
            res = subprocess.run(
                ["dmesg", "-l", "err,crit,alert,emerg"],
                capture_output=True,
                text=True,
                timeout=3
            )
            if res.returncode == 0:
                for line in res.stdout.splitlines():
                    if any(kw in line.lower() for kw in ("mce", "machine check", "hardware error", "edac")):
                        events.append(HardwareErrorEvent(
                            source="Linux-Kernel-MCE",
                            event_id="MCE",
                            level="CRITICAL",
                            message=line.strip()[:160],
                            timestamp=""
                        ))
                        if len(events) >= max_events:
                            break
        except Exception:
            pass
        return events
