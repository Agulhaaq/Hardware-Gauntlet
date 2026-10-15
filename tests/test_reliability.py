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
        time.sleep(2.0)
        assert not engine.is_running
        assert completed.get("thermal_emergency_aborted") is True
        assert "THERMAL TRIPWIRE" in completed.get("stability_status", "")
