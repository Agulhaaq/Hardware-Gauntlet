"""Verify pytest test isolation and real app-data directory guards."""

import os
import pytest

from hwscan.core.update_channel import get_secure_app_data_dir
from hwscan.core.crash_reporter import get_crash_log_dir


ISOLATED_ENV_VARS = (
    "LOCALAPPDATA",
    "APPDATA",
    "XDG_DATA_HOME",
    "XDG_CONFIG_HOME",
    "HOME",
    "USERPROFILE",
)


def test_environment_variables_redirected_to_temp_dir(tmp_path):
    """Every test must run with user/app-data env vars isolated under tmp_path."""
    tmp_root = os.path.normcase(os.path.abspath(str(tmp_path)))
    for env_var in ISOLATED_ENV_VARS:
        value = os.environ.get(env_var)
        assert value, f"{env_var} must be set during test execution"
        resolved = os.path.normcase(os.path.abspath(value))
        assert os.path.commonpath([tmp_root, resolved]) == tmp_root, (
            f"{env_var}={value!r} is not inside tmp_path {tmp_root!r}"
        )


def test_app_data_and_crash_dirs_stay_inside_temp_dir(tmp_path):
    """App data and crash log directories must resolve inside tmp_path."""
    tmp_root = os.path.normcase(os.path.abspath(str(tmp_path)))
    app_dir = os.path.normcase(os.path.abspath(get_secure_app_data_dir()))
    crash_dir = os.path.normcase(os.path.abspath(get_crash_log_dir()))

    assert os.path.commonpath([tmp_root, app_dir]) == tmp_root
    assert os.path.commonpath([tmp_root, crash_dir]) == tmp_root


def test_guard_blocks_touching_real_app_data_dir():
    """Attempting to open or create inside a real app-data dir must fail immediately."""
    import tests.conftest as conftest

    assert hasattr(conftest, "REAL_APP_DATA_DIRS")
    assert len(conftest.REAL_APP_DATA_DIRS) > 0
    real_dir = conftest.REAL_APP_DATA_DIRS[0]
    probe_file = os.path.join(real_dir, "isolation_probe_should_never_exist.txt")

    with pytest.raises(pytest.fail.Exception):
        open(probe_file, "w", encoding="utf-8")

    with pytest.raises(pytest.fail.Exception):
        os.makedirs(os.path.join(real_dir, "isolation_probe_subdir"), exist_ok=True)


def test_snapshot_detector_catches_mutations(tmp_path):
    """Directory snapshot helper must detect created, modified, and removed files."""
    import tests.conftest as conftest

    watched = str(tmp_path / "watched_real_dir")
    before = conftest._snapshot_dir_tree(watched)
    assert before is None

    os.makedirs(watched, exist_ok=True)
    after_mkdir = conftest._snapshot_dir_tree(watched)
    assert after_mkdir != before

    target = os.path.join(watched, "controls.json")
    with open(target, "w", encoding="utf-8") as f:
        f.write("{}")
    after_write = conftest._snapshot_dir_tree(watched)
    assert after_write != after_mkdir

    os.remove(target)
    after_remove = conftest._snapshot_dir_tree(watched)
    assert after_remove != after_write


def test_snapshot_ignores_monkeypatched_os_path_exists(monkeypatch):
    """Test teardown snapshot must not fail if a test monkeypatches os.path.exists."""
    import tests.conftest as conftest

    monkeypatch.setattr(os.path, "exists", lambda _p: False)
    assert conftest._snapshot_dir_tree(conftest.REAL_APP_DATA_DIRS[0]) == conftest._snapshot_dir_tree(
        conftest.REAL_APP_DATA_DIRS[0]
    )
