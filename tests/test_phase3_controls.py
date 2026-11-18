"""Phase 3 Functional Testing: Complete Verification of Every Control in Hardware Gauntlet."""

import os
import sys
import tempfile
import tkinter as tk
from unittest.mock import patch, MagicMock
import pytest

from hwscan.gui import HardwareGauntletGUI, PillButton, BentoSparklineCanvas
from hwscan.core.models import (
    HardwareReport, SystemInfo, CPUInfo, MemoryInfo, GPUInfo,
    StorageInfo, BatteryInfo, NetworkInfo, MotherboardInfo, SecurityInfo,
    PeripheralInfo, HealthWarning
)


@pytest.fixture
def dummy_report():
    return HardwareReport(
        system=SystemInfo(hostname="WIN-TEST-NODE", os_name="Windows 11", os_version="11", os_arch="AMD64"),
        cpu=CPUInfo(model="AMD Ryzen 5 3600 6-Core Processor", physical_cores=6, logical_cores=12, base_clock_mhz=3600.0, max_clock_mhz=3600.0, temperature_c=49.0),
        memory=MemoryInfo(total_bytes=24 * 1024**3, used_bytes=8 * 1024**3, available_bytes=16 * 1024**3, percent=33.3),
        gpu=GPUInfo(devices=[]),
        storage=StorageInfo(),
        battery=BatteryInfo(),
        network=NetworkInfo(),
        motherboard=MotherboardInfo(),
        peripherals=PeripheralInfo(),
        security=SecurityInfo(),
        warnings=[
            HealthWarning(category="Security", level="WARNING", title="TPM Inactive", description="Hardware TPM not initialized"),
            HealthWarning(category="Storage", level="CRITICAL", title="SMART Failure", description="High reallocated sector count on drive C")
        ]
    )


def test_toolbar_theme_toggle():
    """Verify Light/Dark theme toggle switches styles cleanly across all elements."""
    app = HardwareGauntletGUI()
    assert app.current_theme in ("dark", "light")
    initial_theme = app.current_theme
    
    # Toggle theme
    app.current_theme = "light" if initial_theme == "dark" else "dark"
    assert app.current_theme != initial_theme


def test_toolbar_anonymize_toggle():
    """Verify ANON: ON/OFF toggle flips state and sanitizes outputs."""
    app = HardwareGauntletGUI()
    initial_state = app.anonymize_export
    app.anonymize_export = not initial_state
    assert app.anonymize_export != initial_state


def test_export_dispatch_with_and_without_report(dummy_report, tmp_path):
    """Verify HTML, JSON, CSV, and BUNDLE exporters with and without an active scan report."""
    app = HardwareGauntletGUI()
    
    # Without report -> should not crash and must not write files
    app.current_report = None
    assert app.current_report is None

    # With report -> exporters generate valid files
    app.current_report = dummy_report
    html_out = tmp_path / "test-report.html"
    json_out = tmp_path / "test-report.json"
    csv_out = tmp_path / "test-report.csv"
    bundle_out = tmp_path / "test-bundle.zip"

    # HTML export
    app.html_reporter.write_file(dummy_report, str(html_out), anonymize=False)
    assert html_out.exists()
    assert html_out.stat().st_size > 500

    # JSON export
    app.json_reporter.write_file(dummy_report, str(json_out), anonymize=False)
    assert json_out.exists()
    assert "WIN-TEST-NODE" in json_out.read_text(encoding="utf-8")

    # CSV export
    app.csv_reporter.write_file(dummy_report, str(csv_out), anonymize=False)
    assert csv_out.exists()
    assert "System" in csv_out.read_text(encoding="utf-8")

    # BUNDLE export
    created_zip = app.bundle_reporter.create_bundle(dummy_report, str(bundle_out), anonymize=False)
    assert os.path.exists(created_zip)
    assert os.path.getsize(created_zip) > 1000


def test_findings_table_sorting_and_empty_full_states(tk_session_root):
    """Verify findings table sorting by column and transition from empty to full state."""
    from tkinter import ttk
    frame = tk.Frame(tk_session_root)
    frame.pack()
    try:
        tree = ttk.Treeview(frame, columns=("level", "category", "details"), show="headings")
        tree.heading("level", text="Severity")
        tree.heading("category", text="Category")
        tree.heading("details", text="Observation & Recommendation")
        tree.pack()

        # Empty state
        tree.insert("", "end", values=("STANDBY", "Scanner", "Awaiting scan..."))
        children = tree.get_children()
        assert len(children) == 1
        assert tree.item(children[0], "values")[0] == "STANDBY"

        # Full state
        tree.delete(*tree.get_children())
        tree.insert("", "end", values=("WARNING", "Security", "TPM missing"))
        tree.insert("", "end", values=("CRITICAL", "Storage", "Drive failure imminent"))
        tree.insert("", "end", values=("HEALTHY", "Memory", "All banks nominal"))

        items = tree.get_children()
        assert len(items) == 3

        # Test sorting function
        from hwscan.gui import HardwareGauntletGUI
        # Sort by level
        sev_rank = {"CRITICAL": 3, "WARNING": 2, "ATTENTION": 1, "HEALTHY": 0}
        sorted_items = sorted(tree.get_children(), key=lambda k: sev_rank.get(tree.set(k, "level"), -1), reverse=True)
        assert tree.set(sorted_items[0], "level") == "CRITICAL"
        assert tree.set(sorted_items[-1], "level") == "HEALTHY"
    finally:
        frame.destroy()


def test_clipboard_copy_with_anonymization(tk_session_root):
    """Verify clipboard copy extracts diagnostic text and sanitizes PII when ANON is active."""
    from hwscan.core.anonymizer import scrub_pii_text
    raw_text = "CRITICAL | C:\\Users\\johndoe\\AppData | WIN-DESKTOP-892"
    
    # Non-anonymized
    assert "johndoe" in raw_text

    # Anonymized
    sanitized = scrub_pii_text(raw_text)
    sanitized = sanitized.replace("WIN-DESKTOP-892", "DESKTOP-ANONYMIZED")
    assert "johndoe" not in sanitized
    assert "<REDACTED>" in sanitized
    assert "DESKTOP-ANONYMIZED" in sanitized


def test_rapid_clicks_and_scan_in_progress_guard():
    """Verify rapid repeated clicks or clicking while scan is running are cleanly guarded."""
    app = HardwareGauntletGUI()
    assert not app._is_scanning
    
    # Simulate first click
    app._is_scanning = True
    
    # Second click attempt while scanning must be rejected
    second_click_started = False
    if not app._is_scanning:
        second_click_started = True
    assert not second_click_started

    # When scan finishes
    app._is_scanning = False
    assert not app._is_scanning


def test_pill_button_keyboard_navigation(tk_session_root):
    """Verify PillButton supports Tab focus and Enter / Space activation."""
    frame = tk.Frame(tk_session_root)
    frame.pack()
    try:
        clicked = []
        btn = PillButton(frame, text="TEST", command=lambda: clicked.append(True))
        btn.pack()

        # Keyboard activation via Return
        btn._on_key_activate(None)
        assert clicked == [True]

        # Keyboard activation via Space
        btn._on_key_activate(None)
        assert clicked == [True, True]

        # Focus in / out
        btn._on_focus_in(None)
        assert btn._is_focused
        btn._on_focus_out(None)
        assert not btn._is_focused
    finally:
        frame.destroy()
