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

    with patch.object(engine, "get_cpu_temperature", return_value=55.0):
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

    with patch.object(engine, "get_cpu_temperature", return_value=55.0):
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
        while engine.is_running and time.time() - t0 < 8:
            time.sleep(0.2)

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


def test_unreadable_component_judged_separately_requires_confirmation():
    """Each tested thermal component (CPU/GPU) is checked separately; unreadable temp requires confirmation."""
    engine = StressTestEngine()

    # Case 1: CPU temp unreadable while GPU temp IS readable -> must still block when test_cpu=True
    res_cpu = []
    with patch.object(engine, "get_cpu_temperature", return_value=None), \
         patch.object(engine, "get_gpu_temperature", return_value=50):
        engine.start_test(
            duration_seconds=30,
            test_cpu=True,
            test_ram=False,
            test_disk=False,
            test_gpu=True,
            confirm_unmonitored=False,
            on_completion=res_cpu.append,
        )
    assert not engine.is_running
    assert len(res_cpu) == 1
    assert res_cpu[0]["status"] == "confirmation_required"
    assert "CPU" in res_cpu[0]["unmonitored_components"]
    assert res_cpu[0]["passed"] is False

    # Case 2: GPU temp unreadable while CPU temp IS readable -> must still block when test_gpu=True
    res_gpu = []
    with patch.object(engine, "get_cpu_temperature", return_value=52.0), \
         patch.object(engine, "get_gpu_temperature", return_value=None):
        engine.start_test(
            duration_seconds=30,
            test_cpu=True,
            test_ram=False,
            test_disk=False,
            test_gpu=True,
            confirm_unmonitored=False,
            on_completion=res_gpu.append,
        )
    assert not engine.is_running
    assert len(res_gpu) == 1
    assert res_gpu[0]["status"] == "confirmation_required"
    assert "GPU" in res_gpu[0]["unmonitored_components"]
    assert res_gpu[0]["passed"] is False


def test_unmonitored_confirmed_caps_at_15s_and_reports_unmonitored_never_passed():
    """Confirmed unmonitored run must cap duration at 15s and report UNMONITORED, never PASSED."""
    engine = StressTestEngine()
    telemetry = []
    completed = []
    fake_now = [1000.0]

    def adv_time():
        fake_now[0] += 5.0
        return fake_now[0]

    with patch.object(engine, "get_cpu_temperature", return_value=None), \
         patch.object(engine, "get_gpu_temperature", return_value=50), \
         patch("hwscan.core.stress_test.psutil.cpu_percent", return_value=20.0), \
         patch("hwscan.core.stress_test.mp.Process"), \
         patch("hwscan.core.stress_test.os.cpu_count", return_value=1), \
         patch("hwscan.core.stress_test.time.time", side_effect=adv_time):
        engine.start_test(
            duration_seconds=60,
            test_cpu=True,
            test_ram=False,
            test_disk=False,
            test_gpu=False,
            confirm_unmonitored=True,
            on_telemetry=telemetry.append,
            on_completion=completed.append,
        )
        t0 = 0
        while not completed and t0 < 60:
            time.sleep(0.05)
            t0 += 1

    assert len(completed) == 1
    assert telemetry and telemetry[0]["duration"] <= 15
    assert "UNMONITORED" in completed[0]["stability_status"]
    assert "PASSED" not in completed[0]["stability_status"]
    assert completed[0]["passed"] is False
    assert completed[0]["thermal_protection_status"] == "UNMONITORED"


def test_frozen_sensor_detected_only_after_30s_into_load():
    """Sensor is treated as frozen only if unchanged from pre-load baseline through 30s into load."""
    # Subcase A: 25s load with constant 48.0 C -> NOT frozen yet, passes cleanly
    eng_short = StressTestEngine()
    comp_short = []
    t_short = [100.0]

    def tick_short():
        val = t_short[0]
        t_short[0] += 5.0
        return val

    with patch.object(eng_short, "get_cpu_temperature", return_value=48.0), \
         patch.object(eng_short, "get_gpu_temperature", return_value=None), \
         patch("hwscan.core.stress_test.mp.Process"), \
         patch("hwscan.core.stress_test.os.cpu_count", return_value=1), \
         patch("hwscan.core.stress_test.psutil.cpu_percent", return_value=50.0), \
         patch("hwscan.core.stress_test.time.time", side_effect=tick_short):
        eng_short.start_test(duration_seconds=25, test_cpu=True, test_ram=False, test_disk=False, test_gpu=False, on_completion=comp_short.append)
        # Wait briefly with real wall clock since mocked time steps 5s per call
        for _ in range(40):
            if comp_short:
                break
            time.sleep(0.05)

    assert len(comp_short) == 1
    assert "PASSED" in comp_short[0]["stability_status"]

    # Subcase B: 40s load with constant 48.0 C -> detected frozen once elapsed >= 30s
    eng_frozen = StressTestEngine()
    comp_frozen = []
    t_frozen = [200.0]

    def tick_frozen():
        val = t_frozen[0]
        t_frozen[0] += 5.0
        return val

    with patch.object(eng_frozen, "get_cpu_temperature", return_value=48.0), \
         patch.object(eng_frozen, "get_gpu_temperature", return_value=None), \
         patch("hwscan.core.stress_test.mp.Process"), \
         patch("hwscan.core.stress_test.os.cpu_count", return_value=1), \
         patch("hwscan.core.stress_test.psutil.cpu_percent", return_value=50.0), \
         patch("hwscan.core.stress_test.time.time", side_effect=tick_frozen):
        eng_frozen.start_test(duration_seconds=40, test_cpu=True, test_ram=False, test_disk=False, test_gpu=False, on_completion=comp_frozen.append)
        for _ in range(40):
            if comp_frozen:
                break
            time.sleep(0.05)

    assert len(comp_frozen) == 1
    assert comp_frozen[0]["thermal_protection_status"] == "UNMONITORED"
    assert "UNMONITORED" in comp_frozen[0]["stability_status"]
    assert "PASSED" not in comp_frozen[0]["stability_status"]
    assert comp_frozen[0]["passed"] is False

    # Subcase C: changes once from 48.0 -> 52.0 before 30s, then stays 52.0 past 30s -> NOT frozen
    eng_moved = StressTestEngine()
    comp_moved = []
    t_moved = [300.0]
    temps_seq = iter([48.0, 48.0, 52.0, 52.0, 52.0, 52.0, 52.0, 52.0, 52.0, 52.0])

    def tick_moved():
        val = t_moved[0]
        t_moved[0] += 5.0
        return val

    with patch.object(eng_moved, "get_cpu_temperature", side_effect=lambda: next(temps_seq, 52.0)), \
         patch.object(eng_moved, "get_gpu_temperature", return_value=None), \
         patch.object(eng_moved, "get_gpu_utilization", return_value=None), \
         patch("hwscan.core.stress_test.mp.Process"), \
         patch("hwscan.core.stress_test.os.cpu_count", return_value=1), \
         patch("hwscan.core.stress_test.psutil.cpu_percent", return_value=50.0), \
         patch("hwscan.core.stress_test.time.time", side_effect=tick_moved):
        eng_moved.start_test(duration_seconds=35, test_cpu=True, test_ram=False, test_disk=False, test_gpu=False, on_completion=comp_moved.append)
        for _ in range(100):
            if comp_moved:
                break
            time.sleep(0.05)

    assert len(comp_moved) == 1
    assert "PASSED" in comp_moved[0]["stability_status"]


def test_cpu_thermal_sensor_rejects_non_cpu_sensors(monkeypatch):
    """get_cpu_temperature must reject non-CPU sensors (nvme, acpi, gpu) with no any-sensor fallback."""
    from types import SimpleNamespace
    import hwscan.core.stress_test as st_mod

    engine = StressTestEngine()
    monkeypatch.setattr(st_mod.sys, "platform", "linux")
    monkeypatch.setattr(
        st_mod.psutil,
        "sensors_temperatures",
        lambda: {
            "nvme": [SimpleNamespace(current=41.0)],
            "acpitz": [SimpleNamespace(current=35.0)],
            "amdgpu": [SimpleNamespace(current=58.0)],
        },
        raising=False,
    )
    assert engine.get_cpu_temperature() is None

    # Now include a genuine CPU sensor alongside NVMe
    engine._last_cpu_temp_time = 0.0
    monkeypatch.setattr(
        st_mod.psutil,
        "sensors_temperatures",
        lambda: {
            "nvme": [SimpleNamespace(current=41.0)],
            "k10temp": [SimpleNamespace(current=63.5)],
        },
        raising=False,
    )
    assert engine.get_cpu_temperature() == 63.5


def test_gpu_thermal_sensor_rejects_cpu_coretemp_and_accepts_gpu_sensors(monkeypatch):
    """get_gpu_temperature must only read GPU sensors and never fall back to coretemp/CPU."""
    from types import SimpleNamespace
    import hwscan.core.stress_test as st_mod

    engine = StressTestEngine()
    # Prevent external GPU CLI tools (nvidia-smi / rocm-smi / xpu-smi) on test host from interfering
    monkeypatch.setattr(st_mod.subprocess, "check_output", lambda *_a, **_kw: (_ for _ in ()).throw(FileNotFoundError()))
    monkeypatch.setattr(
        st_mod.psutil,
        "sensors_temperatures",
        lambda: {"coretemp": [SimpleNamespace(current=71.0)]},
        raising=False,
    )
    assert engine.get_gpu_temperature() is None

    monkeypatch.setattr(
        st_mod.psutil,
        "sensors_temperatures",
        lambda: {
            "intel_rapl": [SimpleNamespace(current=68.0)],
            "nvme": [SimpleNamespace(current=40.0)],
        },
        raising=False,
    )
    assert engine.get_gpu_temperature() is None

    monkeypatch.setattr(
        st_mod.psutil,
        "sensors_temperatures",
        lambda: {
            "coretemp": [SimpleNamespace(current=71.0)],
            "amdgpu": [SimpleNamespace(current=62.4)],
        },
        raising=False,
    )
    assert engine.get_gpu_temperature() == 62


def test_run_master_exception_cleans_up_and_reports_error(monkeypatch):
    """If an exception occurs inside _run_master, workers/threads/callbacks must still tear down cleanly."""
    from unittest.mock import MagicMock
    from hwscan.core import governance

    engine = StressTestEngine()
    fake_proc = MagicMock()
    fake_proc.is_alive.return_value = True
    completed = []
    unregistered = []

    monkeypatch.setattr("hwscan.core.stress_test.mp.Process", lambda *_a, **_kw: fake_proc)
    monkeypatch.setattr("hwscan.core.stress_test.os.cpu_count", lambda: 1)
    monkeypatch.setattr("hwscan.core.stress_test.psutil.cpu_percent", lambda interval=0.5: 25.0)
    monkeypatch.setattr(engine, "get_cpu_temperature", lambda: 55.0)

    orig_unreg = governance.unregister_killable_worker

    def track_unreg(cb):
        unregistered.append(cb)
        return orig_unreg(cb)

    monkeypatch.setattr(governance, "unregister_killable_worker", track_unreg)

    def crashing_telemetry(_data):
        raise RuntimeError("telemetry callback exploded")

    engine.start_test(
        duration_seconds=5,
        test_cpu=True,
        test_ram=True,
        test_disk=False,
        test_gpu=False,
        ram_mb=16,
        on_telemetry=crashing_telemetry,
        on_completion=completed.append,
    )

    t0 = time.time()
    while (engine.is_running or not completed) and (time.time() - t0) < 5.0:
        time.sleep(0.05)

    assert not engine.is_running
    assert len(engine._cpu_processes) == 0
    assert fake_proc.terminate.called
    assert engine.stop_test in unregistered
    assert len(completed) == 1
    assert completed[0]["passed"] is False
    assert "ERROR" in completed[0]["stability_status"]
    assert "PASSED" not in completed[0]["stability_status"]


def test_immediate_restart_does_not_overwrite_previous_run_callback_or_counters(monkeypatch):
    """Immediate restart when is_running flips False must not steal completion callback or overwrite counters."""
    import threading
    from unittest.mock import MagicMock

    engine = StressTestEngine()
    cb1_results = []
    cb2_results = []

    fake_proc = MagicMock()
    fake_proc.is_alive.return_value = False
    monkeypatch.setattr("hwscan.core.stress_test.mp.Process", lambda *_a, **_kw: fake_proc)
    monkeypatch.setattr("hwscan.core.stress_test.os.cpu_count", lambda: 1)
    monkeypatch.setattr("hwscan.core.stress_test.psutil.cpu_percent", lambda interval=0.5: 20.0)
    monkeypatch.setattr(engine, "get_cpu_temperature", lambda: 52.0)

    # Inject a distinct error count during Run #1 telemetry so we can verify Run #1 reports its own count
    run_calls = {"n": 0}
    restarted = threading.Event()
    real_time = time.time

    def deterministically_racy_time():
        # If Run #1 flipped is_running=False before invoking its completion callback, pause briefly
        # after spawning Run #2 on another thread so the buggy ordering hits deterministically.
        if run_calls["n"] > 0 and not engine.is_running and not restarted.is_set():
            restarted.set()
            t2 = threading.Thread(
                target=lambda: engine.start_test(
                    duration_seconds=1,
                    test_cpu=False,
                    test_ram=False,
                    test_disk=False,
                    test_gpu=False,
                    on_completion=on_comp_2,
                ),
                daemon=True,
            )
            t2.start()
            t2.join(timeout=2.0)
        return real_time()

    monkeypatch.setattr("hwscan.core.stress_test.time.time", deterministically_racy_time)

    def on_tel_1(_data):
        run_calls["n"] += 1
        engine._ram_errors = 7

    def on_comp_1(summary):
        cb1_results.append(summary)
        if not restarted.is_set():
            restarted.set()
            engine.start_test(
                duration_seconds=1,
                test_cpu=False,
                test_ram=False,
                test_disk=False,
                test_gpu=False,
                on_completion=on_comp_2,
            )

    def on_comp_2(summary):
        cb2_results.append(summary)

    engine.start_test(
        duration_seconds=1,
        test_cpu=False,
        test_ram=False,
        test_disk=False,
        test_gpu=False,
        on_telemetry=on_tel_1,
        on_completion=on_comp_1,
    )

    t0 = real_time()
    while (len(cb1_results) < 1 or len(cb2_results) < 1) and (real_time() - t0) < 8.0:
        time.sleep(0.05)

    assert len(cb1_results) == 1, f"Expected 1 result for Run #1, got {len(cb1_results)} (cb2 got {len(cb2_results)})"
    assert len(cb2_results) == 1, f"Expected 1 result for Run #2, got {len(cb2_results)}"
    assert cb1_results[0]["ram_errors"] == 7
    assert cb2_results[0]["ram_errors"] == 0
    assert "PASSED" in cb2_results[0]["stability_status"]
    assert "FAILED" in cb1_results[0]["stability_status"]


def test_unmonitored_deadline_terminates_workers_despite_slow_telemetry(monkeypatch):
    """Monotonic unmonitored deadline must terminate workers promptly even if telemetry blocks."""
    import threading
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    engine = StressTestEngine()
    assert engine.UNMONITORED_MAX_DURATION_SECONDS == 15
    monkeypatch.setattr(engine, "UNMONITORED_MAX_DURATION_SECONDS", 1)

    alive = {"val": True}
    fake_proc = MagicMock()
    fake_proc.is_alive.side_effect = lambda: alive["val"]
    fake_proc.terminate.side_effect = lambda: alive.__setitem__("val", False)
    fake_proc.kill.side_effect = lambda: alive.__setitem__("val", False)
    monkeypatch.setattr("hwscan.core.stress_test.mp.Process", lambda *_a, **_kw: fake_proc)
    monkeypatch.setattr("hwscan.core.stress_test.os.cpu_count", lambda: 1)
    monkeypatch.setattr("hwscan.core.stress_test.psutil.cpu_percent", lambda interval=0.5: 20.0)
    monkeypatch.setattr(
        "hwscan.core.stress_test.psutil.virtual_memory",
        lambda: SimpleNamespace(percent=50.0),
    )
    monkeypatch.setattr(
        "hwscan.core.stress_test.psutil.cpu_freq",
        lambda: SimpleNamespace(current=3200.0),
    )
    monkeypatch.setattr(engine, "get_cpu_temperature", lambda: None)
    monkeypatch.setattr(engine, "get_gpu_temperature", lambda: 50)
    monkeypatch.setattr(engine, "get_gpu_utilization", lambda: 0)

    telemetry_entered = threading.Event()
    release_telemetry = threading.Event()
    completed = []
    completion_ev = threading.Event()

    def deliberately_slow_telemetry(_data):
        telemetry_entered.set()
        # Simulate a hung/slow telemetry consumer that blocks well past the 1s cap
        release_telemetry.wait(timeout=10.0)

    def on_comp(summary):
        completed.append(summary)
        completion_ev.set()

    start_wall = time.monotonic()
    try:
        engine.start_test(
            duration_seconds=30,
            test_cpu=True,
            test_ram=False,
            test_disk=False,
            test_gpu=False,
            confirm_unmonitored=True,
            on_telemetry=deliberately_slow_telemetry,
            on_completion=on_comp,
        )
        assert telemetry_entered.wait(timeout=4.0), "Expected telemetry callback to start"
        assert completion_ev.wait(timeout=4.0), "Deadline loop was blocked by slow telemetry callback"
        elapsed = time.monotonic() - start_wall
        assert elapsed < 5.0
        assert fake_proc.terminate.called
        assert not fake_proc.is_alive()
        assert not engine.is_running
        assert len(completed) == 1
        assert completed[0]["passed"] is False
        assert "UNMONITORED" in completed[0]["stability_status"]
    finally:
        release_telemetry.set()
        engine.stop_test()


def test_unmonitored_15s_deadline_set_before_first_spawn_and_immune_to_wall_clock_jump(monkeypatch):
    """Exact 15s monotonic deadline starts before first worker spawn even if wall clock jumps back."""
    import threading
    from unittest.mock import MagicMock

    engine = StressTestEngine()
    mono_state = {"val": 500.0}
    wall_state = {"val": 2000.0}
    call_order = []

    def fake_monotonic():
        call_order.append(("monotonic", mono_state["val"]))
        return mono_state["val"]

    def fake_wall_time():
        return wall_state["val"]

    fake_proc = MagicMock()
    fake_proc.is_alive.return_value = True

    def slow_spawn():
        call_order.append(("spawn", mono_state["val"]))
        # Simulate slow spawn + backward wall-clock jump (NTP correction)
        mono_state["val"] += 3.0
        wall_state["val"] -= 3600.0

    fake_proc.start.side_effect = slow_spawn

    monkeypatch.setattr("hwscan.core.stress_test._monotonic", fake_monotonic)
    monkeypatch.setattr("hwscan.core.stress_test.time.time", fake_wall_time)
    monkeypatch.setattr("hwscan.core.stress_test.mp.Process", lambda *_a, **_kw: fake_proc)
    monkeypatch.setattr("hwscan.core.stress_test.os.cpu_count", lambda: 1)
    monkeypatch.setattr("hwscan.core.stress_test.psutil.cpu_percent", lambda interval=0.5: 15.0)
    monkeypatch.setattr(engine, "get_cpu_temperature", lambda: None)
    monkeypatch.setattr(engine, "get_gpu_temperature", lambda: 50)
    monkeypatch.setattr(engine, "get_gpu_utilization", lambda: 0)

    telemetry_entered = threading.Event()
    completed = []
    comp_ev = threading.Event()

    def slow_tel(_data):
        telemetry_entered.set()
        # Advance monotonic clock to 515.1 (15.1s from pre-spawn 500.0, i.e., only 12.1s after spawn!)
        mono_state["val"] = 515.1

    def on_comp(summary):
        completed.append(summary)
        comp_ev.set()

    engine.start_test(
        duration_seconds=60,
        test_cpu=True,
        test_ram=False,
        test_disk=False,
        test_gpu=False,
        confirm_unmonitored=True,
        on_telemetry=slow_tel,
        on_completion=on_comp,
    )
    assert comp_ev.wait(timeout=3.0)
    # Monotonic baseline 500.0 MUST have been captured before spawn occurred
    mono_before_spawn = [entry for entry in call_order if entry[0] == "monotonic" and entry[1] == 500.0]
    spawn_idx = next(i for i, e in enumerate(call_order) if e[0] == "spawn")
    assert mono_before_spawn and call_order.index(mono_before_spawn[0]) < spawn_idx
    assert fake_proc.terminate.called
    assert len(completed) == 1
    assert completed[0]["passed"] is False
    assert "UNMONITORED" in completed[0]["stability_status"]


def test_per_component_consent_blocks_unconfirmed_gpu_when_only_cpu_confirmed():
    """Confirming CPU alone must block the run if GPU is also unreadable."""
    engine = StressTestEngine()
    completed = []

    with (
        patch.object(engine, "get_cpu_temperature", return_value=None),
        patch.object(engine, "get_gpu_temperature", return_value=None),
        patch("hwscan.core.stress_test.mp.Process") as mock_proc,
    ):
        engine.start_test(
            duration_seconds=30,
            test_cpu=True,
            test_ram=False,
            test_disk=False,
            test_gpu=True,
            confirm_unmonitored=True,
            confirmed_unmonitored_components={"CPU"},
            on_completion=completed.append,
        )

    assert not engine.is_running
    assert not mock_proc.called
    assert len(completed) == 1
    assert completed[0]["status"] == "confirmation_required"
    assert completed[0]["passed"] is False
    assert "GPU" in completed[0]["unconfirmed_components"]

    # Confirming CPU when GPU IS readable allows the run (capped & UNMONITORED)
    allowed_completed = []
    with (
        patch.object(engine, "get_cpu_temperature", return_value=None),
        patch.object(engine, "get_gpu_temperature", return_value=55),
        patch("hwscan.core.stress_test.psutil.cpu_percent", return_value=15.0),
        patch("hwscan.core.stress_test.mp.Process"),
        patch("hwscan.core.stress_test.os.cpu_count", return_value=1),
    ):
        engine.start_test(
            duration_seconds=1,
            test_cpu=True,
            test_ram=False,
            test_disk=False,
            test_gpu=True,
            confirmed_unmonitored_components={"CPU"},
            on_completion=allowed_completed.append,
        )
        t0 = time.monotonic()
        while (engine.is_running or not allowed_completed) and (time.monotonic() - t0) < 4.0:
            time.sleep(0.05)
    assert len(allowed_completed) == 1
    assert allowed_completed[0]["unmonitored_components"] == ["CPU"]


def test_kill_switch_activated_after_registration_aborts_before_spawning(monkeypatch):
    """If kill switch engages right after register_killable_worker, start_test must abort before spawning."""
    import threading
    from hwscan.core import governance

    engine = StressTestEngine()
    completed = []
    kill_state = {"active": False}

    monkeypatch.setattr(engine, "get_cpu_temperature", lambda: 50.0)
    monkeypatch.setattr(engine, "get_gpu_temperature", lambda: 50)
    monkeypatch.setattr(governance, "is_kill_switch_active", lambda *_a, **_kw: kill_state["active"])

    orig_register = governance.register_killable_worker

    def register_and_trip_kill(cb):
        orig_register(cb)
        # Simulate concurrent kill switch activation immediately after callback registration
        kill_state["active"] = True

    monkeypatch.setattr(governance, "register_killable_worker", register_and_trip_kill)

    thread_starts = []
    monkeypatch.setattr(threading.Thread, "start", lambda self: thread_starts.append(self))

    engine.start_test(
        duration_seconds=5,
        test_cpu=True,
        test_ram=False,
        test_disk=False,
        test_gpu=False,
        on_telemetry=lambda _d: None,
        on_completion=completed.append,
    )

    assert len(thread_starts) == 0, "Master/worker threads must not start when kill switch re-check trips"
    assert not engine.is_running
    assert engine._master_thread is None
    assert engine._completion_callback is None
    assert engine.stop_test not in governance._REGISTERED_KILL_CALLBACKS
    assert len(completed) == 1
    assert completed[0]["passed"] is False


def test_master_thread_start_failure_rolls_back_state_callback_and_registration(monkeypatch):
    """If master_thread.start() raises, engine must roll back running flag, callbacks, and kill registration."""
    import threading
    from hwscan.core import governance

    engine = StressTestEngine()
    completed = []

    monkeypatch.setattr(engine, "get_cpu_temperature", lambda: 50.0)
    monkeypatch.setattr(engine, "get_gpu_temperature", lambda: 50)

    def failing_start(self):
        raise RuntimeError("can't start new thread")

    monkeypatch.setattr(threading.Thread, "start", failing_start)

    engine.start_test(
        duration_seconds=5,
        test_cpu=True,
        test_ram=False,
        test_disk=False,
        test_gpu=False,
        on_telemetry=lambda _d: None,
        on_completion=completed.append,
    )

    assert not engine.is_running
    assert engine._master_thread is None
    assert engine._telemetry_callback is None
    assert engine._completion_callback is None
    assert engine.stop_test not in governance._REGISTERED_KILL_CALLBACKS
    assert len(completed) == 1
    assert completed[0]["passed"] is False
    assert "ERROR" in completed[0].get("stability_status", "")


def test_gui_preflight_passes_confirmed_components_and_blocks_newly_unreadable_gpu(tmp_path, monkeypatch, tk_session_root):
    """GUI preflight passes confirmed set {'CPU'} into start_test; GPU turning unreadable must block."""
    import tkinter as tk
    from unittest.mock import MagicMock
    import hwscan.gui as gui_mod

    cfg = tmp_path / "controls.json"
    monkeypatch.setenv("HARDWARE_GAUNTLET_CONTROLS", str(cfg))
    set_runtime_override("allow_stress_engine", True)

    app = gui_mod.HardwareGauntletGUI()
    # Preflight reads GPU=50 (so user only confirms CPU), then start_test probe reads GPU=None!
    gpu_reads = iter([50, None])
    monkeypatch.setattr(app.stress_engine, "get_cpu_temperature", lambda: None)
    monkeypatch.setattr(app.stress_engine, "get_gpu_temperature", lambda: next(gpu_reads, None))
    monkeypatch.setattr("hwscan.core.stress_test.mp.Process", MagicMock())
    monkeypatch.setattr(app.engine, "run_full_scan", MagicMock())

    recorded_calls = []
    orig_start = app.stress_engine.start_test

    def spy_start_test(*args, **kwargs):
        recorded_calls.append(dict(kwargs))
        return orig_start(*args, **kwargs)

    monkeypatch.setattr(app.stress_engine, "start_test", spy_start_test)

    created_buttons = []
    created_strips = []
    orig_pill_init = gui_mod.PillButton.__init__
    orig_strip_init = gui_mod.BubbleCapsuleStrip.__init__

    def cap_pill(self, *a, **kw):
        orig_pill_init(self, *a, **kw)
        created_buttons.append(self)

    def cap_strip(self, *a, **kw):
        orig_strip_init(self, *a, **kw)
        created_strips.append(self)

    warnings = []
    monkeypatch.setattr(gui_mod.PillButton, "__init__", cap_pill)
    monkeypatch.setattr(gui_mod.BubbleCapsuleStrip, "__init__", cap_strip)
    monkeypatch.setattr(gui_mod.messagebox, "askyesno", lambda *_a, **_kw: True)
    monkeypatch.setattr(gui_mod.messagebox, "showwarning", lambda title, msg: warnings.append((title, msg)))

    fake_root = tk.Toplevel(tk_session_root)
    fake_root.withdraw()

    def trigger_stress_and_pump():
        for st in created_strips:
            if "GPU" in st.title and not st.is_on:
                st._on_click(None)
        start_btn = next(b for b in created_buttons if "START TORTURE" in b.text)
        start_btn.command()
        # Pump root.after callbacks so on_stress_complete runs before destroy
        for _ in range(10):
            fake_root.update()
            time.sleep(0.02)
        try:
            fake_root.destroy()
        except tk.TclError:
            pass

    monkeypatch.setattr(fake_root, "mainloop", trigger_stress_and_pump)
    monkeypatch.setattr(tk, "Tk", lambda *_a, **_kw: fake_root)

    app._run_tkinter()

    assert len(recorded_calls) == 1
    assert set(recorded_calls[0]["confirmed_unmonitored_components"]) == {"CPU"}
    assert not app.stress_engine.is_running
    assert any("Thermal Sensor Required" in t or "UNMONITORED" in m for t, m in warnings)


def test_verdict_incomplete_when_telemetry_blocked_past_join(monkeypatch):
    """If telemetry blocks past the deadline and join, monitored run must report INCOMPLETE, never PASSED."""
    import threading
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    engine = StressTestEngine()
    block_ev = threading.Event()
    calls = {"cpu_temp": 0}

    def preflight_then_block_cpu_temp():
        calls["cpu_temp"] += 1
        if calls["cpu_temp"] == 1:
            return 55.0
        block_ev.wait(timeout=10.0)
        return 55.0

    fake_proc = MagicMock()
    alive = {"val": True}
    fake_proc.is_alive.side_effect = lambda: alive["val"]
    fake_proc.terminate.side_effect = lambda: alive.__setitem__("val", False)
    monkeypatch.setattr("hwscan.core.stress_test.mp.Process", lambda *_a, **_kw: fake_proc)
    monkeypatch.setattr("hwscan.core.stress_test.os.cpu_count", lambda: 1)
    monkeypatch.setattr("hwscan.core.stress_test.psutil.cpu_percent", lambda interval=0.5: 25.0)
    monkeypatch.setattr("hwscan.core.stress_test.psutil.virtual_memory", lambda: SimpleNamespace(percent=45.0))
    monkeypatch.setattr("hwscan.core.stress_test.psutil.cpu_freq", lambda: SimpleNamespace(current=3000.0))
    monkeypatch.setattr(engine, "get_cpu_temperature", preflight_then_block_cpu_temp)
    monkeypatch.setattr(engine, "get_gpu_temperature", lambda: 50)
    monkeypatch.setattr(engine, "get_gpu_utilization", lambda: 0)

    completed = []
    comp_ev = threading.Event()

    def on_comp(res):
        completed.append(res)
        comp_ev.set()

    try:
        engine.start_test(
            duration_seconds=1,
            test_cpu=True,
            test_ram=False,
            test_disk=False,
            test_gpu=False,
            on_completion=on_comp,
        )
        assert comp_ev.wait(timeout=5.0), "Expected run completion after deadline"
    finally:
        block_ev.set()
        engine.stop_test()

    assert len(completed) == 1
    res = completed[0]
    assert res["passed"] is False
    assert "PASSED" not in res["stability_status"]
    assert "INCOMPLETE" in res["stability_status"]


def test_verdict_incomplete_and_names_skipped_stages_when_deadline_expires_before_launch(monkeypatch):
    """If deadline expires before RAM/Disk/GPU stages launch, report INCOMPLETE and name them."""
    import threading
    from types import SimpleNamespace
    from unittest.mock import MagicMock

    engine = StressTestEngine()
    mono_state = {"val": 1000.0}

    fake_proc = MagicMock()
    alive = {"val": True}
    fake_proc.is_alive.side_effect = lambda: alive["val"]
    fake_proc.terminate.side_effect = lambda: alive.__setitem__("val", False)

    def spawn_advances_past_deadline():
        mono_state["val"] = 1006.0

    fake_proc.start.side_effect = spawn_advances_past_deadline

    monkeypatch.setattr("hwscan.core.stress_test._monotonic", lambda: mono_state["val"])
    monkeypatch.setattr("hwscan.core.stress_test.mp.Process", lambda *_a, **_kw: fake_proc)
    monkeypatch.setattr("hwscan.core.stress_test.os.cpu_count", lambda: 1)
    monkeypatch.setattr("hwscan.core.stress_test.psutil.cpu_percent", lambda interval=0.5: 10.0)
    monkeypatch.setattr("hwscan.core.stress_test.psutil.virtual_memory", lambda: SimpleNamespace(percent=40.0))
    monkeypatch.setattr("hwscan.core.stress_test.psutil.cpu_freq", lambda: SimpleNamespace(current=2800.0))
    monkeypatch.setattr(engine, "get_cpu_temperature", lambda: 52.0)
    monkeypatch.setattr(engine, "get_gpu_temperature", lambda: 51)
    monkeypatch.setattr(engine, "get_gpu_utilization", lambda: 0)

    launched_extra = []
    monkeypatch.setattr(engine, "_ram_worker", lambda *_a, **_kw: launched_extra.append("RAM"))
    monkeypatch.setattr(engine, "_disk_worker", lambda *_a, **_kw: launched_extra.append("Disk"))
    monkeypatch.setattr(engine, "_gpu_worker", lambda *_a, **_kw: launched_extra.append("GPU"))

    completed = []
    comp_ev = threading.Event()

    def on_comp(res):
        completed.append(res)
        comp_ev.set()

    engine.start_test(
        duration_seconds=5,
        test_cpu=True,
        test_ram=True,
        test_disk=True,
        test_gpu=True,
        on_completion=on_comp,
    )
    assert comp_ev.wait(timeout=4.0)
    assert launched_extra == []
    assert len(completed) == 1
    res = completed[0]
    assert res["passed"] is False
    assert "PASSED" not in res["stability_status"]
    assert "INCOMPLETE" in res["stability_status"]
    for stage in ("RAM", "Disk", "GPU"):
        assert stage in res.get("skipped_stages", [])
        assert stage in res["stability_status"]


def test_gui_shows_incomplete_dialog_plainly_and_never_complete(monkeypatch, tk_session_root):
    """GUI completion handler must show an INCOMPLETE (NOT PASSED) dialog rather than Stress Test Complete."""
    import tkinter as tk
    from unittest.mock import MagicMock
    import hwscan.gui as gui_mod

    app = gui_mod.HardwareGauntletGUI()
    monkeypatch.setattr(app.engine, "run_full_scan", MagicMock())
    monkeypatch.setattr(app.stress_engine, "check_thermal_monitoring", lambda **_kw: {
        "cpu_temp": 55.0,
        "gpu_temp": 55,
        "unmonitored_components": [],
        "all_monitored": True,
    })

    def fake_start_test(*args, **kwargs):
        cb = kwargs.get("on_completion")
        if cb:
            cb({
                "status": "incomplete",
                "stability_status": "INCOMPLETE (Skipped stages: Disk, GPU)",
                "skipped_stages": ["Disk", "GPU"],
                "incomplete_reasons": ["Skipped stages: Disk, GPU"],
                "passed": False,
                "thermal_emergency_aborted": False,
                "thermal_protection_status": "MONITORED",
                "aborted_by_kill_switch": False,
                "stopped_by_user": False,
                "peak_cpu_load": 15.0,
                "ram_errors": 0,
                "total_elapsed": 1.0,
            })

    monkeypatch.setattr(app.stress_engine, "start_test", fake_start_test)

    created_buttons = []
    orig_pill_init = gui_mod.PillButton.__init__

    def cap_pill(self, *a, **kw):
        orig_pill_init(self, *a, **kw)
        created_buttons.append(self)

    infos = []
    warnings = []
    errors = []
    monkeypatch.setattr(gui_mod.PillButton, "__init__", cap_pill)
    monkeypatch.setattr(gui_mod.messagebox, "showinfo", lambda title, msg: infos.append((title, msg)))
    monkeypatch.setattr(gui_mod.messagebox, "showwarning", lambda title, msg: warnings.append((title, msg)))
    monkeypatch.setattr(gui_mod.messagebox, "showerror", lambda title, msg: errors.append((title, msg)))

    fake_root = tk.Toplevel(tk_session_root)
    fake_root.withdraw()

    def trigger_and_pump():
        start_btn = next(b for b in created_buttons if "START TORTURE" in b.text)
        start_btn.command()
        for _ in range(10):
            fake_root.update()
            time.sleep(0.02)
        try:
            fake_root.destroy()
        except tk.TclError:
            pass

    monkeypatch.setattr(fake_root, "mainloop", trigger_and_pump)
    monkeypatch.setattr(tk, "Tk", lambda *_a, **_kw: fake_root)

    app._run_tkinter()
    assert infos == [], f"Unexpected Stress Test Complete info dialog: {infos}"
    shown = warnings + errors
    assert len(shown) == 1
    title, msg = shown[0]
    assert "incomplete" in title.lower()
    assert "INCOMPLETE" in msg
    assert "NOT PASSED" in msg


def test_slow_gpu_worker_outliving_run_does_not_overwrite_run2_counters(monkeypatch):
    """A slow GPU worker from Run 1 must not overwrite Run 2 GPU errors/backend/tested_mb."""
    import ctypes
    import sys
    import threading
    from types import SimpleNamespace
    import hwscan.core.stress_test as st_mod

    engine = StressTestEngine()

    def fake_cpu_percent(interval=0.5):
        time.sleep(min(0.05, float(interval or 0.05)))
        return 10.0

    monkeypatch.setattr(st_mod.psutil, "cpu_percent", fake_cpu_percent)
    monkeypatch.setattr(st_mod.psutil, "virtual_memory", lambda: SimpleNamespace(percent=40.0))
    monkeypatch.setattr(st_mod.psutil, "cpu_freq", lambda: SimpleNamespace(current=3000.0))
    monkeypatch.setattr(engine, "get_cpu_temperature", lambda: 50.0)
    monkeypatch.setattr(engine, "get_gpu_temperature", lambda: 55)
    monkeypatch.setattr(engine, "get_gpu_utilization", lambda: 25)

    worker1_in_read = threading.Event()
    release_worker1 = threading.Event()
    run2_started = threading.Event()

    class _FakeOpenCL:
        def __init__(self):
            class _Fn:
                def __init__(self, impl):
                    self._impl = impl
                    self.argtypes = []
                    self.restype = None

                def __call__(self, *args):
                    return self._impl(*args)

            def get_platforms(num_entries, platforms, num_platforms):
                if num_platforms is not None:
                    num_platforms._obj.value = 1
                if platforms is not None:
                    platforms[0] = 1
                return 0

            def get_devices(_plat, _dtype, _num_entries, devs, num_devs):
                if num_devs is not None:
                    num_devs._obj.value = 1
                if devs is not None:
                    devs[0] = 1
                return 0

            def create_ctx(_props, _num_dev, _devs, _pfn, _udata, err):
                err._obj.value = 0
                return 10

            def create_queue(_ctx, _dev, _props, err):
                err._obj.value = 0
                return 20

            def create_buf(_ctx, _flags, _size, _host_ptr, err):
                err._obj.value = 0
                return 30

            def write_buf(*_args):
                return 0

            def read_buf(_queue, _buf, _block, _off, size, ptr, *_rest):
                worker1_in_read.set()
                # Outlive Run 1 teardown (1.5s join timeout) and stay paused until Run 2 is running
                release_worker1.wait(timeout=8.0)
                # Write non-matching bytes so without run_id guarding this triggers _gpu_errors += 1
                ctypes.memset(ptr, 0xFF, size)
                return 0

            self.clGetPlatformIDs = _Fn(get_platforms)
            self.clGetDeviceIDs = _Fn(get_devices)
            self.clCreateContext = _Fn(create_ctx)
            self.clCreateCommandQueue = _Fn(create_queue)
            self.clCreateBuffer = _Fn(create_buf)
            self.clEnqueueWriteBuffer = _Fn(write_buf)
            self.clEnqueueReadBuffer = _Fn(read_buf)
            self.clReleaseMemObject = _Fn(lambda *_a: 0)
            self.clReleaseCommandQueue = _Fn(lambda *_a: 0)
            self.clReleaseContext = _Fn(lambda *_a: 0)

    fake_cl = _FakeOpenCL()
    mode = {"use_opencl": True}

    def fake_load_lib(_name):
        if mode["use_opencl"]:
            return fake_cl
        raise OSError("No OpenCL")

    class _FakeWindll:
        @property
        def OpenCL(self):
            if mode["use_opencl"]:
                return fake_cl
            raise OSError("No OpenCL")

    monkeypatch.setattr(st_mod.ctypes, "cdll", SimpleNamespace(LoadLibrary=fake_load_lib))
    if sys.platform == "win32":
        monkeypatch.setattr(st_mod.ctypes, "windll", _FakeWindll())

    run1_results = []
    run1_done = threading.Event()

    def on_done1(summary):
        run1_results.append(summary)
        run1_done.set()

    try:
        # Run 1 uses fake OpenCL and stalls in clEnqueueReadBuffer
        engine.start_test(
            duration_seconds=5,
            test_cpu=False,
            test_ram=False,
            test_disk=False,
            test_gpu=True,
            gpu_vram_mb=64,
            on_completion=on_done1,
        )
        assert worker1_in_read.wait(timeout=4.0), "Run 1 GPU worker did not enter OpenCL read"

        # Stop Run 1 while worker1 is still blocked in OpenCL read (outlives 1.5s join)
        engine.stop_test()
        assert run1_done.wait(timeout=4.0)

        # Now start Run 2 on Compute Sim (32 MB, 0 errors), holding Run 2 open long enough for Run 1 to wake
        mode["use_opencl"] = False
        run2_results = []
        run2_done = threading.Event()

        def on_tel2(_data):
            if not run2_started.is_set():
                run2_started.set()
                release_worker1.set()
                # Wait long enough for slow Worker 1 to finish its post-read check if unguarded
                time.sleep(0.15)

        def on_done2(summary):
            run2_results.append(summary)
            run2_done.set()

        engine.start_test(
            duration_seconds=2,
            test_cpu=False,
            test_ram=False,
            test_disk=False,
            test_gpu=True,
            gpu_vram_mb=32,
            on_telemetry=on_tel2,
            on_completion=on_done2,
        )
        assert run2_done.wait(timeout=6.0)
        assert len(run2_results) == 1
        assert run2_started.is_set()
        assert run2_results[0]["gpu_vram_errors"] == 0, f"Run 1 corrupted Run 2 errors: {run2_results[0]}"
        assert run2_results[0]["gpu_backend"] == "Compute Sim"
        assert run2_results[0]["gpu_vram_tested_mb"] == 32
        assert run2_results[0]["passed"] is True

        # Also verify direct stale run_id worker cannot overwrite tested_mb/backend of newer active run
        with engine._state_lock:
            engine._active_run_id += 1
            stale_run_id = engine._active_run_id
            engine._active_run_id += 1
            engine._gpu_backend = "NewRunBackend"
            engine._gpu_tested_mb = 256
            engine._gpu_errors = 0

        stale_stop = threading.Event()
        stale_t = threading.Thread(target=engine._gpu_worker, args=(64, stale_stop, stale_run_id), daemon=True)
        stale_t.start()
        stale_t.join(timeout=2.0)
        assert engine._gpu_backend == "NewRunBackend"
        assert engine._gpu_tested_mb == 256
        assert engine._gpu_errors == 0
    finally:
        release_worker1.set()
        engine.stop_test()


def test_cpu_multiprocessing_uses_spawn_context_when_unmocked(monkeypatch):
    """Unmocked CPU stress workers must use a spawn context to avoid fork-in-thread deadlocks."""
    import multiprocessing as mp
    from types import SimpleNamespace
    import hwscan.core.stress_test as st_mod

    engine = StressTestEngine()
    used_contexts = []
    real_get_context = mp.get_context

    class _FakeSpawnCtx:
        def __init__(self):
            self.real = real_get_context("spawn")

        def Event(self):
            return self.real.Event()

        def Process(self, *args, **kwargs):
            from unittest.mock import MagicMock
            proc = MagicMock()
            proc.is_alive.return_value = False
            return proc

    def capture_ctx(method=None):
        used_contexts.append(method)
        if method == "spawn":
            return _FakeSpawnCtx()
        return real_get_context(method)

    monkeypatch.setattr(st_mod.mp, "get_context", capture_ctx)
    monkeypatch.setattr(st_mod.os, "cpu_count", lambda: 1)
    monkeypatch.setattr(st_mod.psutil, "cpu_percent", lambda interval=0.5: (time.sleep(0.05), 10.0)[1])
    monkeypatch.setattr(st_mod.psutil, "virtual_memory", lambda: SimpleNamespace(percent=40.0))
    monkeypatch.setattr(st_mod.psutil, "cpu_freq", lambda: SimpleNamespace(current=3000.0))
    monkeypatch.setattr(engine, "get_cpu_temperature", lambda: 52.0)
    monkeypatch.setattr(engine, "get_gpu_temperature", lambda: 50)
    monkeypatch.setattr(engine, "get_gpu_utilization", lambda: 0)

    completed = []
    engine.start_test(duration_seconds=1, test_cpu=True, test_ram=False, test_disk=False, test_gpu=False, on_completion=completed.append)
    t0 = time.monotonic()
    while (engine.is_running or not completed) and (time.monotonic() - t0) < 4.0:
        time.sleep(0.05)
    assert "spawn" in used_contexts
    assert len(completed) == 1
    assert completed[0]["passed"] is True




