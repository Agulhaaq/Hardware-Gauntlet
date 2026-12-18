"""Hardware Gauntlet - Manual Governance, Safety Controls & Kill Switch Engine.

Provides complete, deterministic manual oversight over all automated, AI-driven,
background, network-exposed, and data-modifying behaviors.

Fulfills:
1. One place to control everything (plain-text controls.json)
2. Master kill switch to halt all automated behavior instantly
3. Zero AI/cloud dependency (standard library only)
4. Manual settings persistence (automation cannot override)
5. Fail-safe defaults on missing/corrupt configuration
6. Visibility & timestamped audit logging
7. Graceful degradation
"""

from __future__ import annotations

import os
import sys
import json
import datetime
import threading
from typing import Dict, Any, Optional, Tuple, Callable, List

# Active kill switch event for immediate runtime halting across threads
_KILL_SWITCH_ACTIVE = threading.Event()
_REGISTERED_KILL_CALLBACKS: List[Callable[[], Any]] = []
_CALLBACKS_LOCK = threading.Lock()
_RUNTIME_OVERRIDES: Dict[str, bool] = {}


def set_runtime_override(feature: str, value: bool) -> None:
    """Set an in-memory override for the current process execution."""
    _RUNTIME_OVERRIDES[feature] = bool(value)


def clear_runtime_overrides() -> None:
    """Clear all process in-memory overrides."""
    _RUNTIME_OVERRIDES.clear()

DEFAULT_CONTROLS: Dict[str, Any] = {
    "_comments": {
        "master_kill_switch": "Emergency kill switch: immediately halts all background workers, stress engines, and network listeners (default: false)",
        "allow_patch_auto_loader": "Load dynamic hot-patches from patches/ directory on startup (default: false)",
        "allow_crash_auto_dump": "Automatically write crash dumps to disk on unhandled exception (default: false)",
        "allow_ssd_retrim_dispatch": "Dispatch physical hardware ReTRIM commands during storage health audit (default: false)",
        "allow_flight_recorder": "Allow background sensor telemetry flight recording thread (default: false)",
        "allow_stress_engine": "Allow CPU/GPU hardware stress testing engine (default: false)",
        "allow_thermal_auto_abort": "Automatically abort stress tests if CPU exceeds critical temperature (default: true)",
        "allow_embedded_web_server": "Allow embedded HTTP server to bind to network port (default: false)",
        "allow_settings_disk_save": "Allow writing preferences to channel_config.json on disk (default: true)",
        "allow_single_instance_lock": "Enforce single-instance mutex lock on application launch (default: true)",
        "require_cleanup_dry_run": "Require system cleanups to run in dry-run preview mode before deleting files (default: true)"
    },
    "master_kill_switch": False,
    "allow_patch_auto_loader": False,
    "allow_crash_auto_dump": False,
    "allow_ssd_retrim_dispatch": False,
    "allow_flight_recorder": False,
    "allow_stress_engine": False,
    "allow_thermal_auto_abort": True,
    "allow_embedded_web_server": False,
    "allow_settings_disk_save": True,
    "allow_single_instance_lock": True,
    "require_cleanup_dry_run": True,
}

FAILSAFE_CONTROLS: Dict[str, Any] = {
    "master_kill_switch": False,
    "allow_patch_auto_loader": False,
    "allow_crash_auto_dump": False,
    "allow_ssd_retrim_dispatch": False,
    "allow_flight_recorder": False,
    "allow_stress_engine": False,
    "allow_thermal_auto_abort": True,
    "allow_embedded_web_server": False,
    "allow_settings_disk_save": False,  # Ephemeral safe default
    "allow_single_instance_lock": True,
    "require_cleanup_dry_run": True,   # Dry-run safe default
}


def get_base_directory() -> str:
    """Return runtime root directory."""
    if getattr(sys, "frozen", False):
        if sys.platform == "win32":
            base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~\\AppData\\Local")
        elif sys.platform == "darwin":
            base = os.path.expanduser("~/Library/Application Support")
        else:
            base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
        app_dir = os.path.join(base, "HardwareGauntlet")
        os.makedirs(app_dir, exist_ok=True)
        return app_dir
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def get_controls_file_path(custom_path: Optional[str] = None) -> str:
    """Return absolute path to controls.json."""
    if custom_path:
        return os.path.abspath(custom_path)
    env_path = os.environ.get("HARDWARE_GAUNTLET_CONTROLS")
    if env_path:
        return os.path.abspath(env_path)
    return os.path.join(get_base_directory(), "controls.json")


def get_audit_log_path(custom_path: Optional[str] = None) -> str:
    """Return absolute path to governance_audit.log."""
    if custom_path:
        return os.path.abspath(custom_path)
    return os.path.join(get_base_directory(), "governance_audit.log")


def _log_audit_event(action: str, details: Dict[str, Any], source: str = "manual_cli") -> None:
    """Append timestamped entry to governance_audit.log."""
    log_path = get_audit_log_path()
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    entry = {
        "timestamp_utc": now_iso,
        "action": action,
        "source": source,
        "details": details
    }
    try:
        os.makedirs(os.path.dirname(os.path.abspath(log_path)), exist_ok=True)
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")
    except Exception:
        pass


def register_killable_worker(callback: Callable[[], Any]) -> None:
    """Register a stop callback invoked immediately when master kill switch is activated."""
    with _CALLBACKS_LOCK:
        if callback not in _REGISTERED_KILL_CALLBACKS:
            _REGISTERED_KILL_CALLBACKS.append(callback)


def unregister_killable_worker(callback: Callable[[], Any]) -> None:
    """Unregister a stop callback when worker exits normally."""
    with _CALLBACKS_LOCK:
        if callback in _REGISTERED_KILL_CALLBACKS:
            _REGISTERED_KILL_CALLBACKS.remove(callback)


def load_controls(config_path: Optional[str] = None) -> Dict[str, Any]:
    """Load and validate controls.json, falling back to FAILSAFE_CONTROLS on error."""
    path = get_controls_file_path(config_path)
    if not os.path.exists(path):
        # Missing config: return failsafe defaults and warn once
        return dict(FAILSAFE_CONTROLS)

    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            if not isinstance(data, dict):
                sys.stderr.write(f"[!] GOVERNANCE WARNING: {path} is not a valid JSON dictionary. Enforcing fail-safe defaults.\n")
                return dict(FAILSAFE_CONTROLS)

            controls = dict(FAILSAFE_CONTROLS)
            for k in FAILSAFE_CONTROLS:
                if k in data and isinstance(data[k], bool):
                    controls[k] = data[k]
                elif k in data:
                    sys.stderr.write(f"[!] GOVERNANCE WARNING: Invalid boolean value for '{k}' in {path}. Using safe default {controls[k]}.\n")

            return controls
    except Exception as ex:
        sys.stderr.write(f"[!] GOVERNANCE WARNING: Failed to read {path} ({ex}). Enforcing fail-safe defaults.\n")
        return dict(FAILSAFE_CONTROLS)


def initialize_controls_file_if_missing(config_path: Optional[str] = None) -> str:
    """Create default controls.json with comments if it does not exist."""
    path = get_controls_file_path(config_path)
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        tmp_path = f"{path}.tmp"
        try:
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(DEFAULT_CONTROLS, f, indent=2)
            os.replace(tmp_path, path)
            _log_audit_event("initialize_controls_file", {"path": path}, source="system")
        except Exception as ex:
            sys.stderr.write(f"[!] GOVERNANCE: Could not initialize {path}: {ex}\n")
    return path


def save_control_setting(key: str, value: bool, config_path: Optional[str] = None, source: str = "manual_cli") -> Tuple[bool, str]:
    """Manually update an individual control setting in controls.json."""
    if key not in FAILSAFE_CONTROLS:
        return False, f"Unknown governance setting: '{key}'. Valid keys: {list(FAILSAFE_CONTROLS.keys())}"

    path = get_controls_file_path(config_path)
    initialize_controls_file_if_missing(config_path)

    try:
        current_data = dict(DEFAULT_CONTROLS)
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if isinstance(loaded, dict):
                    current_data.update(loaded)

        old_val = current_data.get(key)
        current_data[key] = bool(value)

        tmp_path = f"{path}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(current_data, f, indent=2)
        os.replace(tmp_path, path)

        # Synchronize in-memory kill switch event if key is master_kill_switch
        if key == "master_kill_switch":
            if value:
                _KILL_SWITCH_ACTIVE.set()
                _halt_all_registered_workers()
            else:
                _KILL_SWITCH_ACTIVE.clear()

        _log_audit_event("update_control", {"key": key, "old_value": old_val, "new_value": value}, source=source)
        return True, f"Updated '{key}' -> {value} in {os.path.basename(path)}"
    except Exception as ex:
        return False, f"Failed to save setting '{key}': {str(ex)}"


def _halt_all_registered_workers() -> None:
    """Execute all registered worker stop callbacks under kill switch."""
    with _CALLBACKS_LOCK:
        callbacks = list(_REGISTERED_KILL_CALLBACKS)
    for cb in callbacks:
        try:
            cb()
        except Exception:
            pass


def trigger_kill_switch(config_path: Optional[str] = None, source: str = "manual_cli") -> Tuple[bool, str]:
    """Instantly activate the master kill switch across runtime and config."""
    _KILL_SWITCH_ACTIVE.set()
    _halt_all_registered_workers()
    cfg_path = get_controls_file_path(config_path)
    success, msg = save_control_setting("master_kill_switch", True, config_path=config_path, source=source)
    _log_audit_event("trigger_kill_switch", {"status": "ACTIVE", "persisted": success}, source=source)
    if not success:
        return (
            False,
            f"In-memory kill switch activated for this process only, but failed to persist controls to {cfg_path}: {msg}",
        )
    return (
        True,
        f"Master kill switch setting persisted to {cfg_path} (master_kill_switch=true). "
        "In-process workers halted; other running instances stop when they next check controls.",
    )


def resume_from_kill_switch(config_path: Optional[str] = None, source: str = "manual_cli") -> Tuple[bool, str]:
    """Deactivate the master kill switch and restore normal policy enforcement."""
    cfg_path = get_controls_file_path(config_path)
    success, msg = save_control_setting("master_kill_switch", False, config_path=config_path, source=source)
    if not success:
        _log_audit_event("resume_from_kill_switch_failed", {"reason": msg}, source=source)
        return False, f"Failed to persist kill switch resume: {msg}"
    _KILL_SWITCH_ACTIVE.clear()
    _log_audit_event("resume_from_kill_switch", {"status": "INACTIVE"}, source=source)
    return (
        True,
        f"Master kill switch resume persisted to {cfg_path} (master_kill_switch=false). "
        "Manual controls restored for this process; other running instances apply this change when they next check controls.",
    )


def _failsafe_default(feature_name: str) -> bool:
    """Return conservative fail-safe boolean default for a governance key."""
    return bool(FAILSAFE_CONTROLS.get(feature_name, False))


def is_kill_switch_active(config_path: Optional[str] = None) -> bool:
    """Check whether master kill switch is currently active (in-memory or on disk)."""
    if _KILL_SWITCH_ACTIVE.is_set():
        return True
    try:
        controls = load_controls(config_path)
        if isinstance(controls, dict) and controls.get("master_kill_switch", False):
            _KILL_SWITCH_ACTIVE.set()
            return True
    except Exception:
        return True
    return False


def is_feature_allowed(feature_name: str, config_path: Optional[str] = None) -> bool:
    """Determine if an automated/background action is permitted under governance policy.

    Restrictive safety flags whose fail-safe default is True (e.g.
    require_cleanup_dry_run, allow_thermal_auto_abort, allow_single_instance_lock)
    remain True when the kill switch is active, configuration is unreadable, or an
    exception occurs. Permissive/mutating flags fail closed to False.
    """
    failsafe = _failsafe_default(feature_name)
    try:
        if is_kill_switch_active(config_path):
            return failsafe

        if feature_name in _RUNTIME_OVERRIDES:
            return bool(_RUNTIME_OVERRIDES[feature_name])

        controls = load_controls(config_path)
        val = controls.get(feature_name, failsafe)
        if isinstance(val, bool):
            return val
        return failsafe
    except Exception:
        return failsafe


def get_governance_status(config_path: Optional[str] = None) -> Dict[str, Any]:
    """Retrieve complete snapshot of current controls, kill switch state, and config path."""
    path = get_controls_file_path(config_path)
    controls = load_controls(config_path)
    kill_active = is_kill_switch_active(config_path)

    return {
        "config_file": path,
        "config_exists": os.path.exists(path),
        "master_kill_switch_active": kill_active,
        "controls": controls,
    }


def format_status_table(config_path: Optional[str] = None) -> str:
    """Return a human-readable ASCII status table of all governance controls."""
    status = get_governance_status(config_path)
    kill = status["master_kill_switch_active"]
    controls = status["controls"]
    path = status["config_file"]

    lines = [
        "=" * 72,
        "   HARDWARE GAUNTLET - MANUAL GOVERNANCE & CONTROL STATUS",
        "=" * 72,
        f"Configuration File : {path}",
        f"Config Status      : {'Present' if status['config_exists'] else 'Missing (FAILSAFE DEFAULTS ENFORCED)'}",
        f"Master Kill Switch : {'[ACTIVE - ALL AUTOMATION HALTED]' if kill else '[INACTIVE - NORMAL]'}",
        "-" * 72,
        f"{'FEATURE / BEHAVIOR':<32} | {'STATE':<10} | {'SAFE DEFAULT':<12}",
        "-" * 72,
    ]

    for key, val in sorted(controls.items()):
        if key == "_comments":
            continue
        safe_val = FAILSAFE_CONTROLS.get(key, False)
        state_str = "ENABLED" if val and not (kill and key != "allow_thermal_auto_abort") else "DISABLED"
        lines.append(f"{key:<32} | {state_str:<10} | {str(safe_val):<12}")

    lines.append("=" * 72)
    return "\n".join(lines)
