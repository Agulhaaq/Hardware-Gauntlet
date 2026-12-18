"""Tests ensuring hwscan.__version__ is the single source of truth across code and metadata."""

import json
import os
import re
import subprocess
import sys
import tkinter as tk
from unittest.mock import MagicMock

import hwscan
from hwscan.core.i18n import _t, get_locale, set_locale
from hwscan.core.system_info import HardwareScannerEngine
from hwscan.reporters.html_reporter import HTMLReporter

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HWSCAN_DIR = os.path.join(REPO_ROOT, "hwscan")

SEMVER_RE = re.compile(
    r"(?<![\d.])v?\d+\.\d+\.\d+(?:[-.]?(?:rc|alpha|beta|dev|a|b)\d*)?(?![\d.])",
    re.IGNORECASE,
)


def test_version_values_and_pep440_pyproject():
    import tomllib

    assert hwscan.__version__ == "1.1.0-rc1"

    pyproject_path = os.path.join(REPO_ROOT, "pyproject.toml")
    with open(pyproject_path, "rb") as f:
        meta = tomllib.load(f)

    assert meta["project"]["version"] == "1.1.0rc1"
    assert meta["project"]["version"] == hwscan.__version__.replace("-", "")

    # Desktop entry Version=1.0 tracks the freedesktop spec, not the app version
    desktop_path = os.path.join(REPO_ROOT, "hardware-gauntlet.desktop")
    with open(desktop_path, "r", encoding="utf-8") as f:
        desktop_text = f.read()
    assert "Version=1.0" in desktop_text


def test_locales_app_tag_interpolates_runtime_version(monkeypatch):
    prev_locale = get_locale()
    try:
        for lang in ("en", "de", "es"):
            set_locale(lang)
            rendered = _t("app.tag")
            assert f"v{hwscan.__version__}" in rendered
            assert "{version}" not in rendered
            assert "1.0.0" not in rendered

            monkeypatch.setattr(hwscan, "__version__", "9.9.9-test")
            rendered_dynamic = _t("app.tag")
            assert "v9.9.9-test" in rendered_dynamic

            raw_path = os.path.join(HWSCAN_DIR, "locales", f"{lang}.json")
            with open(raw_path, "r", encoding="utf-8") as f:
                raw_data = json.load(f)
            assert "{version}" in raw_data["app.tag"]
    finally:
        set_locale(prev_locale)


def test_html_reporter_footer_reads_runtime_version(monkeypatch):
    import hwscan.reporters.html_reporter as hr

    report = HardwareScannerEngine().run_full_scan()
    html_out = HTMLReporter().to_html(report)
    assert f"{hwscan.__app_name__} v{hwscan.__version__}" in html_out

    monkeypatch.setattr(hr, "__version__", "9.9.9-test")
    html_dynamic = HTMLReporter().to_html(report)
    assert f"{hwscan.__app_name__} v9.9.9-test" in html_dynamic


def test_gui_tag_label_reads_runtime_version(monkeypatch, tk_session_root):
    import hwscan.gui as gui_mod

    monkeypatch.setattr(gui_mod, "__version__", "9.9.9-test")
    app = gui_mod.HardwareGauntletGUI()
    monkeypatch.setattr(app.engine, "run_full_scan", MagicMock())

    created_labels = []
    orig_label_init = tk.Label.__init__

    def cap_label(self, *args, **kwargs):
        orig_label_init(self, *args, **kwargs)
        created_labels.append(self)

    monkeypatch.setattr(tk.Label, "__init__", cap_label)

    fake_root = tk.Toplevel(tk_session_root)
    fake_root.withdraw()
    captured_tags = []

    def check_labels():
        for lbl in created_labels:
            try:
                txt = lbl.cget("text")
            except tk.TclError:
                continue
            if "Pure Local" in txt or "9.9.9-test" in txt:
                captured_tags.append(txt)
        try:
            fake_root.destroy()
        except tk.TclError:
            pass

    monkeypatch.setattr(fake_root, "mainloop", check_labels)
    monkeypatch.setattr(tk, "Tk", lambda *_a, **_kw: fake_root)

    app._run_tkinter()
    assert any("v9.9.9-test" in t for t in captured_tags), f"Expected dynamic version tag, got {captured_tags}"


def test_cli_version_matches_single_source_of_truth():
    result = subprocess.run(
        [sys.executable, "-m", "hwscan.cli", "--version"],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0
    assert f"{hwscan.__app_name__} v{hwscan.__version__}" in result.stdout


def test_no_stray_hardcoded_version_strings_in_hwscan_source():
    stray = []
    for root, dirs, files in os.walk(HWSCAN_DIR):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for fname in files:
            if not fname.endswith((".py", ".json")):
                continue
            fpath = os.path.join(root, fname)
            rel = os.path.relpath(fpath, REPO_ROOT).replace("\\", "/")
            with open(fpath, "r", encoding="utf-8", errors="ignore") as fp:
                for line_no, line in enumerate(fp, 1):
                    if rel == "hwscan/__init__.py" and line.strip().startswith("__version__"):
                        continue
                    for m in SEMVER_RE.finditer(line):
                        stray.append(f"{rel}:{line_no}: {m.group(0)} ({line.strip()})")

    assert not stray, "Found stray hardcoded version strings outside hwscan/__init__.py:\n" + "\n".join(stray)
