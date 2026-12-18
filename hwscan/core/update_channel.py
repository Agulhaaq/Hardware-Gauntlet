"""Application data directory and configuration path helpers for Hardware Gauntlet.

Remote patch downloading and dynamic sys.path hot-patch loading have been removed;
only safe local path resolution for user settings and data cleanup remains.
"""

import os
import sys
from typing import Optional


def get_secure_app_data_dir() -> str:
    """Return user-scoped secure application data directory protected by OS permissions."""
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~\\AppData\\Local")
    elif sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    app_dir = os.path.join(base, "HardwareGauntlet")
    os.makedirs(app_dir, exist_ok=True)
    return app_dir


def get_base_directory() -> str:
    """Return the runtime directory where application state or source resides."""
    if getattr(sys, "frozen", False):
        return get_secure_app_data_dir()
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def get_config_path(config_path: Optional[str] = None) -> str:
    """Return the configuration file path for persistent user settings."""
    if config_path:
        return config_path
    return os.path.join(get_base_directory(), "channel_config.json")
