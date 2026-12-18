"""Tests for fail-safe restrictive governance flags and cleanup kill-switch blocking."""

import ctypes
import json
import os
import sys
from unittest.mock import MagicMock, patch
import pytest

from hwscan.core import governance
import hwscan.core.cleanup as cleanup_mod
import hwscan.core.deep_cleanup as deep_cleanup_mod
import hwscan.cli as cli_mod


@pytest.fixture(autouse=True)
def clean_governance_state():
    """Ensure clean governance runtime state before and after every test."""
    governance.clear_runtime_overrides()
    governance._KILL_SWITCH_ACTIVE.clear()
    yield
    governance.clear_runtime_overrides()
    governance._KILL_SWITCH_ACTIVE.clear()


def test_restrictive_flags_stay_true_under_active_kill_switch(tmp_path):
    """Kill switch active must keep restrictive/protective flags True (never live cleanup)."""
    cfg = tmp_path / "controls.json"
    cfg.write_text(
        json.dumps(
            {
                "master_kill_switch": True,
                "require_cleanup_dry_run": False,
                "allow_thermal_auto_abort": False,
                "allow_single_instance_lock": False,
                "allow_stress_engine": True,
            }
        ),
        encoding="utf-8",
    )
    governance.set_runtime_override("require_cleanup_dry_run", False)
    governance.set_runtime_override("allow_stress_engine", True)

    assert governance.is_feature_allowed("require_cleanup_dry_run", str(cfg)) is True
    assert governance.is_feature_allowed("allow_thermal_auto_abort", str(cfg)) is True
    assert governance.is_feature_allowed("allow_single_instance_lock", str(cfg)) is True
    assert governance.is_feature_allowed("allow_stress_engine", str(cfg)) is False


def test_restrictive_flags_fail_safe_on_unreadable_or_corrupt_config_or_exception(tmp_path, monkeypatch):
    """Corrupt, non-dict, unreadable config or exceptions must enforce dry_run=True."""
    bad_cfg = tmp_path / "controls.json"
    bad_cfg.write_text("{corrupt json", encoding="utf-8")
    assert governance.is_feature_allowed("require_cleanup_dry_run", str(bad_cfg)) is True
    assert governance.is_feature_allowed("allow_thermal_auto_abort", str(bad_cfg)) is True
    assert governance.is_feature_allowed("allow_stress_engine", str(bad_cfg)) is False

    list_cfg = tmp_path / "controls_list.json"
    list_cfg.write_text('["not", "a", "dict"]', encoding="utf-8")
    assert governance.is_feature_allowed("require_cleanup_dry_run", str(list_cfg)) is True

    monkeypatch.setattr(governance, "load_controls", lambda *_a, **_kw: (_ for _ in ()).throw(PermissionError("denied")))
    assert governance.is_feature_allowed("require_cleanup_dry_run", str(bad_cfg)) is True
    assert governance.is_feature_allowed("allow_thermal_auto_abort", str(bad_cfg)) is True
    assert governance.is_feature_allowed("allow_stress_engine", str(bad_cfg)) is False


@pytest.mark.parametrize(
    "fn_name",
    [
        "clean_storage",
        "clean_ram",
        "clean_cpu",
        "clean_network_cache",
        "run_full_system_cleanup",
    ],
)
def test_cleanup_paths_blocked_under_active_kill_switch_even_with_dry_run_false(tmp_path, monkeypatch, fn_name):
    """Every public cleanup.py function must block cleanly under kill switch even if dry_run=False."""
    cfg = tmp_path / "controls.json"
    monkeypatch.setenv("HARDWARE_GAUNTLET_CONTROLS", str(cfg))
    governance.trigger_kill_switch(config_path=str(cfg), source="test")

    mock_remove_dir = MagicMock(return_value=(0, 0, 0))
    mock_ps = MagicMock(return_value=MagicMock(stdout="", returncode=0))
    mock_subproc = MagicMock(return_value=MagicMock(stdout="", returncode=0))
    mock_empty_ws = MagicMock(side_effect=AssertionError("EmptyWorkingSet must not run"))

    monkeypatch.setattr(cleanup_mod, "_safe_remove_dir_contents", mock_remove_dir)
    monkeypatch.setattr(cleanup_mod, "_run_powershell", mock_ps)
    monkeypatch.setattr(cleanup_mod.subprocess, "run", mock_subproc)
    monkeypatch.setattr(cleanup_mod.psutil, "process_iter", lambda *_a, **_kw: (_ for _ in ()).throw(AssertionError("process_iter must not run")))
    if hasattr(ctypes, "windll"):
        monkeypatch.setattr(ctypes.windll.psapi, "EmptyWorkingSet", mock_empty_ws, raising=False)

    fn = getattr(cleanup_mod, fn_name)
    logs = []
    res = fn(log_fn=logs.append, dry_run=False)

    assert res["blocked"] is True
    assert res["success"] is False
    assert res["dry_run"] is True
    assert mock_remove_dir.call_count == 0
    assert mock_ps.call_count == 0
    assert mock_subproc.call_count == 0
    assert any("blocked" in line.lower() or "kill switch" in line.lower() for line in logs)


@pytest.mark.parametrize(
    "fn_name",
    [
        "clean_component_store",
        "clean_driver_and_kernel_store",
        "optimize_system_storage_overhead",
        "clean_developer_caches",
        "run_deep_system_optimization",
    ],
)
def test_deep_cleanup_paths_blocked_under_active_kill_switch_even_with_dry_run_false(tmp_path, monkeypatch, fn_name):
    """Every public deep_cleanup.py function must block cleanly under kill switch even if dry_run=False."""
    cfg = tmp_path / "controls.json"
    monkeypatch.setenv("HARDWARE_GAUNTLET_CONTROLS", str(cfg))
    governance.trigger_kill_switch(config_path=str(cfg), source="test")

    mock_remove_dir = MagicMock(return_value=(0, 0, 0))
    mock_run_cmd = MagicMock(side_effect=AssertionError("run_command must not run"))
    mock_subproc = MagicMock(side_effect=AssertionError("subprocess.run must not run"))

    monkeypatch.setattr(deep_cleanup_mod, "_safe_remove_dir_contents", mock_remove_dir)
    monkeypatch.setattr(deep_cleanup_mod, "run_command", mock_run_cmd)
    monkeypatch.setattr(deep_cleanup_mod.subprocess, "run", mock_subproc)
    monkeypatch.setattr(deep_cleanup_mod, "is_admin", lambda: True)

    fn = getattr(deep_cleanup_mod, fn_name)
    logs = []
    res = fn(log_fn=logs.append, dry_run=False)

    assert res["blocked"] is True
    assert res["success"] is False
    assert res["dry_run"] is True
    assert mock_remove_dir.call_count == 0
    assert mock_run_cmd.call_count == 0
    assert mock_subproc.call_count == 0
    assert any("blocked" in line.lower() or "kill switch" in line.lower() for line in logs)


@pytest.mark.parametrize(
    "fn_name",
    [
        "clean_storage",
        "clean_component_store",
        "clean_driver_and_kernel_store",
        "optimize_system_storage_overhead",
        "clean_developer_caches",
        "run_full_system_cleanup",
        "run_deep_system_optimization",
    ],
)
def test_cleanup_paths_default_to_dry_run_when_governance_raises(monkeypatch, fn_name):
    """If reading require_cleanup_dry_run raises an exception, cleanup must stay dry-run."""
    monkeypatch.setattr(governance, "is_kill_switch_active", lambda *_a, **_kw: False)
    monkeypatch.setattr(
        governance,
        "is_feature_allowed",
        lambda *_a, **_kw: (_ for _ in ()).throw(RuntimeError("governance read error")),
    )
    monkeypatch.setattr(cleanup_mod, "_safe_remove_dir_contents", lambda *_a, **_kw: (0, 0, 0))
    monkeypatch.setattr(cleanup_mod, "_run_powershell", lambda *_a, **_kw: MagicMock(stdout="", returncode=0))
    monkeypatch.setattr(cleanup_mod.subprocess, "run", lambda *_a, **_kw: MagicMock(stdout="", returncode=0))
    monkeypatch.setattr(cleanup_mod.psutil, "process_iter", lambda *_a, **_kw: iter([]))
    monkeypatch.setattr(cleanup_mod.time, "sleep", lambda *_a: None)
    monkeypatch.setattr(deep_cleanup_mod, "_safe_remove_dir_contents", lambda *_a, **_kw: (0, 0, 0))
    monkeypatch.setattr(deep_cleanup_mod, "run_command", lambda *_a, **_kw: "")
    monkeypatch.setattr(deep_cleanup_mod.subprocess, "run", lambda *_a, **_kw: MagicMock(stdout="", returncode=0))
    monkeypatch.setattr(deep_cleanup_mod, "is_admin", lambda: True)
    monkeypatch.setattr(os.path, "exists", lambda _p: False)

    target_mod = cleanup_mod if hasattr(cleanup_mod, fn_name) else deep_cleanup_mod
    res = getattr(target_mod, fn_name)()
    assert res["dry_run"] is True


@pytest.mark.parametrize(
    "fn_name",
    [
        "clean_storage",
        "clean_ram",
        "clean_cpu",
        "clean_network_cache",
        "run_full_system_cleanup",
        "clean_component_store",
        "clean_driver_and_kernel_store",
        "optimize_system_storage_overhead",
        "clean_developer_caches",
        "run_deep_system_optimization",
    ],
)
def test_cleanup_blocks_fail_closed_when_kill_switch_check_raises(monkeypatch, fn_name):
    """If is_kill_switch_active raises, every cleanup path must fail closed and block live runs."""
    monkeypatch.setattr(
        governance,
        "is_kill_switch_active",
        lambda *_a, **_kw: (_ for _ in ()).throw(OSError("unreadable lock/config")),
    )
    monkeypatch.setattr(cleanup_mod, "_safe_remove_dir_contents", MagicMock(side_effect=AssertionError("must not run")))
    monkeypatch.setattr(deep_cleanup_mod, "_safe_remove_dir_contents", MagicMock(side_effect=AssertionError("must not run")))
    monkeypatch.setattr(cleanup_mod.subprocess, "run", MagicMock(side_effect=AssertionError("must not run")))
    monkeypatch.setattr(deep_cleanup_mod.subprocess, "run", MagicMock(side_effect=AssertionError("must not run")))

    target_mod = cleanup_mod if hasattr(cleanup_mod, fn_name) else deep_cleanup_mod
    res = getattr(target_mod, fn_name)(dry_run=False)
    assert res["blocked"] is True
    assert res["success"] is False
    assert res["dry_run"] is True


def test_cli_cleanup_confirm_blocked_while_kill_switch_active(tmp_path, monkeypatch, capsys):
    """CLI --cleanup-confirm must refuse and exit non-zero while kill switch is active."""
    cfg = tmp_path / "controls.json"
    monkeypatch.setenv("HARDWARE_GAUNTLET_CONTROLS", str(cfg))
    governance.trigger_kill_switch(config_path=str(cfg), source="test")

    monkeypatch.setattr(sys, "argv", ["hwscan", "--cleanup-confirm", "--cli"])
    with pytest.raises(SystemExit) as exc_info:
        cli_mod.main()

    assert exc_info.value.code != 0
    captured = capsys.readouterr()
    assert "kill switch" in (captured.out + captured.err).lower()
    assert governance.is_feature_allowed("require_cleanup_dry_run", str(cfg)) is True


def test_gui_cleanup_blocked_while_kill_switch_active(tmp_path, monkeypatch, tk_session_root):
    """GUI cleanup actions, buttons, and PowerShell cleanup helper must block when kill switch is active."""
    import tkinter as tk
    import hwscan.gui as gui_mod

    cfg = tmp_path / "controls.json"
    monkeypatch.setenv("HARDWARE_GAUNTLET_CONTROLS", str(cfg))
    governance.trigger_kill_switch(config_path=str(cfg), source="test")

    # Helper method check
    app = gui_mod.HardwareGauntletGUI()
    blocked, reason = app.is_cleanup_blocked("Storage Purge")
    assert blocked is True
    assert "kill switch" in reason.lower()

    # execute_powershell_cleanup must also block without running Popen
    with patch("hwscan.gui.subprocess.Popen", side_effect=AssertionError("Popen must not run")):
        code, _out, err = gui_mod.execute_powershell_cleanup("Write-Output 'never'")
        assert code != 0
        assert "kill switch" in err.lower()

    # Live _run_tkinter UI button check: clicking cleanup buttons shows warning and never runs cleanup
    created_buttons = []
    orig_pill_init = gui_mod.PillButton.__init__

    def capture_pill(self, *args, **kwargs):
        orig_pill_init(self, *args, **kwargs)
        created_buttons.append(self)

    warnings = []
    monkeypatch.setattr(gui_mod.PillButton, "__init__", capture_pill)
    monkeypatch.setattr(gui_mod.messagebox, "showwarning", lambda title, msg: warnings.append((title, msg)))
    monkeypatch.setattr(gui_mod.messagebox, "askyesno", lambda *_a, **_kw: (_ for _ in ()).throw(AssertionError("askyesno must not run")))

    for mod_attr in ("clean_storage", "clean_ram", "clean_cpu", "clean_network_cache", "run_full_system_cleanup",
                     "clean_component_store", "clean_driver_and_kernel_store", "optimize_system_storage_overhead",
                     "clean_developer_caches", "run_deep_system_optimization"):
        monkeypatch.setattr(gui_mod, mod_attr, MagicMock(side_effect=AssertionError(f"{mod_attr} must not run")) if mod_attr != "clean_storage" else MagicMock(return_value={"blocked": True, "freed_bytes": 0, "freed_str": "0 B"}))

    target_labels = {
        "TRIM RAM",
        "PURGE STORAGE",
        "🚀 DEEP OS CLEANUP",
        "⚡ STANDARD OPTIMIZE",
        "RECLAIM RAM",
        "OPTIMIZE CPU",
        "FLUSH DNS",
        "CLEAN STORE",
        "AUDIT DRIVERS",
        "TRIM OVERHEAD",
        "PURGE DEV CACHES",
    }

    fake_root = tk.Toplevel(tk_session_root)
    fake_root.withdraw()

    def run_buttons_then_close():
        triggered = 0
        for btn in created_buttons:
            if btn.text in target_labels and callable(btn.command):
                btn.command()
                triggered += 1
        assert triggered >= len(target_labels)
        try:
            fake_root.destroy()
        except tk.TclError:
            pass

    monkeypatch.setattr(fake_root, "mainloop", run_buttons_then_close)
    monkeypatch.setattr(tk, "Tk", lambda *_a, **_kw: fake_root)
    # Prevent background scan thread on launch from racing teardown
    monkeypatch.setattr(app.engine, "run_full_scan", MagicMock())
    app._run_tkinter()
    assert len(warnings) >= len(target_labels)
    assert all("kill switch" in msg.lower() for _t, msg in warnings)
