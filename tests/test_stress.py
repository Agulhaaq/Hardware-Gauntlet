"""Unit tests for StressTestEngine in hwscan.core.stress_test."""

import time
from unittest.mock import patch
from hwscan.core.stress_test import StressTestEngine


def test_stress_engine_initial_state():
    engine = StressTestEngine()
    assert not engine.is_running
    # Verify GPU methods do not raise exceptions
    temp = engine.get_gpu_temperature()
    assert temp is None or isinstance(temp, int)
    util = engine.get_gpu_utilization()
    assert util is None or isinstance(util, int)


def test_stress_engine_execution_and_completion():
    engine = StressTestEngine()
    telemetry_events = []
    completion_events = []

    def on_telemetry(data):
        telemetry_events.append(data)

    def on_completion(summary):
        completion_events.append(summary)

    # Run for 1 second with low RAM allocation (16 MB) under mocked thermal telemetry
    with patch.object(engine, "get_cpu_temperature", return_value=55.0):
        engine.start_test(
            duration_seconds=1,
            test_cpu=True,
            test_ram=True,
            test_disk=False,
            ram_mb=16,
            on_telemetry=on_telemetry,
            on_completion=on_completion,
        )

        assert engine.is_running

        # Wait for completion (max 8 seconds)
        t0 = time.time()
        while engine.is_running and (time.time() - t0) < 8.0:
            time.sleep(0.1)

    assert not engine.is_running
    assert len(completion_events) == 1
    summary = completion_events[0]
    assert "stability_status" in summary
    assert "PASSED" in summary["stability_status"] or "FAILED" in summary["stability_status"]
    assert "peak_cpu_load" in summary
    assert "total_elapsed" in summary

    # Telemetry should have captured at least 1 update
    if telemetry_events:
        t = telemetry_events[0]
        assert "cpu_percent" in t
        assert "progress_percent" in t


def test_stress_engine_manual_stop():
    engine = StressTestEngine()

    with patch.object(engine, "get_cpu_temperature", return_value=55.0):
        engine.start_test(
            duration_seconds=30,
            test_cpu=True,
            test_ram=False,
            test_disk=False,
        )
        assert engine.is_running
        time.sleep(0.3)
        engine.stop_test()
        assert not engine.is_running


def test_stress_engine_gpu_vram_torture():
    engine = StressTestEngine()
    completion_events = []

    with patch.object(engine, "get_gpu_temperature", return_value=55):
        engine.start_test(
            duration_seconds=1,
            test_cpu=False,
            test_ram=False,
            test_disk=False,
            test_gpu=True,
            gpu_vram_mb=32,
            on_completion=lambda s: completion_events.append(s),
        )
        assert engine.is_running

        t0 = time.time()
        while engine.is_running and (time.time() - t0) < 8.0:
            time.sleep(0.1)

    assert not engine.is_running
    assert len(completion_events) == 1
    summary = completion_events[0]
    assert "gpu_vram_tested_mb" in summary
    assert "gpu_backend" in summary
    assert summary["gpu_backend"] in ("OpenCL VRAM", "Compute Sim")
    assert "PASSED" in summary["stability_status"]


def test_stress_engine_cpu_multiprocessing_workers():
    engine = StressTestEngine()
    with patch.object(engine, "get_cpu_temperature", return_value=55.0):
        engine.start_test(
            duration_seconds=5,
            test_cpu=True,
            test_ram=False,
            test_disk=False,
            test_gpu=False
        )
        assert engine.is_running
        time.sleep(0.5)

        # Verify multiprocessing workers or threads were launched
        with engine._state_lock:
            procs = list(engine._cpu_processes)

        # Stop test cleanly
        engine.stop_test()
        assert not engine.is_running

        # Confirm all spawned child processes are stopped
        for p in procs:
            assert not p.is_alive()

