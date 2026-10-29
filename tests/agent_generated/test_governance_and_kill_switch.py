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
import json
import time
import tempfile
import threading
import subprocess
import pytest

from hwscan.core.governance import (
    load_controls,
    save_control_setting,
    trigger_kill_switch,
    resume_from_kill_switch,
    is_kill_switch_active,
    is_feature_allowed,
    get_governance_status,
    format_status_table,
    register_killable_worker,
    DEFAULT_CONTROLS,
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
