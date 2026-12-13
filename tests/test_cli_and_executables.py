"""Integration tests for Hardware Gauntlet CLI and executables."""

import glob
import json
import os
import sys
import subprocess
import pytest


def test_cli_version_flag():
    result = subprocess.run(
        [sys.executable, "-m", "hwscan.cli", "--version"],
        capture_output=True,
        text=True
    )
    assert result.returncode == 0
    assert "Hardware Gauntlet" in result.stdout
    assert "v1.0.0" in result.stdout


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
