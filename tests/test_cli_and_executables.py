"""Integration tests for Hardware Gauntlet CLI and executables."""

import glob
import json
import os
import sys
import subprocess
import pytest


def test_cli_version_flag():
    from hwscan import __version__

    result = subprocess.run(
        [sys.executable, "-m", "hwscan.cli", "--version"],
        capture_output=True,
        text=True
    )
    assert result.returncode == 0
    assert "Hardware Gauntlet" in result.stdout
    assert f"v{__version__}" in result.stdout
    assert "1.1.0-rc1" in result.stdout


def test_cli_health_check_flag():
    result = subprocess.run(
        [sys.executable, "-m", "hwscan.cli", "--health"],
        capture_output=True,
        text=True
    )
    assert result.returncode in (0, 1)
    assert "Hardware Health Score:" in result.stdout


def test_cli_json_stdout():
    result = subprocess.run(
        [sys.executable, "-m", "hwscan.cli", "--json", "-"],
        capture_output=True,
        text=True
    )
    assert result.returncode == 0
    data = json.loads(result.stdout)
    assert "system" in data
    assert "cpu" in data
    assert "memory" in data
    assert "health_score" in data


def test_cli_csv_stdout():
    result = subprocess.run(
        [sys.executable, "-m", "hwscan.cli", "--csv", "-"],
        capture_output=True,
        text=True
    )
    assert result.returncode == 0
    assert "Category,Subsystem,Property,Value,Unit_or_Details" in result.stdout
    assert "Operating System" in result.stdout
    assert "Processor" in result.stdout


def test_cli_bundle_and_ephemeral(tmp_path):
    bundle_target = str(tmp_path / "cli_test_bundle.zip")
    result = subprocess.run(
        [sys.executable, "-m", "hwscan.cli", "--ephemeral", "--bundle", bundle_target],
        capture_output=True,
        text=True
    )
    assert result.returncode == 0
    assert "Complete diagnostic bundle archive generated:" in result.stdout
    assert os.path.exists(bundle_target)
    assert os.path.getsize(bundle_target) > 0


def test_standalone_executable_exists():
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    candidates = [
        os.path.join(base_dir, "HardwareGauntlet.exe"),
        os.path.join(base_dir, "dist", "HardwareGauntlet.exe"),
        os.path.join(base_dir, "hwscan-linux-x64"),
        os.path.join(base_dir, "dist", "hwscan-linux-x64"),
        *glob.glob(os.path.join(base_dir, "hwscan-linux-*")),
        *glob.glob(os.path.join(base_dir, "dist", "hwscan-linux-*")),
    ]
    found = next((p for p in candidates if os.path.exists(p)), None)
    if not found:
        in_ci = bool(os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS"))
        if in_ci or sys.platform != "win32":
            pytest.skip("Standalone binary not built in source-only checkout before running build.py")
        raise AssertionError(f"Missing standalone executable in {base_dir}")
    assert os.path.getsize(found) > 10_000_000


def test_cli_invalid_port():
    result = subprocess.run(
        [sys.executable, "-m", "hwscan.cli", "--web", "--port", "99999"],
        capture_output=True,
        text=True
    )
    assert result.returncode != 0
    assert "Invalid port" in result.stdout or "Invalid port" in result.stderr


def test_ci_workflow_runs_mypy_ruff_and_pip_audit():
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ci_path = os.path.join(base_dir, ".github", "workflows", "ci.yml")
    assert os.path.exists(ci_path), "Missing .github/workflows/ci.yml"
    with open(ci_path, "r", encoding="utf-8") as fh:
        ci_text = fh.read()

    for pkg in ("mypy", "ruff", "pip-audit"):
        assert pkg in ci_text, f"CI workflow must install and run {pkg}"

    assert "mypy hwscan/ --ignore-missing-imports --follow-imports=skip --no-site-packages" in ci_text
    assert (
        "ruff check --select F821,F811,F401,F841,E9,B,PLW0602,RUF012,RUF013 "
        "hwscan/ tests/ scripts/ build.py setup.py"
    ) in ci_text
    assert "pip-audit -r requirements.lock" in ci_text


def test_python_311_minimum_enforced_and_documented(capsys):
    import hwscan

    with pytest.raises(SystemExit) as exc_info:
        hwscan.check_python_version((3, 10, 14))
    assert exc_info.value.code == 1
    captured = capsys.readouterr()
    assert "Python 3.11 or newer" in captured.err

    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(base_dir, "pyproject.toml"), "r", encoding="utf-8") as fh:
        pyproject_text = fh.read()
    assert 'requires-python = ">=3.11"' in pyproject_text
    assert "Programming Language :: Python :: 3.11" in pyproject_text
    assert "Programming Language :: Python :: 3.10" not in pyproject_text

    for wf in (".github/workflows/ci.yml", ".github/workflows/build-and-release.yml"):
        with open(os.path.join(base_dir, wf), "r", encoding="utf-8") as fh:
            wf_text = fh.read()
        assert '"3.10"' not in wf_text
        assert '["3.11", "3.12", "3.13"]' in wf_text

    for launcher in ("Run-HardwareGauntlet.bat", "Run-Portable.bat", "run-portable.sh", "run_linux.sh"):
        with open(os.path.join(base_dir, launcher), "r", encoding="utf-8") as fh:
            text = fh.read()
        assert "3, 11" in text
        assert "Python 3.11" in text


def test_cli_anonymize_redacts_console_output(monkeypatch, capsys):
    """CLI --cli --anonymize must pass anonymized report to ConsoleReporter and omit hostname/serial."""
    from hwscan.core.models import (
        HardwareReport, SystemInfo, MotherboardInfo, NetworkInfo, CPUInfo, MemoryInfo,
        GPUInfo, StorageInfo, BatteryInfo, PeripheralInfo, SecurityInfo,
    )
    from hwscan.core.system_info import HardwareScannerEngine
    import hwscan.cli as cli_mod

    secret_report = HardwareReport(
        system=SystemInfo(hostname="SECRET-HOST-4242", os_name="Windows 11", os_arch="AMD64", uptime_formatted="1h 0m"),
        motherboard=MotherboardInfo(manufacturer="Acme", product_name="BoardX", serial_number="SECRET-MB-SERIAL-7788"),
        network=NetworkInfo(hostname="SECRET-HOST-4242"),
        cpu=CPUInfo(model="Ryzen 7", physical_cores=8, logical_cores=16),
        memory=MemoryInfo(total_bytes=16 * 1024**3, used_bytes=8 * 1024**3, available_bytes=8 * 1024**3, percent=50.0),
        gpu=GPUInfo(),
        storage=StorageInfo(),
        battery=BatteryInfo(),
        peripherals=PeripheralInfo(),
        security=SecurityInfo(),
    )
    monkeypatch.setattr(HardwareScannerEngine, "run_full_scan", lambda self, force=False: secret_report)
    monkeypatch.setattr(sys, "argv", ["hwscan", "--cli", "--anonymize"])

    cli_mod.main()

    out = capsys.readouterr().out
    assert "SECRET-HOST-4242" not in out
    assert "SECRET-MB-SERIAL-7788" not in out
    assert "DESKTOP-ANONYMIZED" in out
    assert "SERIAL-REDACTED" in out


def test_cli_control_boolean_validation(tmp_path, monkeypatch, capsys):
    """--control key=val must accept only true/false/1/0/yes/no/on/off and reject typos non-zero."""
    from hwscan.core import governance
    import hwscan.cli as cli_mod

    cfg = tmp_path / "controls.json"
    monkeypatch.setenv("HARDWARE_GAUNTLET_CONTROLS", str(cfg))
    governance._KILL_SWITCH_ACTIVE.clear()

    # Accepted truthy and falsy tokens
    for truthy in ("true", "TRUE", "1", "yes", "on"):
        monkeypatch.setattr(sys, "argv", ["hwscan", "--control", f"allow_stress_engine={truthy}"])
        cli_mod.main()
        assert governance.load_controls(str(cfg))["allow_stress_engine"] is True

    for falsy in ("false", "FALSE", "0", "no", "off"):
        monkeypatch.setattr(sys, "argv", ["hwscan", "--control", f"allow_stress_engine={falsy}"])
        cli_mod.main()
        assert governance.load_controls(str(cfg))["allow_stress_engine"] is False

    # Rejected typos and invalid values must exit non-zero and preserve existing setting
    governance.save_control_setting("require_cleanup_dry_run", True, config_path=str(cfg))
    for bad_val in ("tru", "fals", "maybe", "2", "enable", "", "yep"):
        monkeypatch.setattr(sys, "argv", ["hwscan", "--control", f"require_cleanup_dry_run={bad_val}"])
        with pytest.raises(SystemExit) as exc_info:
            cli_mod.main()
        assert exc_info.value.code != 0
        cap = capsys.readouterr()
        out = (cap.out + cap.err).lower()
        assert "invalid" in out
        assert governance.load_controls(str(cfg))["require_cleanup_dry_run"] is True

    # Unknown governance key also exits non-zero
    monkeypatch.setattr(sys, "argv", ["hwscan", "--control", "unknown_flag=true"])
    with pytest.raises(SystemExit) as exc_info:
        cli_mod.main()
    assert exc_info.value.code != 0


def test_readme_matches_removed_features_and_build_order():
    """README must not claim hot-patching, patch-manifest purge, auto-publish, or pytest-before-build."""
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(base_dir, "README.md"), "r", encoding="utf-8") as fh:
        readme = fh.read()

    lower = readme.lower()
    for removed in (
        "hot-patch",
        "allow_patch_auto_loader",
        "--apply-patch",
        "push_update.py",
        "patch manifests",
        "automatically publishes a github release",
    ):
        assert removed not in lower, f"Stale claim {removed!r} still present in README.md"

    assert "draft" in lower
    build_idx = readme.index("### 4. Compiling Standalone Executables")
    pytest_idx = readme.index("### 5. Running the Automated Test Suite")
    assert build_idx < pytest_idx


def test_cli_kill_switch_and_resume_exit_nonzero_and_print_reason_on_failure(monkeypatch, capsys):
    """CLI --kill-switch and --resume-controls must exit non-zero and print failure reason if save fails."""
    from hwscan.core import governance
    import hwscan.cli as cli_mod

    monkeypatch.setattr(
        governance,
        "save_control_setting",
        lambda *_a, **_kw: (False, "Permission denied writing controls.json"),
    )

    governance._KILL_SWITCH_ACTIVE.clear()
    monkeypatch.setattr(sys, "argv", ["hwscan", "--kill-switch"])
    with pytest.raises(SystemExit) as exc_kill:
        cli_mod.main()
    assert exc_kill.value.code != 0
    cap_kill = capsys.readouterr()
    assert "Permission denied writing controls.json" in (cap_kill.out + cap_kill.err)

    governance._KILL_SWITCH_ACTIVE.set()
    monkeypatch.setattr(sys, "argv", ["hwscan", "--resume-controls"])
    with pytest.raises(SystemExit) as exc_res:
        cli_mod.main()
    assert exc_res.value.code != 0
    cap_res = capsys.readouterr()
    assert "Permission denied writing controls.json" in (cap_res.out + cap_res.err)
    governance._KILL_SWITCH_ACTIVE.clear()


def test_gui_shows_error_when_kill_or_resume_save_fails(tmp_path, monkeypatch, tk_session_root):
    """GUI must display an error dialog and sync UI cleanly when kill or resume persistence fails."""
    import tkinter as tk
    from unittest.mock import MagicMock
    from hwscan.core import governance
    import hwscan.gui as gui_mod

    cfg = tmp_path / "controls.json"
    monkeypatch.setenv("HARDWARE_GAUNTLET_CONTROLS", str(cfg))
    cfg.write_text('{"master_kill_switch": false}', encoding="utf-8")
    governance._KILL_SWITCH_ACTIVE.clear()

    monkeypatch.setattr(
        governance,
        "save_control_setting",
        lambda *_a, **_kw: (False, "Read-only controls.json"),
    )

    app = gui_mod.HardwareGauntletGUI()
    monkeypatch.setattr(app.engine, "run_full_scan", MagicMock())

    created_buttons = []
    orig_pill_init = gui_mod.PillButton.__init__

    def cap_pill(self, *a, **kw):
        orig_pill_init(self, *a, **kw)
        created_buttons.append(self)

    errors = []
    monkeypatch.setattr(gui_mod.PillButton, "__init__", cap_pill)
    monkeypatch.setattr(gui_mod.messagebox, "showerror", lambda title, msg: errors.append((title, msg)))

    fake_root = tk.Toplevel(tk_session_root)
    fake_root.withdraw()

    def test_kill_then_resume_failures():
        kill_btn = next(b for b in created_buttons if "KILL SWITCH" in b.text)

        # 1. Trigger kill while save fails -> error shown
        kill_btn.command()
        assert len(errors) == 1
        assert "Read-only controls.json" in errors[0][1]

        # 2. Force active state on disk and click again (resume) while save still fails
        cfg.write_text('{"master_kill_switch": true}', encoding="utf-8")
        governance._KILL_SWITCH_ACTIVE.set()
        kill_btn.command()
        assert len(errors) == 2
        assert "Read-only controls.json" in errors[1][1]
        # Resume failed on disk, so button must stay on RESUME ALL (not falsely cleared!)
        assert "RESUME ALL" in kill_btn.text

        try:
            fake_root.destroy()
        except tk.TclError:
            pass

    monkeypatch.setattr(fake_root, "mainloop", test_kill_then_resume_failures)
    monkeypatch.setattr(tk, "Tk", lambda *_a, **_kw: fake_root)

    try:
        app._run_tkinter()
    finally:
        governance._KILL_SWITCH_ACTIVE.clear()


def test_run_portable_bat_finds_hwscan_windows_x64_exe(tmp_path):
    """Run-Portable.bat must detect hwscan-windows-x64.exe in root or dist alongside HardwareGauntlet.exe."""
    import os
    import subprocess
    import sys

    bat_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "Run-Portable.bat")
    with open(bat_path, "r", encoding="utf-8") as f:
        bat_text = f.read()

    assert '"%~dp0HardwareGauntlet.exe"' in bat_text
    assert '"%~dp0hwscan-windows-x64.exe"' in bat_text
    assert '"%~dp0dist\\HardwareGauntlet.exe"' in bat_text
    assert '"%~dp0dist\\hwscan-windows-x64.exe"' in bat_text

    if sys.platform == "win32":
        # Execute real cmd.exe evaluation against a non-spawning harness copy of Run-Portable.bat
        harness_text = bat_text.replace('start "" ', "echo LAUNCHED:").replace("\nexit\n", "\nexit /b 0\n")
        harness_bat = tmp_path / "Run-Portable.bat"

        # Case 1: hwscan-windows-x64.exe beside launcher
        harness_bat.write_text(harness_text, encoding="utf-8")
        root_exe = tmp_path / "hwscan-windows-x64.exe"
        root_exe.write_bytes(b"")
        res_root = subprocess.run(
            ["cmd", "/c", str(harness_bat)],
            capture_output=True,
            text=True,
            timeout=10,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        assert res_root.returncode == 0
        assert f'LAUNCHED:"{tmp_path}\\hwscan-windows-x64.exe"' in res_root.stdout

        # Case 2: dist\hwscan-windows-x64.exe
        root_exe.unlink()
        (tmp_path / "dist").mkdir()
        dist_exe = tmp_path / "dist" / "hwscan-windows-x64.exe"
        dist_exe.write_bytes(b"")
        res_dist = subprocess.run(
            ["cmd", "/c", str(harness_bat)],
            capture_output=True,
            text=True,
            timeout=10,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        assert res_dist.returncode == 0
        assert f'LAUNCHED:"{tmp_path}\\dist\\hwscan-windows-x64.exe"' in res_dist.stdout


def test_cli_kill_switch_and_resume_messages_are_honest(tmp_path, monkeypatch, capsys):
    """CLI --kill-switch and --resume-controls must report persistence and next-check behavior honestly."""
    import json
    from hwscan.core import governance
    import hwscan.cli as cli_mod

    cfg = tmp_path / "controls.json"
    cfg.write_text('{"master_kill_switch": false}', encoding="utf-8")
    monkeypatch.setenv("HARDWARE_GAUNTLET_CONTROLS", str(cfg))
    governance._KILL_SWITCH_ACTIVE.clear()

    try:
        capsys.readouterr()
        monkeypatch.setattr(sys, "argv", ["hwscan", "--kill-switch"])
        cli_mod.main()
        out_kill = capsys.readouterr().out.lower()
        assert json.loads(cfg.read_text(encoding="utf-8"))["master_kill_switch"] is True
        assert "persist" in out_kill
        assert "other running instances" in out_kill
        assert "when they next check" in out_kill
        assert "all automated, background, and network tasks halted" not in out_kill

        monkeypatch.setattr(sys, "argv", ["hwscan", "--resume-controls"])
        cli_mod.main()
        out_res = capsys.readouterr().out.lower()
        assert json.loads(cfg.read_text(encoding="utf-8"))["master_kill_switch"] is False
        assert "persist" in out_res
        assert "other running instances" in out_res
        assert "when they next check" in out_res
    finally:
        governance._KILL_SWITCH_ACTIVE.clear()


