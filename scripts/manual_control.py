#!/usr/bin/env python3
"""Hardware Gauntlet - Standalone Manual Governance & Kill Switch CLI.

Allows the operator to inspect status, toggle features, or trigger the emergency
master kill switch completely independent of the AI, GUI, or network connectivity.

Usage:
    python scripts/manual_control.py status
    python scripts/manual_control.py get <feature_name>
    python scripts/manual_control.py set <feature_name> <on|off>
    python scripts/manual_control.py kill
    python scripts/manual_control.py resume
"""

import sys
import os

# Ensure project root is in sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from hwscan.core.governance import (
    format_status_table,
    get_governance_status,
    save_control_setting,
    trigger_kill_switch,
    resume_from_kill_switch,
    FAILSAFE_CONTROLS,
)


def print_usage():
    print(__doc__)
    print("Available feature toggles:")
    for k in sorted(FAILSAFE_CONTROLS.keys()):
        print(f"  • {k}")


def main():
    args = sys.argv[1:]
    if not args or args[0] in ("-h", "--help", "help"):
        print_usage()
        sys.exit(0)

    cmd = args[0].lower()

    if cmd == "status":
        print(format_status_table())
        sys.exit(0)

    elif cmd == "kill":
        success, msg = trigger_kill_switch(source="manual_cli")
        print(f"[{'OK' if success else '!'}] {msg}")
        sys.exit(0 if success else 1)

    elif cmd == "resume":
        success, msg = resume_from_kill_switch(source="manual_cli")
        print(f"[{'OK' if success else '!'}] {msg}")
        sys.exit(0 if success else 1)

    elif cmd == "get":
        if len(args) < 2:
            print("Error: Specify feature name. Example: python scripts/manual_control.py get allow_stress_engine")
            sys.exit(1)
        feat = args[1]
        status = get_governance_status()["controls"]
        if feat in status:
            print(f"{feat}: {status[feat]}")
            sys.exit(0)
        else:
            print(f"Error: Unknown feature '{feat}'.")
            sys.exit(1)

    elif cmd == "set":
        if len(args) < 3:
            print("Error: Specify feature name and value. Example: python scripts/manual_control.py set allow_stress_engine on")
            sys.exit(1)
        feat = args[1]
        val_str = args[2].lower()
        if val_str in ("on", "true", "1", "enable", "enabled"):
            val = True
        elif val_str in ("off", "false", "0", "disable", "disabled"):
            val = False
        else:
            print(f"Error: Invalid boolean value '{val_str}'. Use on/off or true/false.")
            sys.exit(1)

        success, msg = save_control_setting(feat, val, source="manual_cli")
        print(f"[{'OK' if success else '!'}] {msg}")
        sys.exit(0 if success else 1)

    else:
        print(f"Unknown command: '{cmd}'. Use 'status', 'get', 'set', 'kill', or 'resume'.")
        sys.exit(1)


if __name__ == "__main__":
    main()
