import sys
import multiprocessing

# Critical for PyInstaller standalone executables on Windows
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

from hwscan.core.crash_reporter import setup_global_exception_hooks
setup_global_exception_hooks()

from hwscan.core.update_channel import init_patch_loader

# Dynamically load any active modular hot-patch before importing main modules
init_patch_loader()

from hwscan.cli import main

if __name__ == "__main__":
    main()
