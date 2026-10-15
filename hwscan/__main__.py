import sys
import multiprocessing

# Critical for PyInstaller standalone executables on Windows
multiprocessing.freeze_support()

from hwscan.core.crash_reporter import setup_global_exception_hooks
setup_global_exception_hooks()

from hwscan.core.update_channel import init_patch_loader

# Dynamically load any active modular hot-patch before importing main modules
init_patch_loader()

from hwscan.cli import main

if __name__ == "__main__":
    main()
