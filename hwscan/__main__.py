"""Package and standalone executable entrypoint for Hardware Gauntlet."""

import multiprocessing
import sys


def main() -> None:
    """Initialize standalone runtime safeguards and launch the CLI/GUI entrypoint."""
    multiprocessing.freeze_support()

    # Enable Windows Per-Monitor v2 DPI awareness for crystal-clear GUI rendering
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            try:
                import ctypes
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass

    try:
        from hwscan.core.governance import is_feature_allowed
        allow_crash_dump = is_feature_allowed("allow_crash_auto_dump")
    except Exception:
        allow_crash_dump = False

    if allow_crash_dump:
        from hwscan.core.crash_reporter import setup_global_exception_hooks
        setup_global_exception_hooks()

    from hwscan.cli import main as cli_main
    cli_main()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
