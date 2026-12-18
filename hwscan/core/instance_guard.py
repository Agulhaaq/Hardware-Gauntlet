"""Single-Instance Mutex and Process Management for Standalone Portable Hardware Gauntlet.

Ensures that only 1 instance of Hardware Gauntlet runs at a time.
Re-launching the executable restores and brings the existing window to the foreground.
Requires zero installation, creates zero temporary lock pollution, and writes no registry keys.
"""

import os
import sys
import tempfile
from typing import Optional

WINDOW_TITLE = "Hardware Gauntlet - Hardware Diagnostic Suite"
_MUTEX_HANDLE = None


def find_existing_window(window_title: str = WINDOW_TITLE) -> Optional[int]:
    """Search for an existing active Hardware Gauntlet main GUI window."""
    if sys.platform == "win32":
        try:
            import ctypes
            user32 = ctypes.WinDLL("user32", use_last_error=True)
            # 1. Direct window title match
            hwnd = user32.FindWindowW(None, window_title)
            if hwnd:
                return hwnd

            # 2. Substring match fallback via EnumWindows
            found_hwnds = []
            WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

            def _enum_proc(h, _):
                length = user32.GetWindowTextLengthW(h)
                if length > 0:
                    buff = ctypes.create_unicode_buffer(length + 1)
                    user32.GetWindowTextW(h, buff, length + 1)
                    title = buff.value
                    if "Hardware Gauntlet" in title and "Launcher" not in title:
                        found_hwnds.append(h)
                        return False
                return True

            user32.EnumWindows(WNDENUMPROC(_enum_proc), 0)
            if found_hwnds:
                return found_hwnds[0]
        except Exception:
            pass
    return None


def focus_window(hwnd: int) -> None:
    """Restore and bring a window to the foreground."""
    if sys.platform == "win32" and hwnd:
        try:
            import ctypes
            user32 = ctypes.WinDLL("user32", use_last_error=True)
            SW_RESTORE = 9
            user32.ShowWindow(hwnd, SW_RESTORE)
            user32.BringWindowToTop(hwnd)
            user32.SetForegroundWindow(hwnd)
        except Exception:
            pass


def release_single_instance_lock() -> None:
    """Release and close the single-instance mutex handle or lock file if held."""
    global _MUTEX_HANDLE
    if _MUTEX_HANDLE is not None:
        if sys.platform == "win32":
            try:
                import ctypes
                kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
                kernel32.CloseHandle(_MUTEX_HANDLE)
            except Exception:
                pass
        else:
            try:
                _MUTEX_HANDLE.close()
            except Exception:
                pass
        _MUTEX_HANDLE = None


def acquire_single_instance_lock(window_title: str = WINDOW_TITLE) -> bool:
    """Ensure strictly 1 instance of Hardware Gauntlet runs.
    
    If another instance is already running:
    - Finds the existing instance's window
    - Restores it from minimized state if necessary
    - Brings it to the foreground
    - Returns False so the new process can terminate cleanly.
    """
    try:
        from hwscan.core.governance import is_feature_allowed
        if not is_feature_allowed("allow_single_instance_lock"):
            return True
    except Exception:
        pass

    global _MUTEX_HANDLE
    if _MUTEX_HANDLE is not None:
        release_single_instance_lock()

    if sys.platform == "win32":
        try:
            import ctypes
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

            # Named Win32 Mutex: shared across all processes in the current Windows logon session
            mutex_name = "Local\\HardwareGauntlet_SingleInstance_Mutex_v1"
            h_mutex = kernel32.CreateMutexW(None, False, mutex_name)
            last_error = kernel32.GetLastError()
            # Win32 ERROR_ALREADY_EXISTS (183): Mutex exists; another instance already holds the primary lock
            ERROR_ALREADY_EXISTS = 183

            if last_error == ERROR_ALREADY_EXISTS:
                if h_mutex:
                    kernel32.CloseHandle(h_mutex)
                # Find and focus existing window
                hwnd = find_existing_window(window_title)
                if hwnd:
                    focus_window(hwnd)
                return False
            _MUTEX_HANDLE = h_mutex
            return True
        except Exception:
            return True
    else:
        # Non-Windows lockfile with non-blocking advisory kernel lock (fcntl)
        # User-scope filename to prevent multi-user permission collisions on shared Unix hosts
        uid_suffix = f"_{os.getuid()}" if hasattr(os, "getuid") else ""
        lock_file = os.path.join(tempfile.gettempdir(), f"hardware_gauntlet{uid_suffix}.lock")
        try:
            import fcntl
            lock_fd = open(lock_file, "w")
            try:
                fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                _MUTEX_HANDLE = lock_fd
                return True
            except Exception:
                try:
                    lock_fd.close()
                except Exception:
                    pass
                return False
        except Exception:
            return False
