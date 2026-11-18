"""Phase 5: Stress Test Module Validation Suite.

Tests:
1. Live telemetry streaming across CPU, RAM, Disk, and GPU.
2. Safety limits: Automatic thermal watchdog tripwire abort.
3. Stop button: Immediate worker termination and cleanup.
4. Zero orphaned worker processes.
5. Disk temporary file cleanup.
6. Governance controls and kill switch integration.
"""

import os
import sys
import time
import tempfile
import pytest
from unittest.mock import patch, MagicMock

from hwscan.core.stress_test import StressTestEngine
from hwscan.core.governance import set_runtime_override, clear_runtime_overrides


@pytest.fixture(autouse=True)
def setup_governance():
    clear_runtime_overrides()
    set_runtime_override("allow_stress_engine", True)
    set_runtime_override("allow_thermal_auto_abort", True)
    yield
    clear_runtime_overrides()


def test_stress_engine_governance_disabled():
    """Verify stress engine refuses to start when governance disables it."""
    set_runtime_override("allow_stress_engine", False)
    engine = StressTestEngine()
    completed = []

    engine.start_test(
        duration_seconds=5,
        test_cpu=True,
        on_completion=completed.append
    )
    time.sleep(0.1)
    assert not engine.is_running
    assert len(completed) == 1
    assert completed[0]["status"] == "disabled"
    assert completed[0]["passed"] is False


def test_stress_engine_stop_and_cleanup():
    """Verify stop_test immediately halts running workers and cleans up child processes."""
    engine = StressTestEngine()
    telemetry = []

    engine.start_test(
        duration_seconds=10,
        test_cpu=True,
        test_ram=True,
        test_disk=False,
        test_gpu=False,
        ram_mb=64,
        on_telemetry=telemetry.append
    )

    # Let it start
    time.sleep(0.6)
    assert engine.is_running
    
    # Trigger stop
    engine.stop_test()
    time.sleep(0.4)
    assert not engine.is_running
    assert len(engine._cpu_processes) == 0


def test_stress_engine_disk_worker_cleanup():
    """Verify disk worker benchmark cleans up its temporary test file."""
    engine = StressTestEngine()
    test_dir = tempfile.gettempdir()
    
    # Run disk worker directly in a short test
    engine._disk_worker()
    
    # Verify no leaked benchmark files
    temp_files = [f for f in os.listdir(test_dir) if f.startswith("hwgauntlet_benchmark_")]
    assert len(temp_files) == 0
    assert engine._disk_write_speed >= 0.0


def test_stress_engine_thermal_watchdog_abort():
    """Verify emergency thermal tripwire triggers automatic abort when temperature exceeds ceiling."""
    engine = StressTestEngine()
    completed = []

    # Mock GPU temperature to report 99°C (above critical ceiling of 96°C)
    with patch.object(engine, "get_gpu_temperature", return_value=99):
        engine.start_test(
            duration_seconds=10,
            test_cpu=False,
            test_ram=False,
            test_disk=False,
            test_gpu=False,
            on_completion=completed.append
        )

        # Wait for thermal ticks to trip
        t0 = time.time()
        while engine.is_running and time.time() - t0 < 5:
            time.sleep(0.2)

        assert not engine.is_running
        assert len(completed) == 1
        summary = completed[0]
        assert summary["thermal_emergency_aborted"] is True
        assert "ABORTED (THERMAL TRIPWIRE" in summary["stability_status"]


def test_stress_engine_cpu_thermal_watchdog_abort():
    """Verify emergency thermal tripwire triggers when CPU package temperature exceeds ceiling."""
    engine = StressTestEngine()
    completed = []

    # Mock GPU None, CPU temperature 98°C
    with patch.object(engine, "get_gpu_temperature", return_value=None), \
         patch.object(engine, "get_cpu_temperature", return_value=98.0):
        engine.start_test(
            duration_seconds=10,
            test_cpu=False,
            test_ram=False,
            test_disk=False,
            test_gpu=False,
            on_completion=completed.append
        )

        t0 = time.time()
        while engine.is_running and time.time() - t0 < 5:
            time.sleep(0.2)

        assert not engine.is_running
        assert len(completed) == 1
        summary = completed[0]
        assert summary["thermal_emergency_aborted"] is True
        assert "ABORTED (THERMAL TRIPWIRE" in summary["stability_status"]


def test_stress_engine_telemetry_keys():
    """Verify live telemetry contains all required hardware keys and metrics."""
    engine = StressTestEngine()
    telemetry_records = []
    completed = []

    engine.start_test(
        duration_seconds=2,
        test_cpu=True,
        test_ram=True,
        test_disk=True,
        test_gpu=False,
        ram_mb=64,
        on_telemetry=telemetry_records.append,
        on_completion=completed.append
    )

    t0 = time.time()
    while engine.is_running and time.time() - t0 < 4:
        time.sleep(0.3)

    assert len(telemetry_records) >= 1
    t = telemetry_records[0]
    expected_keys = [
        "elapsed", "duration", "progress_percent", "cpu_percent",
        "peak_cpu_load", "cpu_freq_mhz", "cpu_temp", "peak_cpu_temp",
        "gpu_temp", "peak_gpu_temp", "gpu_util", "gpu_vram_tested_mb",
        "ram_percent", "ram_errors", "disk_write_speed", "disk_read_speed",
        "thermal_emergency_aborted", "is_running"
    ]
    for key in expected_keys:
        assert key in t, f"Missing telemetry key: {key}"

    assert len(completed) == 1
    assert completed[0]["thermal_emergency_aborted"] is False
    assert "PASSED (STABLE)" in completed[0]["stability_status"]
