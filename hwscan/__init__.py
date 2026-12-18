"""Hardware Gauntlet - The Universal Cross-Platform Hardware Scanner & Diagnostic Suite.

Supports Windows and Linux (x86_64 & ARM).
"""

import sys
from typing import Optional, Tuple

MIN_PYTHON_VERSION: Tuple[int, int] = (3, 11)


def check_python_version(version_info: Optional[Tuple[int, ...]] = None) -> None:
    """Exit with a clear message if running on an unsupported Python version (< 3.11)."""
    ver = version_info if version_info is not None else tuple(sys.version_info[:3])
    if ver[:2] < MIN_PYTHON_VERSION:
        detected = ".".join(str(x) for x in ver[:3])
        sys.stderr.write(
            f"Error: Hardware Gauntlet requires Python 3.11 or newer (detected {detected}).\n"
        )
        raise SystemExit(1)


check_python_version()

__version__ = "1.1.0-rc1"
__app_name__ = "Hardware Gauntlet"
__author__ = "Hardware Gauntlet Team"
