"""Privacy, Data Retention, and GDPR/CCPA Compliance Engine for Hardware Gauntlet."""

import os
import shutil
import sys
from typing import Dict, Any, List
from hwscan.core.update_channel import get_secure_app_data_dir


def get_privacy_statement() -> str:
    """Return the official Hardware Gauntlet Privacy & Local Data Guarantee."""
    return (
        "Hardware Gauntlet Privacy Guarantee (GDPR / POPIA / CCPA Compliant):\n"
        "- 100% Local Execution: Zero telemetry, tracking cookies, or analytics beacons.\n"
        "- Zero Cloud Transmission: No hardware specifications or serials are sent to remote servers.\n"
        "- PII Anonymization: Built-in masking for MAC addresses, serial numbers, and hostnames.\n"
        "- Ephemeral Mode: Complete in-memory operation with zero persistent disk footprint.\n"
        "- Right to Erasure: Instant local data deletion via purge utility."
    )


def purge_local_data() -> Dict[str, Any]:
    """Execute Right to Erasure: purges all stored preferences, crash dumps, and patches."""
    data_dir = get_secure_app_data_dir()
    purged_items: List[str] = []
    success = True
    error_msg = ""

    if os.path.exists(data_dir):
        try:
            for item in os.listdir(data_dir):
                item_path = os.path.join(data_dir, item)
                try:
                    if os.path.isdir(item_path):
                        shutil.rmtree(item_path, ignore_errors=True)
                    else:
                        os.remove(item_path)
                    purged_items.append(item)
                except Exception:
                    pass
        except Exception as ex:
            success = False
            error_msg = str(ex)

    return {
        "success": success,
        "directory": data_dir,
        "purged_count": len(purged_items),
        "purged_items": purged_items,
        "error": error_msg,
    }
