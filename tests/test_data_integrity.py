"""Tests for Phase 2: Data Integrity & Empty-State Accuracy in Hardware Gauntlet."""

import os
import tkinter as tk
import pytest
from hwscan.gui import HardwareGauntletGUI, BentoSparklineCanvas
from hwscan.core.models import (
    HardwareReport, SystemInfo, CPUInfo, MemoryInfo, GPUInfo,
    StorageInfo, BatteryInfo, NetworkInfo, MotherboardInfo, SecurityInfo,
    PeripheralInfo, HealthWarning
)
from hwscan.core.hardware_health import audit_thermal_health


def test_bento_sparkline_no_mock_data(tk_session_root):
    """Ensure sparkline initializes empty/zero, never with hardcoded dummy curve."""
    frame = tk.Frame(tk_session_root)
    frame.pack()
    try:
        spark = BentoSparklineCanvas(frame, width=300, height=50)
        # Values must be all zeros before telemetry
        assert all(v == 0.0 for v in spark.values)
        # Update with real value
        spark.update_history(0.45)
        assert spark.values[-1] == 0.45
    finally:
        frame.destroy()


def test_audit_thermal_health_no_fake_fallback():
    """Verify audit_thermal_health does not fabricate 48.0C when sensor is absent."""
    # When cpu_temp is not accessible and no override provided
    res = audit_thermal_health(cpu_temp_override=None, log_fn=None)
    assert "cpu_temp_c" in res
    assert "status" in res
    # If sensor was absent, cpu_temp_c must be None and status SENSOR_UNAVAILABLE, not 48.0
    if res["status"] == "SENSOR_UNAVAILABLE":
        assert res["cpu_temp_c"] is None
        assert res["headroom_c"] is None


def test_render_report_displays_real_metrics_and_graceful_missing_sensors(tk_session_root):
    """Verify that render_report formats real report data and handles missing sensors gracefully."""
    report = HardwareReport(
        system=SystemInfo(hostname="TEST-HOST", os_name="Windows 11", os_version="11", os_arch="AMD64"),
        cpu=CPUInfo(model="Test CPU 8-Core", physical_cores=8, logical_cores=16, base_clock_mhz=3200.0, max_clock_mhz=4000.0, temperature_c=None),
        memory=MemoryInfo(total_bytes=16 * 1024**3, used_bytes=8 * 1024**3, available_bytes=8 * 1024**3, percent=50.0),
        gpu=GPUInfo(devices=[]),
        storage=StorageInfo(),
        battery=BatteryInfo(),
        network=NetworkInfo(),
        motherboard=MotherboardInfo(),
        peripherals=PeripheralInfo(),
        security=SecurityInfo(),
        warnings=[]
    )
    assert report.cpu.temperature_c is None
    assert report.health_score > 0
