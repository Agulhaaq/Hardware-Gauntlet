"""Structured Crash Reporter & Global Unhandled Exception Handler for Hardware Gauntlet."""

import os
import sys
import time
import traceback
import platform
import threading
from typing import Optional

from hwscan import __version__, __app_name__


def get_crash_log_dir() -> str:
    """Return user-scoped directory for saving unexpected crash dumps."""
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~\\AppData\\Local")
    elif sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    crash_dir = os.path.join(base, "HardwareGauntlet", "crashes")
    os.makedirs(crash_dir, exist_ok=True)
    return crash_dir


def write_crash_dump(exc_type, exc_value, exc_tb, thread_name: Optional[str] = None) -> str:
    """Write detailed exception traceback and machine metadata to a persistent crash log."""
    ts = time.strftime("%Y%m%d_%H%M%S")
    crash_dir = get_crash_log_dir()
    filepath = os.path.join(crash_dir, f"crash_{ts}.log")

    tb_lines = traceback.format_exception(exc_type, exc_value, exc_tb)

    content = [
        "=" * 72,
        f"  {__app_name__.upper()} v{__version__} - CRASH DIAGNOSTIC LOG",
        "=" * 72,
        f"Timestamp   : {time.strftime('%Y-%m-%d %H:%M:%S')}",
        f"Thread      : {thread_name or threading.current_thread().name}",
        f"Platform    : {platform.platform()}",
        f"Python      : {sys.version.split()[0]} ({platform.architecture()[0]})",
        f"Executable  : {sys.executable}",
        f"Is Frozen   : {getattr(sys, 'frozen', False)}",
        "-" * 72,
        "UNHANDLED EXCEPTION TRACEBACK:",
        "".join(tb_lines),
        "=" * 72,
    ]

    try:
        with open(filepath, "w", encoding="utf-8") as f:
            f.write("\n".join(content))
        # Keep directory bounded to newest 25 crash dumps
        existing_logs = [os.path.join(crash_dir, f) for f in os.listdir(crash_dir) if f.startswith("crash_") and f.endswith(".log")]
        if len(existing_logs) > 25:
            existing_logs.sort(key=os.path.getmtime)
            for old_log in existing_logs[:-25]:
                try:
                    os.remove(old_log)
                except Exception:
                    pass
    except Exception:
        pass

    return filepath


def setup_global_exception_hooks() -> None:
    """Install sys.excepthook and threading.excepthook to safely capture all unhandled errors."""
    from hwscan.core.governance import is_feature_allowed

    def handle_sys_exception(exc_type, exc_value, exc_tb):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        if is_feature_allowed("allow_crash_auto_dump"):
            log_file = write_crash_dump(exc_type, exc_value, exc_tb, "MainThread")
            sys.stderr.write(f"\n[Hardware Gauntlet Error] An unhandled exception occurred.\nCrash log written to: {log_file}\n")
        else:
            sys.stderr.write("\n[Hardware Gauntlet Error] An unhandled exception occurred (crash dump file generation disabled by governance policy):\n")
            traceback.print_exception(exc_type, exc_value, exc_tb, file=sys.stderr)

    def handle_thread_exception(args):
        if issubclass(args.exc_type, KeyboardInterrupt):
            return
        if is_feature_allowed("allow_crash_auto_dump"):
            log_file = write_crash_dump(args.exc_type, args.exc_value, args.exc_traceback, getattr(args.thread, "name", "WorkerThread"))
            sys.stderr.write(f"\n[Hardware Gauntlet Thread Error] Exception in background worker.\nCrash log written to: {log_file}\n")
        else:
            sys.stderr.write(f"\n[Hardware Gauntlet Thread Error] Exception in background worker {getattr(args.thread, 'name', 'WorkerThread')}:\n")
            traceback.print_exception(args.exc_type, args.exc_value, args.exc_traceback, file=sys.stderr)

    sys.excepthook = handle_sys_exception
    if hasattr(threading, "excepthook"):
        threading.excepthook = handle_thread_exception
