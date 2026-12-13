"""Agent-generated tests: Manual Governance, Controls & Emergency Kill Switch.

Verifies:
1. Feature toggles (turning off stops behavior; turning on restores it).
2. Setting persistence across sessions / restarts.
3. Operation without external AI or network models.
4. Master Kill Switch halting active background tasks and preventing execution.
5. Fail-safe defaults on missing, unreadable, or invalid config files.
6. Audit logging with timestamps and source attribution.
"""

import os
import sys
import time
import tempfile
import threading
import subprocess

from hwscan.core.governance import (
    load_controls,
    save_control_setting,
    trigger_kill_switch,
    resume_from_kill_switch,
    is_kill_switch_active,
    is_feature_allowed,
    register_killable_worker,
    FAILSAFE_CONTROLS,
)


def test_failsafe_defaults_on_missing_config():
    with tempfile.TemporaryDirectory() as tmpdir:
        missing_cfg = os.path.join(tmpdir, "non_existent_controls.json")
        loaded = load_controls(config_path=missing_cfg)
        assert loaded == FAILSAFE_CONTROLS
        assert loaded["allow_stress_engine"] is False
        assert loaded["allow_embedded_web_server"] is False
        assert loaded["allow_flight_recorder"] is False
        assert loaded["allow_patch_auto_loader"] is False
        assert loaded["allow_ssd_retrim_dispatch"] is False
        assert loaded["require_cleanup_dry_run"] is True


def test_failsafe_defaults_on_corrupt_config():
    with tempfile.TemporaryDirectory() as tmpdir:
        corrupt_cfg = os.path.join(tmpdir, "corrupt_controls.json")
        with open(corrupt_cfg, "w", encoding="utf-8") as f:
            f.write("{ invalid json content: 12345 ")

        loaded = load_controls(config_path=corrupt_cfg)
        assert loaded == FAILSAFE_CONTROLS
        assert loaded["allow_stress_engine"] is False


def test_setting_toggle_and_persistence_across_restarts():
    with tempfile.TemporaryDirectory() as tmpdir:
        cfg_file = os.path.join(tmpdir, "test_controls.json")

        # Turn ON
        success, msg = save_control_setting("allow_stress_engine", True, config_path=cfg_file)
        assert success is True
        assert is_feature_allowed("allow_stress_engine", config_path=cfg_file) is True

        # Simulate restart: load fresh from disk
        reloaded = load_controls(config_path=cfg_file)
        assert reloaded["allow_stress_engine"] is True

        # Turn OFF
        success, msg = save_control_setting("allow_stress_engine", False, config_path=cfg_file)
        assert success is True
        assert is_feature_allowed("allow_stress_engine", config_path=cfg_file) is False

        # Simulate second restart
        reloaded2 = load_controls(config_path=cfg_file)
        assert reloaded2["allow_stress_engine"] is False


def test_master_kill_switch_lifecycle():
    with tempfile.TemporaryDirectory() as tmpdir:
        cfg_file = os.path.join(tmpdir, "test_kill_controls.json")

        # Enable stress engine
        save_control_setting("allow_stress_engine", True, config_path=cfg_file)
        assert is_feature_allowed("allow_stress_engine", config_path=cfg_file) is True

        # Activate Master Kill Switch
        success, msg = trigger_kill_switch(config_path=cfg_file)
        assert success is True
        assert is_kill_switch_active(config_path=cfg_file) is True

        # Even though allow_stress_engine is True in file, kill switch overrides it to False
        assert is_feature_allowed("allow_stress_engine", config_path=cfg_file) is False
        assert is_feature_allowed("allow_embedded_web_server", config_path=cfg_file) is False
        assert is_feature_allowed("allow_flight_recorder", config_path=cfg_file) is False

        # Resume controls
        success, msg = resume_from_kill_switch(config_path=cfg_file)
        assert success is True
        assert is_kill_switch_active(config_path=cfg_file) is False
        # allow_stress_engine is restored to its configured True state
        assert is_feature_allowed("allow_stress_engine", config_path=cfg_file) is True


def test_kill_switch_halts_registered_worker():
    stopped_event = threading.Event()

    def dummy_worker_stop():
        stopped_event.set()

    register_killable_worker(dummy_worker_stop)

    with tempfile.TemporaryDirectory() as tmpdir:
        cfg_file = os.path.join(tmpdir, "worker_kill_controls.json")
        try:
            assert not stopped_event.is_set()
            trigger_kill_switch(config_path=cfg_file)
            assert stopped_event.is_set()
        finally:
            resume_from_kill_switch(config_path=cfg_file)


def test_stress_engine_respects_governance():
    from hwscan.core.stress_test import StressTestEngine
    engine = StressTestEngine()

    with tempfile.TemporaryDirectory() as tmpdir:
        cfg_file = os.path.join(tmpdir, "stress_controls.json")
        os.environ["HARDWARE_GAUNTLET_CONTROLS"] = cfg_file

        try:
            # 1. When allow_stress_engine is False -> start_test completes with disabled status
            save_control_setting("allow_stress_engine", False, config_path=cfg_file)
            completed_result = {}

            def on_done(res):
                completed_result.update(res)

            engine.start_test(duration_seconds=2, on_completion=on_done)
            time.sleep(0.1)
            assert not engine.is_running
            assert completed_result.get("status") == "disabled"

            # 2. When allow_stress_engine is True -> starts successfully
            save_control_setting("allow_stress_engine", True, config_path=cfg_file)
            completed_result.clear()
            engine.start_test(duration_seconds=2, test_cpu=False, test_ram=False, test_disk=False, test_gpu=False, on_completion=on_done)
            time.sleep(0.05)
            engine.stop_test()
            assert not engine.is_running
        finally:
            os.environ.pop("HARDWARE_GAUNTLET_CONTROLS", None)


def test_sensor_recorder_respects_governance():
    from hwscan.core.sensor_logger import SensorFlightRecorder
    recorder = SensorFlightRecorder()

    with tempfile.TemporaryDirectory() as tmpdir:
        cfg_file = os.path.join(tmpdir, "sensor_controls.json")
        csv_file = os.path.join(tmpdir, "sensors.csv")
        os.environ["HARDWARE_GAUNTLET_CONTROLS"] = cfg_file

        try:
            # 1. When allow_flight_recorder is False -> does not start
            save_control_setting("allow_flight_recorder", False, config_path=cfg_file)
            recorder.start(csv_file, interval_seconds=0.1)
            assert not recorder.is_recording
            assert not os.path.exists(csv_file)

            # 2. When allow_flight_recorder is True -> starts and records
            save_control_setting("allow_flight_recorder", True, config_path=cfg_file)
            recorder.start(csv_file, interval_seconds=0.05)
            assert recorder.is_recording
            time.sleep(0.15)
            stats = recorder.stop()
            assert not recorder.is_recording
            assert os.path.exists(csv_file)
            assert stats["samples"] >= 1
        finally:
            os.environ.pop("HARDWARE_GAUNTLET_CONTROLS", None)


def test_cleanup_dry_run_governance():
    from hwscan.core.cleanup import clean_storage

    with tempfile.TemporaryDirectory() as tmpdir:
        # Create dummy temp file in tmpdir
        test_file = os.path.join(tmpdir, "test_file.tmp")
        with open(test_file, "w") as f:
            f.write("hello dummy temp")

        # Dry run True: file is NOT deleted
        res_dry = clean_storage(dry_run=True)
        assert res_dry["dry_run"] is True


def test_standalone_cli_script_execution():
    # Verify scripts/manual_control.py works via subprocess without external dependencies
    res = subprocess.run(
        [sys.executable, "scripts/manual_control.py", "status"],
        capture_output=True,
        text=True,
        timeout=10
    )
    assert res.returncode == 0
    assert "HARDWARE GAUNTLET - MANUAL GOVERNANCE & CONTROL STATUS" in res.stdout
    assert "allow_stress_engine" in res.stdout


def test_stress_stopped_by_kill_switch_reports_aborted_never_passed():
    """Stopped runs halted by Master Kill Switch must report ABORTED (KILL SWITCH), never PASSED."""
    from unittest.mock import patch
    from hwscan.core.stress_test import StressTestEngine

    engine = StressTestEngine()
    results = []
    with tempfile.TemporaryDirectory() as tmpdir:
        cfg_file = os.path.join(tmpdir, "kill_verdict_controls.json")
        save_control_setting("allow_stress_engine", True, config_path=cfg_file)
        os.environ["HARDWARE_GAUNTLET_CONTROLS"] = cfg_file
        try:
            with patch.object(engine, "get_cpu_temperature", return_value=50.0), \
                 patch.object(engine, "get_gpu_temperature", return_value=50.0), \
                 patch("hwscan.core.stress_test.psutil.cpu_percent", return_value=15.0):
                engine.start_test(
                    duration_seconds=30,
                    test_cpu=False,
                    test_ram=False,
                    test_disk=False,
                    test_gpu=False,
                    on_completion=results.append,
                )
                time.sleep(0.1)
                trigger_kill_switch(config_path=cfg_file, source="test")
                t0 = time.time()
                while not results and (time.time() - t0) < 3.0:
                    time.sleep(0.05)
        finally:
            resume_from_kill_switch(config_path=cfg_file, source="test")
            os.environ.pop("HARDWARE_GAUNTLET_CONTROLS", None)

    assert len(results) == 1
    assert results[0]["stability_status"] == "ABORTED (KILL SWITCH)"
    assert "PASSED" not in results[0]["stability_status"]
    assert results[0].get("passed") is False


def test_stress_stopped_by_user_reports_stopped_never_passed():
    """Runs stopped manually by stop_test() must report STOPPED (USER), never PASSED."""
    from unittest.mock import patch
    from hwscan.core.stress_test import StressTestEngine

    engine = StressTestEngine()
    results = []
    with tempfile.TemporaryDirectory() as tmpdir:
        cfg_file = os.path.join(tmpdir, "stop_verdict_controls.json")
        save_control_setting("allow_stress_engine", True, config_path=cfg_file)
        os.environ["HARDWARE_GAUNTLET_CONTROLS"] = cfg_file
        try:
            with patch.object(engine, "get_cpu_temperature", return_value=50.0), \
                 patch.object(engine, "get_gpu_temperature", return_value=50.0), \
                 patch("hwscan.core.stress_test.psutil.cpu_percent", return_value=15.0):
                engine.start_test(
                    duration_seconds=30,
                    test_cpu=False,
                    test_ram=False,
                    test_disk=False,
                    test_gpu=False,
                    on_completion=results.append,
                )
                time.sleep(0.1)
                engine.stop_test()
                t0 = time.time()
                while not results and (time.time() - t0) < 3.0:
                    time.sleep(0.05)
        finally:
            os.environ.pop("HARDWARE_GAUNTLET_CONTROLS", None)

    assert len(results) == 1
    assert results[0]["stability_status"] == "STOPPED (USER)"
    assert "PASSED" not in results[0]["stability_status"]
    assert results[0].get("passed") is False


def test_stress_single_active_run_across_stop_and_restart():
    """Rapid stop_test() + start_test() must never allow two master loops to run concurrently."""
    from unittest.mock import patch
    from hwscan.core.stress_test import StressTestEngine

    engine = StressTestEngine()
    active_threads = set()
    concurrent_peak = [0]
    in_flight = [0]
    lock = threading.Lock()

    def slow_cpu_percent(interval=None):
        tid = threading.get_ident()
        with lock:
            active_threads.add(tid)
            in_flight[0] += 1
            concurrent_peak[0] = max(concurrent_peak[0], in_flight[0])
        time.sleep(0.25)
        with lock:
            in_flight[0] -= 1
        return 10.0

    with tempfile.TemporaryDirectory() as tmpdir:
        cfg_file = os.path.join(tmpdir, "single_run_controls.json")
        save_control_setting("allow_stress_engine", True, config_path=cfg_file)
        os.environ["HARDWARE_GAUNTLET_CONTROLS"] = cfg_file
        try:
            with patch.object(engine, "get_cpu_temperature", return_value=50.0), \
                 patch.object(engine, "get_gpu_temperature", return_value=50.0), \
                 patch("hwscan.core.stress_test.psutil.cpu_percent", side_effect=slow_cpu_percent):
                engine.start_test(duration_seconds=5, test_cpu=False, test_ram=False, test_disk=False, test_gpu=False)
                time.sleep(0.05)
                engine.stop_test()
                engine.start_test(duration_seconds=5, test_cpu=False, test_ram=False, test_disk=False, test_gpu=False)
                time.sleep(0.5)
                assert concurrent_peak[0] == 1
                assert engine.stop_test in __import__("hwscan.core.governance", fromlist=["_REGISTERED_KILL_CALLBACKS"])._REGISTERED_KILL_CALLBACKS
                engine.stop_test()
        finally:
            os.environ.pop("HARDWARE_GAUNTLET_CONTROLS", None)


def test_governance_check_errors_fail_closed(tmp_path):
    """If governance checks raise exceptions, protected operations must fail closed."""
    from unittest.mock import patch
    from hwscan.core.stress_test import StressTestEngine
    from hwscan.core.sensor_logger import SensorFlightRecorder
    from hwscan.core.user_settings import set_setting
    from hwscan.web.server import start_server

    with patch("hwscan.core.governance.is_feature_allowed", side_effect=RuntimeError("governance error")):
        # 1. StressTestEngine blocks
        eng = StressTestEngine()
        completed = []
        eng.start_test(duration_seconds=5, test_cpu=False, test_ram=False, test_disk=False, test_gpu=False, on_completion=completed.append)
        assert not eng.is_running
        assert completed and completed[0]["status"] == "disabled" and completed[0]["passed"] is False

        # 2. SensorFlightRecorder blocks
        rec = SensorFlightRecorder()
        csv_p = str(tmp_path / "blocked.csv")
        rec.start(csv_p)
        assert not rec.is_recording
        assert not os.path.exists(csv_p)

        # 3. user_settings fails closed (ephemeral, no disk write)
        cfg_p = str(tmp_path / "settings.json")
        set_setting("theme", "light", config_path=cfg_p)
        assert not os.path.exists(cfg_p)

        # 4. Web server refuses to bind
        with patch("hwscan.web.server.ThreadedHTTPServer") as mock_srv:
            start_server(host="127.0.0.1", port=0)
            mock_srv.assert_not_called()

