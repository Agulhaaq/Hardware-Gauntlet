"""Global pytest fixtures and configuration."""

import builtins
import io
import os
import shutil
import sys
from typing import Any, Optional
import pytest
import tkinter as tk

# Pin TCL/TK library directories if running under Python on Windows
if sys.platform == "win32":
    py_dir = os.path.dirname(sys.executable)
    tcl_dir = os.path.join(py_dir, "tcl", "tcl8.6")
    tk_dir = os.path.join(py_dir, "tcl", "tk8.6")
    if os.path.exists(tcl_dir) and "TCL_LIBRARY" not in os.environ:
        os.environ["TCL_LIBRARY"] = tcl_dir
    if os.path.exists(tk_dir) and "TK_LIBRARY" not in os.environ:
        os.environ["TK_LIBRARY"] = tk_dir


def _discover_real_app_data_dirs() -> tuple[str, ...]:
    """Capture host HardwareGauntlet app-data paths before any test mutates os.environ."""
    candidates: list[str] = []
    for env_key in ("LOCALAPPDATA", "APPDATA", "XDG_DATA_HOME", "XDG_CONFIG_HOME"):
        val = os.environ.get(env_key)
        if val:
            candidates.append(os.path.join(val, "HardwareGauntlet"))

    home_candidates: list[str] = []
    for home_key in ("HOME", "USERPROFILE"):
        val = os.environ.get(home_key)
        if val:
            home_candidates.append(val)
    expanded_home = os.path.expanduser("~")
    if expanded_home and expanded_home != "~":
        home_candidates.append(expanded_home)

    for home_val in home_candidates:
        candidates.extend(
            [
                os.path.join(home_val, "AppData", "Local", "HardwareGauntlet"),
                os.path.join(home_val, "AppData", "Roaming", "HardwareGauntlet"),
                os.path.join(home_val, ".local", "share", "HardwareGauntlet"),
                os.path.join(home_val, ".config", "HardwareGauntlet"),
                os.path.join(home_val, "Library", "Application Support", "HardwareGauntlet"),
            ]
        )

    deduped: dict[str, str] = {}
    for candidate in candidates:
        abspath = os.path.abspath(candidate)
        norm = os.path.normcase(abspath)
        if norm not in deduped:
            deduped[norm] = abspath
    return tuple(deduped.values())


REAL_APP_DATA_DIRS: tuple[str, ...] = _discover_real_app_data_dirs()
_REAL_APP_DATA_NORMS: tuple[str, ...] = tuple(os.path.normcase(p) for p in REAL_APP_DATA_DIRS)

# Capture unpatched OS primitives so tests that monkeypatch os.path.exists/stat/walk cannot break guards
_ORIG_STAT = os.stat
_ORIG_SCANDIR = os.scandir
_ORIG_PATH_ABSPATH = os.path.abspath
_ORIG_PATH_NORMCASE = os.path.normcase
_ORIG_PATH_COMMONPATH = os.path.commonpath
_ORIG_PATH_RELPATH = os.path.relpath
_ORIG_FSPATH = os.fspath
_ORIG_FSDECODE = os.fsdecode


def _is_real_app_data_path(path: Any) -> bool:
    """Return True if path refers to any real host HardwareGauntlet app-data directory."""
    if not isinstance(path, (str, bytes, os.PathLike)):
        return False
    try:
        path_str = _ORIG_FSDECODE(_ORIG_FSPATH(path))
        if not path_str:
            return False
        norm = _ORIG_PATH_NORMCASE(_ORIG_PATH_ABSPATH(path_str))
    except (TypeError, ValueError, OSError):
        return False

    for real_norm in _REAL_APP_DATA_NORMS:
        try:
            if _ORIG_PATH_COMMONPATH([real_norm, norm]) == real_norm:
                return True
        except ValueError:
            continue
    return False


def _assert_not_real_app_data(path: Any, op: str = "access") -> None:
    """Fail immediately if test execution tries to touch a real host app-data path."""
    if _is_real_app_data_path(path):
        pytest.fail(
            f"Test isolation violation: attempted {op} on real app-data path {path!r}",
            pytrace=True,
        )


def _snapshot_dir_tree(path: str) -> Optional[dict[str, tuple[Any, ...]]]:
    """Capture directory structure, file sizes, and mtime_ns using unpatched OS primitives."""
    try:
        st_top = _ORIG_STAT(path)
    except OSError:
        return None

    entries: dict[str, tuple[Any, ...]] = {".": ("dir", st_top.st_mtime_ns)}
    stack = [path]
    while stack:
        current = stack.pop()
        try:
            with _ORIG_SCANDIR(current) as it:
                for entry in sorted(it, key=lambda e: e.name):
                    rel = _ORIG_PATH_RELPATH(entry.path, path)
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            st = entry.stat(follow_symlinks=False)
                            entries[rel] = ("dir", st.st_mtime_ns)
                            stack.append(entry.path)
                        else:
                            st = entry.stat(follow_symlinks=False)
                            entries[rel] = ("file", st.st_size, st.st_mtime_ns)
                    except OSError:
                        entries[rel] = ("error", None)
        except OSError:
            pass
    return entries


def _snapshot_real_app_data() -> dict[str, Optional[dict[str, tuple[Any, ...]]]]:
    """Snapshot all real host HardwareGauntlet app-data directories."""
    return {real_dir: _snapshot_dir_tree(real_dir) for real_dir in REAL_APP_DATA_DIRS}


@pytest.fixture(scope="session", autouse=True)
def guard_real_app_data_session():
    """Verify no test or session fixture mutates real host HardwareGauntlet directories."""
    before = _snapshot_real_app_data()
    yield
    after = _snapshot_real_app_data()
    changed = [d for d in REAL_APP_DATA_DIRS if before[d] != after[d]]
    if changed:
        pytest.fail(f"Real host app-data directories were modified during test session: {changed}")


@pytest.fixture(autouse=True)
def isolate_app_data(monkeypatch, tmp_path):
    """Redirect user/app-data env vars to tmp_path and fail if anything touches real app-data."""
    iso_root = tmp_path / "isolated_env"
    env_dirs = {
        "LOCALAPPDATA": iso_root / "localappdata",
        "APPDATA": iso_root / "appdata",
        "XDG_DATA_HOME": iso_root / "xdg_data",
        "XDG_CONFIG_HOME": iso_root / "xdg_config",
        "HOME": iso_root / "home",
        "USERPROFILE": iso_root / "userprofile",
    }
    for env_key, folder in env_dirs.items():
        folder.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv(env_key, str(folder))

    before = _snapshot_real_app_data()

    orig_builtin_open = builtins.open
    orig_io_open = io.open
    orig_makedirs = os.makedirs
    orig_mkdir = os.mkdir
    orig_remove = os.remove
    orig_unlink = os.unlink
    orig_rmdir = os.rmdir
    orig_replace = os.replace
    orig_rename = os.rename
    orig_rmtree = shutil.rmtree

    def guarded_builtin_open(file, *args, **kwargs):
        _assert_not_real_app_data(file, "open")
        return orig_builtin_open(file, *args, **kwargs)

    def guarded_io_open(file, *args, **kwargs):
        _assert_not_real_app_data(file, "io.open")
        return orig_io_open(file, *args, **kwargs)

    def guarded_makedirs(name, mode=0o777, exist_ok=False):
        _assert_not_real_app_data(name, "os.makedirs")
        return orig_makedirs(name, mode=mode, exist_ok=exist_ok)

    def guarded_mkdir(path, mode=0o777, *, dir_fd=None):
        _assert_not_real_app_data(path, "os.mkdir")
        return orig_mkdir(path, mode=mode, dir_fd=dir_fd)

    def guarded_remove(path, *, dir_fd=None):
        _assert_not_real_app_data(path, "os.remove")
        return orig_remove(path, dir_fd=dir_fd)

    def guarded_unlink(path, *, dir_fd=None):
        _assert_not_real_app_data(path, "os.unlink")
        return orig_unlink(path, dir_fd=dir_fd)

    def guarded_rmdir(path, *, dir_fd=None):
        _assert_not_real_app_data(path, "os.rmdir")
        return orig_rmdir(path, dir_fd=dir_fd)

    def guarded_replace(src, dst, *, src_dir_fd=None, dst_dir_fd=None):
        _assert_not_real_app_data(src, "os.replace(src)")
        _assert_not_real_app_data(dst, "os.replace(dst)")
        return orig_replace(src, dst, src_dir_fd=src_dir_fd, dst_dir_fd=dst_dir_fd)

    def guarded_rename(src, dst, *, src_dir_fd=None, dst_dir_fd=None):
        _assert_not_real_app_data(src, "os.rename(src)")
        _assert_not_real_app_data(dst, "os.rename(dst)")
        return orig_rename(src, dst, src_dir_fd=src_dir_fd, dst_dir_fd=dst_dir_fd)

    def guarded_rmtree(path, *args, **kwargs):
        _assert_not_real_app_data(path, "shutil.rmtree")
        return orig_rmtree(path, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", guarded_builtin_open)
    monkeypatch.setattr(io, "open", guarded_io_open)
    monkeypatch.setattr(os, "makedirs", guarded_makedirs)
    monkeypatch.setattr(os, "mkdir", guarded_mkdir)
    monkeypatch.setattr(os, "remove", guarded_remove)
    monkeypatch.setattr(os, "unlink", guarded_unlink)
    monkeypatch.setattr(os, "rmdir", guarded_rmdir)
    monkeypatch.setattr(os, "replace", guarded_replace)
    monkeypatch.setattr(os, "rename", guarded_rename)
    monkeypatch.setattr(shutil, "rmtree", guarded_rmtree)

    yield

    after = _snapshot_real_app_data()
    changed = [d for d in REAL_APP_DATA_DIRS if before[d] != after[d]]
    if changed:
        pytest.fail(f"Test mutated real host app-data directories: {changed}")


@pytest.fixture(scope="session")
def tk_session_root():
    """Single hidden Tk root for all GUI and component tests."""
    root = tk.Tk()
    root.withdraw()
    yield root
    try:
        root.destroy()
    except Exception:
        pass


@pytest.fixture(autouse=True)
def enable_governance_for_legacy_tests(request):
    """Enable permissions for legacy unit tests while preserving strict defaults in agent_generated tests."""
    from hwscan.core.governance import set_runtime_override, clear_runtime_overrides
    if "agent_generated" not in str(request.node.fspath):
        set_runtime_override("allow_stress_engine", True)
        set_runtime_override("allow_flight_recorder", True)
        set_runtime_override("allow_embedded_web_server", True)
    yield
    clear_runtime_overrides()
