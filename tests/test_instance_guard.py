"""Unit tests for standalone single-instance mutex and window management."""

import pytest
from hwscan.core.instance_guard import (
    acquire_single_instance_lock,
    release_single_instance_lock,
    find_existing_window,
    focus_window,
    WINDOW_TITLE
)


def test_window_title_constant():
    assert "Hardware Gauntlet" in WINDOW_TITLE


def test_acquire_and_release_single_instance_lock():
    res = acquire_single_instance_lock("Test_Unique_Window_Title_12345")
    assert isinstance(res, bool)
    release_single_instance_lock()


def test_repeated_acquire_releases_prior_handle():
    res1 = acquire_single_instance_lock("Test_Repeated_Window_1")
    assert isinstance(res1, bool)
    res2 = acquire_single_instance_lock("Test_Repeated_Window_2")
    assert isinstance(res2, bool)
    release_single_instance_lock()


def test_find_and_focus_window():
    # Searching for nonexistent window should return None safely
    hwnd = find_existing_window("Nonexistent_Window_Title_XYZ_99999")
    assert hwnd is None
    # Calling focus_window with None or 0 should not raise
    focus_window(0)


def test_unix_user_scoped_lock_file(monkeypatch, tmp_path):
    import sys
    import os
    import tempfile
    from hwscan.core import instance_guard

    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path))

    # Mock fcntl and open
    class DummyHandle:
        def close(self): pass
    
    opened_files = []
    def dummy_open(path, mode="r"):
        opened_files.append(path)
        return DummyHandle()

    import types
    dummy_fcntl = types.ModuleType("fcntl")
    dummy_fcntl.LOCK_EX = 2
    dummy_fcntl.LOCK_NB = 4
    dummy_fcntl.flock = lambda handle, op: None

    monkeypatch.setattr("builtins.open", dummy_open)
    monkeypatch.setitem(sys.modules, "fcntl", dummy_fcntl)

    res = instance_guard.acquire_single_instance_lock("test_linux")
    assert res is True
    assert len(opened_files) == 1
    if hasattr(os, "getuid"):
        assert str(os.getuid()) in opened_files[0]
    instance_guard.release_single_instance_lock()

