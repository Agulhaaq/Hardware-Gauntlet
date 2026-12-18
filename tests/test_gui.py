"""Unit tests for UI components and theme system in hwscan.gui."""

import sys
import tkinter as tk
from unittest.mock import MagicMock, patch
from PIL import Image
from hwscan.gui import (
    THEMES,
    create_smooth_pill_img,
    PillButton,
    RadialDialWidget,
    PillToggle,
    TelemetryWaveCanvas,
    BentoSparklineCanvas,
    BubbleCapsuleStrip,
    HardwareGauntletGUI,
    POWERSHELL_CLEANUP_COMMANDS,
    execute_powershell_cleanup,
    enable_high_dpi_awareness
)


def test_themes_structure():
    assert "dark" in THEMES
    assert "light" in THEMES
    required_keys = ["bg", "surface", "card", "text", "accent", "btn_bg", "border"]
    for theme_name, theme in THEMES.items():
        for key in required_keys:
            assert key in theme, f"Missing key '{key}' in theme '{theme_name}'"


def test_create_smooth_pill_img():
    img = create_smooth_pill_img(80, 28, fill_color="#ffffff", border_color="#333333", scale=2)
    assert isinstance(img, Image.Image)
    assert img.size == (80, 28)
    assert img.mode == "RGBA"


def test_gui_pill_button_component(tk_session_root):
    frame = tk.Frame(tk_session_root)
    frame.pack()
    try:
        btn = PillButton(frame, text="SCAN", width=100, height=32, is_primary=True)
        assert btn.text == "SCAN"
        assert btn.is_primary

        th = THEMES["dark"]
        btn.set_theme(
            bg_parent=th["bg"],
            fill_primary=th["accent"],
            text_primary=th["accent_text"],
            fill_secondary=th["btn_bg"],
            text_secondary=th["btn_fg"],
            border_color=th["btn_border"]
        )

        btn.set_text("PAUSE")
        assert btn.text == "PAUSE"

        btn.set_state(tk.DISABLED)
        assert btn.state == tk.DISABLED

        btn.set_state(tk.NORMAL)
        assert btn.state == tk.NORMAL
    finally:
        frame.destroy()


def test_gui_radial_dial_widget(tk_session_root):
    frame = tk.Frame(tk_session_root)
    frame.pack()
    try:
        dial = RadialDialWidget(frame, size=160, title="HEALTH SCORE", value_str="95", percent=95.0)
        assert dial.value_str == "95"
        assert dial.percent == 95.0

        dial.update_value("100", 100.0, sub_str="PERFECT", unit="%")
        assert dial.value_str == "100"
        assert dial.sub_str == "PERFECT"
        assert dial.percent == 100.0

        th = THEMES["dark"]
        dial.set_theme(
            bg=th["dial_bg"],
            active_color=th["dial_active"],
            inactive_color=th["dial_inactive"],
            text_color=th["text"],
            dim_color=th["text_dim"]
        )
    finally:
        frame.destroy()


def test_gui_pill_toggle(tk_session_root):
    frame = tk.Frame(tk_session_root)
    frame.pack()
    try:
        toggled_state = []
        toggle = PillToggle(frame, initial=False, on_toggle=lambda state: toggled_state.append(state))
        assert not toggle.is_on

        # Simulate click
        toggle._on_click(None)
        assert toggle.is_on
        assert toggled_state == [True]

        th = THEMES["dark"]
        toggle.set_theme(
            bg_parent=th["card"],
            pill_bg_off=th["pill_bg_off"],
            pill_border_off=th["pill_border_off"],
            pill_bg_on=th["pill_bg_on"],
            knob_on=th["pill_knob_on"],
            knob_off=th["pill_knob_off"]
        )
    finally:
        frame.destroy()


def test_gui_telemetry_wave(tk_session_root):
    frame = tk.Frame(tk_session_root)
    frame.pack()
    try:
        wave = TelemetryWaveCanvas(frame, width=200, height=40)
        assert wave.w == 200
        assert wave.h == 40
        wave.set_theme(bg="#15151a", wave_color="#ffffff")
    finally:
        frame.destroy()


def test_gui_bento_sparkline(tk_session_root):
    frame = tk.Frame(tk_session_root)
    frame.pack()
    try:
        spark = BentoSparklineCanvas(frame, width=240, height=48)
        assert spark.w == 240
        assert spark.h == 48
        spark.set_theme(bg="#121826", bar_color="#3b82f6", bar_highlight="#60a5fa")
        spark.update_history(0.75)
        assert len(spark.values) == spark.bar_count
    finally:
        frame.destroy()


def test_gui_bubble_capsule_strip(tk_session_root):
    frame = tk.Frame(tk_session_root)
    frame.pack()
    try:
        strip_state = []
        strip = BubbleCapsuleStrip(
            frame,
            icon="⚡",
            title="ROOM LAMP",
            desc="Control Lighting Unit",
            initial=True,
            on_toggle=lambda s: strip_state.append(s)
        )
        assert strip.is_on
        assert strip.title == "ROOM LAMP"

        strip._on_click(None)
        assert not strip.is_on
        assert strip_state == [False]
    finally:
        frame.destroy()


def test_hardware_gauntlet_gui_instance():
    app = HardwareGauntletGUI()
    assert app.current_theme == "dark"
    assert app.engine is not None
    assert app.stress_engine is not None


def test_powershell_cleanup_commands():
    required_keys = ["temp", "recycle_bin", "dns_flush", "update_cache", "full_cleanup"]
    for k in required_keys:
        assert k in POWERSHELL_CLEANUP_COMMANDS
        cmd = POWERSHELL_CLEANUP_COMMANDS[k]
        assert isinstance(cmd, str)
        assert len(cmd) > 10
        assert "ErrorAction SilentlyContinue" in cmd


def test_execute_powershell_cleanup():
    code, out, err = execute_powershell_cleanup("Write-Output 'cleanup-test-ok'")
    assert code == 0
    if sys.platform == "win32":
        assert "cleanup-test-ok" in out
    else:
        assert out == "PowerShell cleanup requires Windows environment."

    with patch("hwscan.gui.sys.platform", "linux"):
        ncode, nout, nerr = execute_powershell_cleanup("Write-Output 'ignored'")
        assert (ncode, nout, nerr) == (0, "PowerShell cleanup requires Windows environment.", "")

    fake_proc = MagicMock()
    fake_proc.returncode = 0
    fake_proc.communicate.return_value = ("cleanup-test-ok\n", "")
    fake_startup = MagicMock(dwFlags=0, wShowWindow=1)
    with (
        patch("hwscan.gui.sys.platform", "win32"),
        patch("hwscan.gui.subprocess.STARTUPINFO", return_value=fake_startup, create=True),
        patch("hwscan.gui.subprocess.STARTF_USESHOWWINDOW", 1, create=True),
        patch("hwscan.gui.subprocess.CREATE_NO_WINDOW", 0x08000000, create=True),
        patch("hwscan.gui.subprocess.Popen", return_value=fake_proc) as mock_popen,
    ):
        wcode, wout, werr = execute_powershell_cleanup("Write-Output 'cleanup-test-ok'")
        assert wcode == 0
        assert "cleanup-test-ok" in wout
        assert werr == ""
        mock_popen.assert_called_once()
        assert fake_startup.wShowWindow == 0


def test_enable_high_dpi_awareness():
    # Calling enable_high_dpi_awareness should not raise exceptions across platforms
    enable_high_dpi_awareness()


def test_resolve_os_tool_command():
    import sys
    from hwscan.gui import resolve_os_tool_command

    assert resolve_os_tool_command("taskmgr.exe") == ["taskmgr.exe"]
    assert resolve_os_tool_command(["perfmon.exe", "/report"]) == ["perfmon.exe", "/report"]

    resolved = resolve_os_tool_command([
        ["nonexistent_binary_gauntlet_999"],
        [sys.executable, "--version"],
    ])
    assert resolved == [sys.executable, "--version"]


def test_gui_theme_fallback_on_invalid_setting(monkeypatch):
    monkeypatch.setattr("hwscan.gui.get_setting", lambda k, d=None: "corrupt_theme" if k == "theme" else d)
    app = HardwareGauntletGUI()
    assert app.current_theme == "dark"


def test_platform_uname_fields_are_strings():
    import platform
    u = platform.uname()
    formatted = f"{u.system} {u.release} ({u.machine})"
    assert isinstance(formatted, str)
    assert len(formatted) > 3


