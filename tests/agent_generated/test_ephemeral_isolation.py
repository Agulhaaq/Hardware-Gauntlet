"""Agent-generated tests: Ephemeral execution mode isolation guarantee.

Ensures that running with ephemeral mode active guarantees zero persistent disk writes,
while allowing in-memory preference mutations and lookups.
"""

import os
import tempfile
import pytest
from hwscan.core.user_settings import (
    set_ephemeral_mode,
    is_ephemeral_mode,
    get_setting,
    set_setting,
    save_all_settings,
    get_all_settings,
    DEFAULT_SETTINGS,
)


def test_ephemeral_zero_disk_writes_under_mutations():
    with tempfile.TemporaryDirectory() as tmpdir:
        fake_cfg = os.path.join(tmpdir, "isolated_config.json")

        try:
            set_ephemeral_mode(True)
            assert is_ephemeral_mode() is True

            # Perform single setting mutation
            assert set_setting("theme", "cyberpunk", config_path=fake_cfg) is True
            assert not os.path.exists(fake_cfg)
            assert get_setting("theme", config_path=fake_cfg) == "cyberpunk"

            # Perform batch setting mutations
            batch = {
                "active_tab": "stress",
                "stress_gpu": True,
                "stress_duration": 120,
                "custom_key": "in_memory_only",
            }
            assert save_all_settings(batch, config_path=fake_cfg) is True
            assert not os.path.exists(fake_cfg)

            # Retrieve all settings
            all_settings = get_all_settings(config_path=fake_cfg)
            assert all_settings["theme"] == "cyberpunk"
            assert all_settings["active_tab"] == "stress"
            assert all_settings["stress_gpu"] is True
            assert all_settings["custom_key"] == "in_memory_only"

            # Confirm no files or tmp files were created anywhere in the directory
            assert len(os.listdir(tmpdir)) == 0
        finally:
            set_ephemeral_mode(False)
            assert is_ephemeral_mode() is False
