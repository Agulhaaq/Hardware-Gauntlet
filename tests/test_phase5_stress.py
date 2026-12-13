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
import time
import tempfile
import pytest
from unittest.mock import patch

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


def test_partial_mp_spawn_failure_cleans_up_started_workers():
    """Partial mp.Process.start() failure must terminate already-started workers and leave no orphans."""
    from unittest.mock import MagicMock

    engine = StressTestEngine()
    procs = []
    for i in range(4):
        p = MagicMock()
        p.is_alive.return_value = True
        if i == 2:
            p.start.side_effect = OSError("Simulated spawn failure")
        procs.append(p)

    cleaned_before_fallback = []

    def check_fallback(_stop_ev=None):
        cleaned_before_fallback.append(procs[0].terminate.called and procs[1].terminate.called)

    with patch("hwscan.core.stress_test.os.cpu_count", return_value=4), \
         patch("hwscan.core.stress_test.mp.Process", side_effect=procs), \
         patch("hwscan.core.stress_test.StressTestEngine._cpu_worker", side_effect=check_fallback), \
         patch.object(engine, "get_cpu_temperature", return_value=50.0), \
         patch.object(engine, "get_gpu_temperature", return_value=50.0), \
         patch("hwscan.core.stress_test.psutil.cpu_percent", return_value=10.0):
        engine.start_test(duration_seconds=1, test_cpu=True, test_ram=False, test_disk=False, test_gpu=False)
        t0 = time.time()
        while engine.is_running and (time.time() - t0) < 3.0:
            time.sleep(0.05)

    assert cleaned_before_fallback and all(cleaned_before_fallback)
    assert procs[0].terminate.called or procs[0].kill.called
    assert procs[1].terminate.called or procs[1].kill.called
    assert not procs[3].start.called
    with engine._state_lock:
        assert len(engine._cpu_processes) == 0


def test_mid_spawn_stop_halts_remaining_workers_and_leaves_no_orphans():
    """Calling stop_test() mid-spawn must track/terminate already-started workers and abort remaining spawns."""
    from unittest.mock import MagicMock

    engine = StressTestEngine()
    procs = []
    for _ in range(6):
        p = MagicMock()
        p.is_alive.return_value = True
        procs.append(p)

    def stop_on_second_start():
        engine.stop_test()

    procs[1].start.side_effect = stop_on_second_start
    completed = []

    with patch("hwscan.core.stress_test.os.cpu_count", return_value=6), \
         patch("hwscan.core.stress_test.mp.Process", side_effect=procs), \
         patch.object(engine, "_ram_worker") as mock_ram, \
         patch.object(engine, "get_cpu_temperature", return_value=50.0), \
         patch.object(engine, "get_gpu_temperature", return_value=50.0), \
         patch("hwscan.core.stress_test.psutil.cpu_percent", return_value=10.0):
        engine.start_test(duration_seconds=10, test_cpu=True, test_ram=True, test_disk=False, test_gpu=False, on_completion=completed.append)
        t0 = time.time()
        while (engine.is_running or not completed) and (time.time() - t0) < 3.0:
            time.sleep(0.05)

    assert procs[0].terminate.called
    assert procs[1].terminate.called
    # Subsequent workers after mid-spawn stop must not be started
    for p in procs[2:]:
        assert not p.start.called
    assert not mock_ram.called
    with engine._state_lock:
        assert len(engine._cpu_processes) == 0


def test_main_module_import_has_no_startup_hook_side_effects():
    """Importing hwscan.__main__ must not execute DPI or crash hooks; they must live under main()."""
    import ast
    import hwscan.__main__ as m

    assert hasattr(m, "main") and callable(m.main)
    with open(m.__file__, "r", encoding="utf-8") as f:
        tree = ast.parse(f.read(), filename=m.__file__)

    top_level_calls = [
        node for node in tree.body
        if not isinstance(node, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.If))
        and not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str))
    ]
    # Top-level non-import/non-docstring executable statements outside main() / if __name__ == '__main__' must be empty
    assert len(top_level_calls) == 0
    for node in tree.body:
        if isinstance(node, ast.If):
            # Only the __main__ entry guard is allowed at module top level
            assert "main" in ast.dump(node.test)

    import importlib
    with patch("hwscan.core.governance.is_feature_allowed", side_effect=AssertionError("Called on import!")):
        importlib.reload(m)

