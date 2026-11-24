"""Unit tests for Phase 2: Reliability, crash reporting, and thermal watchdog."""

import os
import sys
import time
import pytest
from unittest.mock import patch, MagicMock

from hwscan.core.crash_reporter import write_crash_dump, get_crash_log_dir, setup_global_exception_hooks
from hwscan.core.stress_test import StressTestEngine


def test_crash_reporter_writes_dump(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    
    try:
        raise ValueError("Simulated catastrophic crash")
    except ValueError as ex:
        exc_type, exc_val, exc_tb = sys.exc_info()
        log_file = write_crash_dump(exc_type, exc_val, exc_tb, thread_name="TestWorker")
        
        assert os.path.exists(log_file)
        with open(log_file, "r", encoding="utf-8") as f:
            content = f.read()
            assert "Simulated catastrophic crash" in content
            assert "TestWorker" in content
            assert "CRASH DIAGNOSTIC LOG" in content


def test_stress_engine_thermal_watchdog_aborts():
    engine = StressTestEngine()
    engine.CRITICAL_TEMP_CEILING_C = 90.0
    engine.MAX_OVERHEAT_TICKS = 2

    # Mock GPU temperature returning high temperature (> 90°C)
    with patch.object(engine, "get_gpu_temperature", return_value=95):
        completed = {}
        def on_done(res):
            completed.update(res)

        engine.start_test(
            duration_seconds=10,
            test_cpu=False,
            test_ram=False,
            test_disk=False,
            test_gpu=False,
            on_completion=on_done
        )

        # Wait for thermal tripwire to trigger (2 ticks of 0.5s = ~1-1.5s)
        for _ in range(35):
            if not engine.is_running:
                break
            time.sleep(0.1)
        assert not engine.is_running
        assert completed.get("thermal_emergency_aborted") is True
        assert "THERMAL TRIPWIRE" in completed.get("stability_status", "")


def test_crash_reporter_bounded_rotation(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    crash_dir = get_crash_log_dir()

    # Pre-populate directory with 30 crash dumps
    for i in range(30):
        dummy_file = os.path.join(crash_dir, f"crash_dummy_{i:02d}.log")
        with open(dummy_file, "w", encoding="utf-8") as f:
            f.write("dummy dump\n")
        # Ensure distinct timestamps
        os.utime(dummy_file, (time.time() - (30 - i) * 10, time.time() - (30 - i) * 10))

    try:
        raise RuntimeError("New crash to trigger rotation")
    except RuntimeError as ex:
        exc_type, exc_val, exc_tb = sys.exc_info()
        write_crash_dump(exc_type, exc_val, exc_tb)

    logs = [f for f in os.listdir(crash_dir) if f.startswith("crash_") and f.endswith(".log")]
    assert len(logs) <= 25


def test_stress_engine_double_start_safety():
    engine = StressTestEngine()
    engine.start_test(duration_seconds=5, test_cpu=False, test_ram=False, test_disk=False, test_gpu=False)
    assert engine.is_running
    # Second start while running must be safely ignored
    engine.start_test(duration_seconds=5, test_cpu=False, test_ram=False, test_disk=False, test_gpu=False)
    assert engine.is_running
    engine.stop_test()
    assert not engine.is_running


def test_sensor_logger_double_start_safety(tmp_path):
    from hwscan.core.sensor_logger import SensorFlightRecorder
    rec = SensorFlightRecorder()
    csv_file = str(tmp_path / "sensor_test.csv")
    rec.start(csv_file, interval_seconds=0.1)
    assert rec.is_recording
    # Double start must be safely ignored without truncating or crashing
    rec.start(csv_file, interval_seconds=0.1)
    assert rec.is_recording
    res = rec.stop()
    assert not rec.is_recording
    assert os.path.exists(csv_file)
