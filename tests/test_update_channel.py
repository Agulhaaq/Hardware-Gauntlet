"""Verification tests confirming hot-patch updater removal and safe manifest state."""

import json
import os
import subprocess
import sys

import hwscan.core.update_channel as uc
from hwscan.core.user_settings import get_setting, set_setting


REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_patch_download_and_autoload_removed():
    """Verify hot-patch download, extraction, sys.path injection, and CLI/script entry points are removed."""
    removed_symbols = (
        "download_and_apply_patch",
        "apply_patch_bundle",
        "create_patch_bundle",
        "rollback_patch",
        "init_patch_loader",
        "check_for_updates",
        "ChannelManifest",
        "MANIFEST_URL_TEMPLATE",
    )
    for sym in removed_symbols:
        assert not hasattr(uc, sym), f"Updater symbol still present: {sym}"

    # Path helpers required by user_settings and privacy remain intact
    assert callable(uc.get_secure_app_data_dir)
    assert callable(uc.get_base_directory)
    assert callable(uc.get_config_path)

    # hwscan/__main__.py must not invoke init_patch_loader or manipulate sys.path for patches
    main_path = os.path.join(REPO_ROOT, "hwscan", "__main__.py")
    with open(main_path, "r", encoding="utf-8") as f:
        main_src = f.read()
    assert "init_patch_loader" not in main_src

    # scripts/push_update.py must be removed
    assert not os.path.exists(os.path.join(REPO_ROOT, "scripts", "push_update.py"))


def test_updater_cli_flags_removed():
    """Verify --check-update, --channel, --apply-patch, and --rollback-patch CLI flags no longer exist."""
    help_res = subprocess.run(
        [sys.executable, "-m", "hwscan.cli", "--help"],
        capture_output=True,
        text=True,
    )
    assert help_res.returncode == 0
    for flag in ("--check-update", "--channel", "--apply-patch", "--patch-sha256", "--rollback-patch"):
        assert flag not in help_res.stdout

    chk_res = subprocess.run(
        [sys.executable, "-m", "hwscan.cli", "--check-update"],
        capture_output=True,
        text=True,
    )
    assert chk_res.returncode != 0


def test_stable_channel_manifest_is_harmless():
    """Verify channels/stable.json serves a harmless 1.0.0 manifest without patch_url or hash."""
    manifest_path = os.path.join(REPO_ROOT, "channels", "stable.json")
    with open(manifest_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert data["channel"] == "stable"
    assert data["version"] == "1.0.0"
    assert not data.get("patch_url")
    assert not data.get("patch_sha256")


def test_user_settings_still_works_with_trimmed_update_channel(tmp_path):
    """Ensure user_settings dependency on get_config_path remains functional."""
    cfg = str(tmp_path / "channel_config.json")
    assert set_setting("theme", "light", config_path=cfg) is True
    assert get_setting("theme", config_path=cfg) == "light"
