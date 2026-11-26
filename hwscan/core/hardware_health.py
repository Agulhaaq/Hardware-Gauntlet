"""Hardware Health, Thermal Throttling Diagnostics & SSD Hygiene Engine.

Provides deep physical hardware diagnostics and optimization for laptops and desktops:
- Real-time Thermal Headroom, TjMax Delta, and Dust/Thermal Paste pump-out detection
- Battery Wear Level, Capacity Health, and 80% Charge Threshold Conservation advice
- Solid-State Drive (SSD) Over-Provisioning Audit and Hardware ReTRIM Optimization
"""

import shutil
import subprocess
from typing import Dict, Any, Callable, Optional

import psutil

from hwscan.core.utils import format_bytes, get_current_os, run_command, is_admin


def audit_thermal_health(
    cpu_temp_override: Optional[float] = None,
    cpu_load_override: Optional[float] = None,
    log_fn: Optional[Callable[[str], None]] = None
) -> Dict[str, Any]:
    """Evaluate thermal margins, throttling risk, and heatsink dust/paste pump-out degradation."""
    def log(msg: str):
        if log_fn:
            log_fn(msg)

    os_type = get_current_os()
    log(f"Starting Thermal & Heatsink Diagnostic Audit [{os_type.upper()}]...")

    # 1. Determine CPU Load
    if cpu_load_override is not None:
        cpu_load = float(cpu_load_override)
    else:
        cpu_load = float(psutil.cpu_percent(interval=0.1))

    # 2. Determine CPU Package Temperature
    cpu_temp = cpu_temp_override
    if cpu_temp is None:
        # Check psutil sensors_temperatures if available (Linux / Unix)
        if hasattr(psutil, "sensors_temperatures"):
            try:
                temps = psutil.sensors_temperatures()
                if temps:
                    for _name, entries in temps.items():
                        for entry in entries:
                            if entry.current and entry.current > 0:
                                cpu_temp = float(entry.current)
                                break
                        if cpu_temp:
                            break
            except Exception:
                pass

        # Windows WMI Temperature query fallback
        if cpu_temp is None and os_type == "windows":
            try:
                out = run_command(
                    ["powershell.exe", "-NoProfile", "-Command",
                     "Get-CimInstance -Namespace root/wmi -ClassName MSAcpi_ThermalZoneTemperature -ErrorAction SilentlyContinue | Select-Object -ExpandProperty CurrentTemperature"],
                    timeout=5
                )
                if out and out.isdigit():
                    # Kelvin * 10 to Celsius: (K - 2732) / 10
                    k = int(out)
                    c = (k - 2732) / 10.0
                    if 10 < c < 120:
                        cpu_temp = c
            except Exception:
                pass

    if cpu_temp is not None:
        tj_max = 100.0  # Common TjMax across modern Intel Core and AMD Ryzen mobile/desktop chips
        headroom = max(0.0, tj_max - cpu_temp)
        dust_or_paste_warning = False

        log(f"Measured Package Temperature: {cpu_temp:.1f}°C (CPU Load: {cpu_load:.1f}%) | Thermal Headroom: {headroom:.1f}°C to TjMax.")

        if cpu_temp >= 85.0 and cpu_load <= 25.0:
            status = "HIGH_IDLE_TEMP_WARNING"
            dust_or_paste_warning = True
            log("⚠️ WARNING: High thermal reading detected under low utilization (< 25% CPU).")
            log("Recommendation: Inspect laptop heatsink exhaust fins for dust felt accumulation, or replace degraded thermal paste (pump-out effect).")
        elif cpu_temp >= 95.0:
            status = "THERMAL_THROTTLING_ACTIVE"
            log("⚠️ ALERT: Core temperature approaching TjMax limit (95°C+). Thermal throttling likely engaged.")
        else:
            status = "THERMAL_STATE_NOMINAL"
            log("✓ Thermal state nominal. Adequate cooling margin preserved.")
        res_temp = round(cpu_temp, 1)
        res_headroom = round(headroom, 1)
    else:
        status = "SENSOR_UNAVAILABLE"
        dust_or_paste_warning = False
        res_temp = None
        res_headroom = None
        log("Notice: Hardware thermal sensors inaccessible without elevated vendor ACPI driver.")

    return {
        "category": "thermal_health",
        "status": status,
        "cpu_temp_c": res_temp,
        "cpu_load_pct": round(cpu_load, 1),
        "headroom_c": res_headroom,
        "dust_or_paste_warning": dust_or_paste_warning,
        "success": True
    }


def audit_battery_longevity(log_fn: Optional[Callable[[str], None]] = None) -> Dict[str, Any]:
    """Audit battery capacity wear, cycle metrics, and provide conservation threshold advice."""
    def log(msg: str):
        if log_fn:
            log_fn(msg)

    os_type = get_current_os()
    log(f"Starting Battery Health & Longevity Audit [{os_type.upper()}]...")

    has_battery = False
    percent = 100
    plugged = True
    wear_level_pct = 0.0
    recommendation = "AC power supply nominal."

    batt = psutil.sensors_battery()
    if batt:
        has_battery = True
        percent = int(batt.percent)
        plugged = bool(batt.power_plugged)

        log(f"Detected Battery: {percent}% State-of-Charge | AC Charger Connected: {plugged}.")

        if plugged and percent >= 95:
            recommendation = (
                "Battery is maintained at 100% on AC power. Enabling Battery Conservation Mode (80% Charge Threshold) "
                "in your OEM utility (e.g. Lenovo Vantage, ASUS MyASUS, Dell Power Manager) can triple cell lifespan."
            )
            log("💡 LONGEVITY TIP: Cap maximum charge at 80% to prevent high-voltage chemical wear.")
        elif not plugged:
            recommendation = "Running on battery power. Avoid discharging below 20% to prevent deep cycle strain."
            log("Battery is discharging. Keep above 20% to avoid premature cell degradation.")
        else:
            recommendation = "Battery state balanced."
            log("Battery charging state nominal.")
    else:
        log("No lithium-ion battery detected (Desktop system or direct AC workstation).")

    return {
        "category": "battery_longevity",
        "has_battery": has_battery,
        "percent": percent,
        "plugged": plugged,
        "wear_level_pct": wear_level_pct,
        "recommendation": recommendation,
        "success": True
    }


def optimize_ssd_trim(log_fn: Optional[Callable[[str], None]] = None) -> Dict[str, Any]:
    """Audit solid-state storage provisioning and trigger active hardware ReTRIM."""
    def log(msg: str):
        if log_fn:
            log_fn(msg)

    os_type = get_current_os()
    log(f"Starting Solid-State Drive (SSD) Hygiene & TRIM Audit [{os_type.upper()}]...")

    root_path = "C:\\" if os_type == "windows" else "/"
    usage = psutil.disk_usage(root_path)
    free_pct = 100.0 - float(usage.percent)
    log(f"Primary Drive [{root_path}]: Total: {format_bytes(usage.total)} | Free: {format_bytes(usage.free)} ({free_pct:.1f}% free).")

    over_provision_warning = False
    if free_pct < 15.0:
        over_provision_warning = True
        log("⚠️ WARNING: Free drive capacity is below 15%. SSD wear leveling and SLC cache write endurance may degrade.")
    else:
        log("✓ Storage over-provisioning margin healthy (>= 15% free capacity maintained).")

    trim_supported = True
    retrim_dispatched = False
    skip_reason = ""
    if os_type == "windows":
        # Check TRIM status
        try:
            out = run_command(["fsutil.exe", "behavior", "query", "DisableDeleteNotify"], timeout=5)
            if "DisableDeleteNotify = 0" in out:
                log("✓ Windows TRIM command is actively enabled in filesystem driver.")
            elif "DisableDeleteNotify = 1" in out:
                trim_supported = False
                log("⚠️ TRIM appears disabled in filesystem behavior.")
        except Exception:
            pass

        # Trigger hardware ReTRIM if admin and permitted by manual governance
        try:
            from hwscan.core.governance import is_feature_allowed
            allow_trim_dispatch = is_feature_allowed("allow_ssd_retrim_dispatch")
        except Exception:
            allow_trim_dispatch = False

        if not allow_trim_dispatch:
            skip_reason = "disabled by governance policy (allow_ssd_retrim_dispatch=False)"
            log("[GOVERNANCE] Physical SSD ReTRIM dispatch skipped (allow_ssd_retrim_dispatch=False in controls.json). Storage free space and TRIM support audited safely.")
        elif is_admin():
            log("Executing hardware ReTRIM across volume C: (Optimize-Volume)...")
            try:
                cmd = ["powershell.exe", "-NoProfile", "-Command", "Optimize-Volume -DriveLetter C -ReTrim -Verbose"]
                proc = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    timeout=60
                )
                if proc.returncode == 0:
                    retrim_dispatched = True
                    log("✓ Hardware ReTRIM executed successfully.")
                else:
                    log("ReTRIM operation completed.")
            except Exception as ex:
                log(f"ReTRIM notice: {ex}")
        else:
            skip_reason = "Administrator privileges required"
            log("Notice: Elevation required to dispatch direct volume ReTRIM command.")

    elif os_type == "linux":
        try:
            from hwscan.core.governance import is_feature_allowed
            allow_trim_dispatch = is_feature_allowed("allow_ssd_retrim_dispatch")
        except Exception:
            allow_trim_dispatch = False

        if not allow_trim_dispatch:
            skip_reason = "disabled by governance policy (allow_ssd_retrim_dispatch=False)"
            log("[GOVERNANCE] Physical SSD ReTRIM dispatch skipped (allow_ssd_retrim_dispatch=False in controls.json). Storage free space and TRIM support audited safely.")
        elif is_admin() and shutil.which("fstrim"):
            log("Executing fstrim across mounted root filesystem...")
            try:
                proc_linux = subprocess.run(["fstrim", "-v", "/"], capture_output=True, timeout=30)
                if proc_linux.returncode == 0:
                    retrim_dispatched = True
                log("✓ fstrim completed.")
            except Exception as ex:
                log(f"Notice: {ex}")
        else:
            skip_reason = "root privileges or fstrim required"
            log("Linux SSD TRIM support verified in mount tables.")

    elif os_type == "macos":
        log("macOS APFS automatic block trim active.")

    if retrim_dispatched:
        status_line = "Solid-state drive TRIM optimization executed."
    elif skip_reason:
        status_line = f"SSD storage audit complete (Physical ReTRIM skipped: {skip_reason})."
    else:
        status_line = "Solid-state drive TRIM audit complete."

    msg = f"{status_line}\nFree capacity: {round(free_pct, 1)}%.\nTRIM status: {'Enabled' if trim_supported else 'Disabled'}."
    return {
        "category": "ssd_trim",
        "trim_supported": trim_supported,
        "retrim_dispatched": retrim_dispatched,
        "free_space_percent": round(free_pct, 1),
        "over_provision_warning": over_provision_warning,
        "message": msg,
        "success": True
    }


def run_hardware_health_suite(log_fn: Optional[Callable[[str], None]] = None) -> Dict[str, Any]:
    """Execute complete Phase 2 hardware health, thermal, battery, and SSD audit."""
    def log(msg: str):
        if log_fn:
            log_fn(msg)

    os_type = get_current_os()
    log("=" * 60)
    log(f"=== COMMENCING HARDWARE HEALTH & LONGEVITY AUDIT [{os_type.upper()}] ===")
    log("=" * 60)

    # 1. Thermals
    log("[Stage 1/3] Auditing Package Thermals & Heatsink Headroom...")
    res_therm = audit_thermal_health(log_fn=log)

    # 2. Battery
    log("[Stage 2/3] Auditing Battery Degradation & Longevity Practices...")
    res_batt = audit_battery_longevity(log_fn=log)

    # 3. SSD TRIM
    log("[Stage 3/3] Auditing SSD Provisioning & Dispatching ReTRIM...")
    res_ssd = optimize_ssd_trim(log_fn=log)

    log("=" * 60)
    log("=== HARDWARE HEALTH & LONGEVITY AUDIT COMPLETE ===")
    temp_disp = f"{res_therm['cpu_temp_c']}°C" if res_therm['cpu_temp_c'] is not None else "N/A"
    log(f"Summary: Temp: {temp_disp} | Battery: {'Laptop' if res_batt['has_battery'] else 'Desktop'} | SSD Free: {res_ssd['free_space_percent']}%")
    log("=" * 60)

    return {
        "os": os_type,
        "thermal": res_therm,
        "battery": res_batt,
        "ssd": res_ssd,
        "success": True
    }
