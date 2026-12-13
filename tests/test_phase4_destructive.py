"""Phase 4: Destructive and System-Modifying Actions Verification Suite.

Tests:
1. TRIM RAM (psapi.EmptyWorkingSet, GC collection, safe return dictionary).
2. ISSUE RETRIM (SSD free space threshold, governance guard, elevation check).
3. PURGE & Clean Storage (dry-run mode, locked file resilience, safe scope limits).
4. Deep System Optimization (WinSxS DISM dry-run, powercfg dry-run, dev caches).
5. Non-admin graceful degradation.
"""

import os
import sys
import tempfile
from types import SimpleNamespace
import pytest
from unittest.mock import MagicMock, patch

from hwscan.core.cleanup import clean_ram, clean_storage, run_full_system_cleanup, _safe_remove_dir_contents
from hwscan.core.hardware_health import optimize_ssd_trim
from hwscan.core.deep_cleanup import (
    clean_component_store,
    optimize_system_storage_overhead,
    clean_developer_caches,
    run_deep_system_optimization,
)
from hwscan.core.governance import set_runtime_override, clear_runtime_overrides


@pytest.fixture(autouse=True)
def cleanup_overrides():
    clear_runtime_overrides()
    yield
    clear_runtime_overrides()


def test_clean_ram_execution_and_structure():
    """Verify clean_ram executes safely and returns expected telemetry."""
    logs = []
    res = clean_ram(log_fn=logs.append)
    assert res["category"] == "ram"
    assert "before_used" in res
    assert "after_used" in res
    assert "reclaimed_bytes" in res
    assert "reclaimed_str" in res
    assert "processes_trimmed" in res
    assert isinstance(res["processes_trimmed"], int)
    assert any("RAM & Working Set Optimization" in m for m in logs)


def test_optimize_ssd_trim_governance_and_elevation():
    """Verify optimize_ssd_trim respects governance and elevation checks."""
    logs = []
    # Test 1: governance blocks dispatch (default)
    set_runtime_override("allow_ssd_retrim_dispatch", False)
    res = optimize_ssd_trim(log_fn=logs.append)
    assert res["success"] is True
    assert res["retrim_dispatched"] is False
    assert "skipped" in res["message"].lower()
    assert any("GOVERNANCE" in m for m in logs)

    # Test 2: governance allows, but non-admin (Windows and Linux branches)
    fake_usage = SimpleNamespace(total=500 * 1024**3, free=250 * 1024**3, percent=50.0)
    set_runtime_override("allow_ssd_retrim_dispatch", True)

    logs.clear()
    with (
        patch("hwscan.core.hardware_health.get_current_os", return_value="windows"),
        patch("hwscan.core.hardware_health.psutil.disk_usage", return_value=fake_usage),
        patch("hwscan.core.hardware_health.run_command", return_value="DisableDeleteNotify = 0"),
        patch("hwscan.core.hardware_health.is_admin", return_value=False),
    ):
        res = optimize_ssd_trim(log_fn=logs.append)
        assert res["success"] is True
        assert res["retrim_dispatched"] is False
        assert "skipped" in res["message"].lower()
        assert any("Elevation required" in m for m in logs)

    logs.clear()
    with (
        patch("hwscan.core.hardware_health.get_current_os", return_value="linux"),
        patch("hwscan.core.hardware_health.psutil.disk_usage", return_value=fake_usage),
        patch("hwscan.core.hardware_health.is_admin", return_value=False),
    ):
        res = optimize_ssd_trim(log_fn=logs.append)
        assert res["success"] is True
        assert res["retrim_dispatched"] is False
        assert "skipped" in res["message"].lower()
        assert "root privileges" in res["message"].lower()


def test_clean_developer_caches_does_not_spawn_frozen_exe():
    """Verify clean_developer_caches never invokes [sys.executable, '-m', 'pip'] when running frozen."""
    called_cmds = []

    def fake_run(cmd, **kwargs):
        called_cmds.append(cmd)
        return MagicMock(returncode=0, stdout="", stderr="")

    with patch.object(sys, "frozen", True, create=True), \
         patch("hwscan.core.deep_cleanup.subprocess.run", side_effect=fake_run), \
         patch("hwscan.core.deep_cleanup.shutil.which", return_value=None), \
         patch("os.path.exists", return_value=False):
        res = clean_developer_caches(dry_run=False)
        assert res["success"] is True
        assert all(sys.executable not in cmd for cmd in called_cmds)


def test_safe_remove_dir_contents_dry_run_and_locked_files():
    """Verify _safe_remove_dir_contents never deletes files in dry-run mode and handles locked files."""
    with tempfile.TemporaryDirectory() as tmpdir:
        # Create test hierarchy
        sub_dir = os.path.join(tmpdir, "subdir")
        os.makedirs(sub_dir)
        test_file1 = os.path.join(tmpdir, "file1.tmp")
        test_file2 = os.path.join(sub_dir, "file2.tmp")
        
        with open(test_file1, "w") as f:
            f.write("A" * 1024)
        with open(test_file2, "w") as f:
            f.write("B" * 2048)

        # Dry run test
        bytes_freed, files_removed, dirs_removed = _safe_remove_dir_contents(tmpdir, dry_run=True)
        assert bytes_freed == 3072
        assert files_removed == 2
        # Files must still exist on disk
        assert os.path.exists(test_file1)
        assert os.path.exists(test_file2)

        # Locked file simulation (PermissionError)
        with patch("os.remove", side_effect=PermissionError("File locked by process")):
            b, f, d = _safe_remove_dir_contents(tmpdir, dry_run=False)
            # Should gracefully catch exception and not crash
            assert os.path.exists(test_file1)

        # Active purge test
        bytes_freed_active, files_removed_active, dirs_removed_active = _safe_remove_dir_contents(tmpdir, dry_run=False)
        assert bytes_freed_active == 3072
        assert files_removed_active == 2
        assert not os.path.exists(test_file1)
        assert not os.path.exists(test_file2)


def test_clean_storage_dry_run():
    """Verify clean_storage honors dry_run=True and reports preview stats without deleting."""
    logs = []
    res = clean_storage(log_fn=logs.append, dry_run=True)
    assert res["category"] == "storage"
    assert res["dry_run"] is True
    assert res["success"] is True
    assert "freed_bytes" in res
    assert "freed_str" in res
    assert any("Dry Run Preview" in m or "DRY-RUN PREVIEW" in m for m in logs)


def test_deep_cleanup_dry_run_guards():
    """Verify deep cleanup components honor dry_run without executing destructive commands."""
    logs = []
    # Test clean_component_store dry run
    res_comp = clean_component_store(log_fn=logs.append, dry_run=True)
    assert res_comp["dry_run"] is True
    assert res_comp["success"] is True
    assert any("DRY-RUN" in m for m in logs)

    # Test optimize_system_storage_overhead dry run
    logs.clear()
    res_ovh = optimize_system_storage_overhead(log_fn=logs.append, dry_run=True)
    assert res_ovh["dry_run"] is True
    assert res_ovh["success"] is True

    # Test clean_developer_caches dry run
    logs.clear()
    res_dev = clean_developer_caches(log_fn=logs.append, dry_run=True)
    assert res_dev["success"] is True
    assert any("DRY-RUN" in m or "DRY-RUN PREVIEW" in m for m in logs)

    # Test full deep optimization pipeline dry run
    logs.clear()
    res_deep = run_deep_system_optimization(log_fn=logs.append, dry_run=True)
    assert res_deep["dry_run"] is True
    assert res_deep["success"] is True
    assert "total_freed_bytes" in res_deep
    assert "total_freed_formatted" in res_deep
    assert any("DRY-RUN PREVIEW" in m for m in logs)


def test_full_system_cleanup_dry_run():
    """Verify run_full_system_cleanup supports and honors dry_run."""
    logs = []
    res = run_full_system_cleanup(log_fn=logs.append, dry_run=True)
    assert res["dry_run"] is True
    assert res["success"] is True
    assert "storage" in res
    assert "ram" in res
    assert "cpu" in res
    assert "network" in res
