"""Native Desktop GUI Application for Hardware Gauntlet with Ultra-Smooth Anti-Aliased 100Days Aesthetic.

Engineered with:
- Retina-grade supersampled (Lanczos) anti-aliased radial dials (matching 26°C thermostat)
- Smooth anti-aliased capsule pill buttons (PillButton) with zero polygon distortion
- Smooth animated sliding pill toggle switches (PillToggle)
- High-framerate tear-free in-place telemetry wave spline (TelemetryWaveCanvas)
- Minimalist duotone monochrome styling (Obsidian & crisp Slate)
- Single-instance mutex enforcement & manual scan execution
"""

import os
import sys
import platform
import time
import math
import shutil
import subprocess
import webbrowser
import threading
import inspect
import psutil
from typing import Optional, Dict, Any, Callable, Tuple, List, Sequence, Union

from PIL import Image, ImageDraw, ImageTk

from hwscan import __version__
from hwscan.core.i18n import _t
from hwscan.core.system_info import HardwareScannerEngine
from hwscan.reporters.html_reporter import HTMLReporter
from hwscan.reporters.json_reporter import JSONReporter
from hwscan.reporters.csv_reporter import CSVReporter
from hwscan.reporters.bundle import DiagnosticBundleReporter
from hwscan.core.user_settings import get_setting, set_setting
from hwscan.core.utils import format_bytes, format_hz
from hwscan.core.stress_test import StressTestEngine
from hwscan.core.instance_guard import (
    acquire_single_instance_lock,
    release_single_instance_lock,
    WINDOW_TITLE
)
from hwscan.core.cleanup import (
    clean_storage,
    clean_ram,
    clean_cpu,
    clean_network_cache,
    run_full_system_cleanup
)
from hwscan.core.deep_cleanup import (
    clean_component_store,
    clean_driver_and_kernel_store,
    optimize_system_storage_overhead,
    clean_developer_caches,
    run_deep_system_optimization
)
from hwscan.core.hardware_health import (
    audit_thermal_health,
    audit_battery_longevity,
    optimize_ssd_trim,
    run_hardware_health_suite
)
from hwscan.core.physical_maintenance import (
    generate_physical_maintenance_guide,
    get_fan_and_heatsink_cleaning_protocol,
    get_thermal_repasting_advisor,
    get_peripherals_and_ports_hygiene_guide
)
from hwscan.core.startup_service_tuner import (
    audit_startup_applications,
    audit_background_services,
    audit_power_and_latency_profiles,
    run_startup_optimization_suite
)

from hwscan.assets_data import LOGO_WHITE_B64, LOGO_BLACK_B64

import tkinter as tk
from tkinter import ttk, messagebox, filedialog


THEMES: Dict[str, Dict[str, Any]] = {
    "dark": {
        "name": "dark",
        "bg": "#08080a",
        "surface": "#101014",
        "card": "#15151a",
        "card_alt": "#1c1c22",
        "border": "#25252e",
        "border_subtle": "#1a1a20",
        "border_light": "#363644",
        "text": "#ffffff",
        "text_dim": "#a1a1aa",
        "text_muted": "#71717a",
        "accent": "#ffffff",
        "accent_text": "#08080a",
        "accent_hover": "#e4e4e7",
        "btn_bg": "#1c1c22",
        "btn_fg": "#ffffff",
        "btn_border": "#2a2a34",
        "btn_hover": "#262630",
        "pill_bg_off": "#202026",
        "pill_border_off": "#343440",
        "pill_bg_on": "#ffffff",
        "pill_knob_on": "#08080a",
        "pill_knob_off": "#8e8e98",
        "dial_bg": "#15151a",
        "dial_active": (255, 255, 255, 255),
        "dial_inactive": (38, 38, 48, 255),
        "wave_color": "#ffffff",
        "console_bg": "#0c0c0e",
        "console_fg": "#e4e4e7",
        "tree_bg": "#101014",
        "tree_fg": "#ffffff",
        "tree_alt": "#131318",
        "tree_head_bg": "#17171d",
        "tree_head_fg": "#ffffff",
        "tree_sel_bg": "#25252e",
        "tree_sel_fg": "#ffffff",
        "tab_bg": "#17171d",
        "tab_fg": "#a1a1aa",
        "tab_sel_bg": "#ffffff",
        "tab_sel_fg": "#08080a",
        "capsule_bg": "#121217",
        "capsule_border": "#252532",
        "toggle_text": "☀️ LIGHT",
        "logo_file": "logo_white_48.png",
        "logo_fallback": "logo_white.png",
    },
    "light": {
        "name": "light",
        "bg": "#f5f5f7",
        "surface": "#ffffff",
        "card": "#ffffff",
        "card_alt": "#f0f0f4",
        "border": "#e5e5ea",
        "border_subtle": "#ededf2",
        "border_light": "#d1d1d6",
        "text": "#09090b",
        "text_dim": "#64748b",
        "text_muted": "#94a3b8",
        "accent": "#09090b",
        "accent_text": "#ffffff",
        "accent_hover": "#27272a",
        "btn_bg": "#ffffff",
        "btn_fg": "#0f172a",
        "btn_border": "#e2e8f0",
        "btn_hover": "#f1f5f9",
        "pill_bg_off": "#e5e5ea",
        "pill_border_off": "#d1d1d6",
        "pill_bg_on": "#09090b",
        "pill_knob_on": "#ffffff",
        "pill_knob_off": "#8e8e93",
        "capsule_bg": "#f9f9fb",
        "capsule_border": "#e2e8f0",
        "dial_bg": "#ffffff",
        "dial_active": (9, 9, 11, 255),
        "dial_inactive": (226, 232, 240, 255),
        "wave_color": "#09090b",
        "console_bg": "#f8fafc",
        "console_fg": "#0f172a",
        "tree_bg": "#ffffff",
        "tree_fg": "#09090b",
        "tree_alt": "#f8fafc",
        "tree_head_bg": "#f1f5f9",
        "tree_head_fg": "#0f172a",
        "tree_sel_bg": "#e2e8f0",
        "tree_sel_fg": "#09090b",
        "tab_bg": "#f1f5f9",
        "tab_fg": "#64748b",
        "tab_sel_bg": "#09090b",
        "tab_sel_fg": "#ffffff",
        "toggle_text": "🌙 DARK",
        "logo_file": "logo_black_48.png",
        "logo_fallback": "logo_black.png",
    }
}


POWERSHELL_CLEANUP_COMMANDS: Dict[str, str] = {
    "temp": (
        "& { Get-ChildItem -Path $env:TEMP, 'C:\\Windows\\Temp' -Recurse -Force -ErrorAction SilentlyContinue | "
        "Where-Object { -not $_.PSIsContainer } | Remove-Item -Force -ErrorAction SilentlyContinue; "
        "Write-Output 'User and system temporary files purged.' }"
    ),
    "recycle_bin": (
        "& { Clear-RecycleBin -Force -ErrorAction SilentlyContinue; "
        "Write-Output 'Recycle Bin emptied across all mounted storage volumes.' }"
    ),
    "dns_flush": (
        "& { Clear-DnsClientCache -ErrorAction SilentlyContinue; ipconfig /flushdns; "
        "Write-Output 'DNS client resolver cache and active sockets flushed.' }"
    ),
    "update_cache": (
        "& { Stop-Service -Name wuauserv -WarningAction SilentlyContinue -ErrorAction SilentlyContinue; "
        "Remove-Item -Path 'C:\\Windows\\SoftwareDistribution\\Download\\*' -Recurse -Force -ErrorAction SilentlyContinue; "
        "Start-Service -Name wuauserv -WarningAction SilentlyContinue -ErrorAction SilentlyContinue; "
        "Write-Output 'Windows Update software distribution download cache purged.' }"
    ),
    "full_cleanup": (
        "& { Write-Output '=== Commencing Full System Optimization Pipeline ==='; "
        "Get-ChildItem -Path $env:TEMP, 'C:\\Windows\\Temp' -Recurse -Force -ErrorAction SilentlyContinue | Where-Object { -not $_.PSIsContainer } | Remove-Item -Force -ErrorAction SilentlyContinue; "
        "Write-Output '[1/4] Temp files purged.'; "
        "Clear-RecycleBin -Force -ErrorAction SilentlyContinue; "
        "Write-Output '[2/4] Recycle Bin emptied.'; "
        "Clear-DnsClientCache -ErrorAction SilentlyContinue; ipconfig /flushdns; "
        "Write-Output '[3/4] DNS cache flushed.'; "
        "Stop-Service -Name wuauserv -WarningAction SilentlyContinue -ErrorAction SilentlyContinue; "
        "Remove-Item -Path 'C:\\Windows\\SoftwareDistribution\\Download\\*' -Recurse -Force -ErrorAction SilentlyContinue; "
        "Start-Service -Name wuauserv -WarningAction SilentlyContinue -ErrorAction SilentlyContinue; "
        "Write-Output '[4/4] Windows Update download cache purged.'; "
        "Write-Output '=== Full System Optimization Finished ===' }"
    )
}


def execute_powershell_cleanup(script: str, timeout: int = 60) -> Tuple[int, str, str]:
    """Execute a powershell cleanup command silently without console flashing and return (returncode, stdout, stderr)."""
    try:
        from hwscan.core.governance import is_kill_switch_active
        if is_kill_switch_active():
            return 1, "", "Blocked: Master Kill Switch is active."
    except Exception as ex:
        return 1, "", f"Blocked: Governance check failed ({ex})."
    if sys.platform != "win32":
        return 0, "PowerShell cleanup requires Windows environment.", ""
    try:
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = 0
        proc = subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-Command", script],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            startupinfo=startupinfo,
            creationflags=subprocess.CREATE_NO_WINDOW
        )
        out, err = proc.communicate(timeout=timeout)
        return proc.returncode, out or "", err or ""
    except Exception as ex:
        return 1, "", str(ex)


def get_asset_file_path(filename: str) -> str:
    """Resolve asset paths for standalone portable executable, PyInstaller bundle, or local source."""
    candidates = []
    if hasattr(sys, "_MEIPASS"):
        candidates.append(os.path.join(sys._MEIPASS, "assets", filename))
        candidates.append(os.path.join(sys._MEIPASS, filename))
    exe_dir = os.path.dirname(os.path.abspath(sys.executable))
    candidates.append(os.path.join(exe_dir, "assets", filename))
    candidates.append(os.path.join(exe_dir, filename))
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    candidates.append(os.path.join(repo_root, "assets", filename))
    candidates.append(os.path.join(repo_root, filename))

    for p in candidates:
        if os.path.exists(p):
            return p
    return os.path.join(repo_root, "assets", filename)


def create_smooth_pill_img(w: int, h: int, fill_color: str, border_color: Optional[str] = None, scale: int = 3) -> Image.Image:
    """Render a pixel-perfect, anti-aliased pill capsule with Lanczos downsampling."""
    ws = w * scale
    hs = h * scale
    rad = hs / 2.0
    im = Image.new("RGBA", (ws, hs), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([1, 1, ws - 2, hs - 2], radius=rad, fill=fill_color, outline=border_color, width=scale if border_color else 0)
    return im.resize((w, h), Image.Resampling.LANCZOS)


class PillButton(tk.Canvas):
    """Ultra-smooth anti-aliased capsule pill button using supersampled PIL textures."""

    def __init__(self, parent, text="BUTTON", command=None, width=120, height=32, is_primary=True, font=("Segoe UI", 8, "bold"), **kwargs):
        super().__init__(parent, width=width, height=height, highlightthickness=0, cursor="hand2", takefocus=1, **kwargs)
        self.text = text
        self.command = command
        self.w = width
        self.h = height
        self.is_primary = is_primary
        self.btn_font = font
        self.state = tk.NORMAL

        self.bg_parent = "#101014"
        self.fill_color = "#ffffff" if is_primary else "#1c1c22"
        self.text_color = "#08080a" if is_primary else "#ffffff"
        self.hover_color = "#e4e4e7" if is_primary else "#262630"
        self.border_color = "#ffffff" if is_primary else "#2a2a34"
        self._is_hovered = False
        self._is_focused = False

        self._img_norm: Optional[ImageTk.PhotoImage] = None
        self._img_hover: Optional[ImageTk.PhotoImage] = None
        self._img_disabled: Optional[ImageTk.PhotoImage] = None

        self._bg_img_id = None
        self._text_id = None

        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)
        self.bind("<FocusIn>", self._on_focus_in)
        self.bind("<FocusOut>", self._on_focus_out)
        self.bind("<Return>", self._on_key_activate)
        self.bind("<space>", self._on_key_activate)
        self._bake_images()
        self.draw()

    def set_theme(self, bg_parent: str, fill_primary: str, text_primary: str, fill_secondary: str, text_secondary: str, border_color: str):
        self.bg_parent = bg_parent
        self.configure(bg=bg_parent)
        if self.is_primary:
            self.fill_color = fill_primary
            self.text_color = text_primary
            self.hover_color = "#e4e4e7" if fill_primary == "#ffffff" else "#27272a"
            self.border_color = fill_primary
        else:
            self.fill_color = fill_secondary
            self.text_color = text_secondary
            self.hover_color = "#282832" if fill_secondary == "#1c1c22" else "#f1f5f9"
            self.border_color = border_color
        self._bake_images()
        self.draw()

    def _bake_images(self):
        norm_raw = create_smooth_pill_img(self.w, self.h, self.fill_color, self.border_color if not self.is_primary else None)
        self._img_norm = ImageTk.PhotoImage(norm_raw)

        hover_raw = create_smooth_pill_img(self.w, self.h, self.hover_color, self.border_color if not self.is_primary else None)
        self._img_hover = ImageTk.PhotoImage(hover_raw)

        dis_raw = create_smooth_pill_img(self.w, self.h, "#22222a" if not self.is_primary else "#3f3f46", None)
        self._img_disabled = ImageTk.PhotoImage(dis_raw)

    def set_text(self, new_text: str):
        self.text = new_text
        if self._text_id:
            self.itemconfig(self._text_id, text=new_text)
        else:
            self.draw()

    def set_state(self, state: str):
        self.state = state
        self.configure(cursor="hand2" if state == tk.NORMAL else "arrow")
        self.draw()

    def _on_enter(self, e):
        if self.state == tk.NORMAL:
            self._is_hovered = True
            self.draw()

    def _on_leave(self, e):
        self._is_hovered = False
        self.draw()

    def _on_focus_in(self, e):
        if self.state == tk.NORMAL:
            self._is_focused = True
            self.draw()

    def _on_focus_out(self, e):
        self._is_focused = False
        self.draw()

    def _on_key_activate(self, e):
        if self.state == tk.NORMAL and self.command:
            self.command()

    def _on_click(self, e):
        if self.state == tk.NORMAL and self.command:
            self.command()

    def draw(self):
        self.delete("all")
        if self.state == tk.DISABLED:
            img = self._img_disabled
            t_col = "#71717a"
        elif self._is_hovered or self._is_focused:
            img = self._img_hover
            t_col = self.text_color
        else:
            img = self._img_norm
            t_col = self.text_color

        self._bg_img_id = self.create_image(0, 0, anchor="nw", image=img)
        cx = int(round(self.w / 2.0))
        cy = int(round(self.h / 2.0))
        self._text_id = self.create_text(cx, cy, text=self.text, fill=t_col, font=self.btn_font)

        if self._is_focused and self.state == tk.NORMAL:
            self.create_rectangle(1, 1, self.w - 2, self.h - 2, outline="#38bdf8", width=1.5)


class RadialDialWidget(tk.Canvas):
    """Retina-grade supersampled (Lanczos) circular radial tick dial matching 26°C thermostat."""

    def __init__(self, parent, size: int = 176, title: str = "GAUGE", value_str: str = "--", unit: str = "", sub_str: str = "READY", percent: float = 0.0, **kwargs):
        super().__init__(parent, width=size, height=size, highlightthickness=0, **kwargs)
        self.dial_size = size
        self.title_text = title
        self.value_str = value_str
        self.unit = unit
        self.sub_str = sub_str
        self.percent = percent

        self.bg_color = "#15151a"
        self.dial_active = (255, 255, 255, 255)
        self.dial_inactive = (38, 38, 48, 255)
        self.text_color = "#ffffff"
        self.dim_color = "#a1a1aa"

        self._bg_img_id = None
        self._val_text_id = None
        self._sub_text_id = None
        self._title_text_id = None
        self._current_photo = None
        self._last_rendered_pct = -1.0

        self.draw()

    def set_theme(self, bg: str, active_color: Tuple[int, int, int, int], inactive_color: Tuple[int, int, int, int], text_color: str, dim_color: str):
        self.bg_color = bg
        self.dial_active = active_color
        self.dial_inactive = inactive_color
        self.text_color = text_color
        self.dim_color = dim_color
        self.configure(bg=bg)
        self._last_rendered_pct = -1.0
        self.draw()

    def update_value(self, value_str: str, percent: float = 0.0, sub_str: str = "", unit: Optional[str] = None):
        self.value_str = value_str
        self.percent = max(0.0, min(100.0, percent))
        if sub_str:
            self.sub_str = sub_str
        if unit is not None:
            self.unit = unit
        self.draw()

    def draw(self):
        # 1. Re-render smooth ticks image with Pillow 2x supersampling if percentage changed
        scale = 2
        w_s = self.dial_size * scale
        h_s = self.dial_size * scale

        # Only recompute dial bitmap if percentage changed or theme invalidated
        pct_key = round(self.percent, 1)
        if pct_key != self._last_rendered_pct:
            self._last_rendered_pct = pct_key

            # Background color tuple
            bg_rgb = self.winfo_rgb(self.bg_color)
            bg_tuple = (bg_rgb[0] >> 8, bg_rgb[1] >> 8, bg_rgb[2] >> 8, 255)

            img = Image.new("RGBA", (w_s, h_s), bg_tuple)
            draw = ImageDraw.Draw(img)

            cx = w_s / 2.0
            cy = h_s / 2.0
            radius = (w_s / 2.0) - (24 * scale)
            inner_radius = radius - (14 * scale)

            start_angle = 135.0
            sweep_angle = 270.0
            num_ticks = 42

            active_count = int(round((self.percent / 100.0) * num_ticks))

            for i in range(num_ticks):
                frac = i / float(num_ticks - 1)
                deg = start_angle + frac * sweep_angle
                rad = math.radians(deg)

                x1 = cx + (inner_radius * math.cos(rad))
                y1 = cy + (inner_radius * math.sin(rad))
                x2 = cx + (radius * math.cos(rad))
                y2 = cy + (radius * math.sin(rad))

                col = self.dial_active if (i <= active_count and active_count > 0) else self.dial_inactive
                line_w = int(round(3.5 * scale)) if (i <= active_count and active_count > 0) else int(round(2.2 * scale))
                draw.line([(x1, y1), (x2, y2)], fill=col, width=line_w)

            # High-grade Lanczos downscale for silky smooth anti-aliased lines
            smooth_img = img.resize((self.dial_size, self.dial_size), Image.Resampling.LANCZOS)
            self._current_photo = ImageTk.PhotoImage(smooth_img)

        # 2. Update Canvas image and text objects
        self.delete("all")
        cx = int(round(self.dial_size / 2.0))
        cy = int(round(self.dial_size / 2.0))

        if self._current_photo:
            self.create_image(0, 0, anchor="nw", image=self._current_photo)

        display_val = f"{self.value_str}{self.unit}"
        val_font_size = 20 if len(display_val) <= 4 else 15
        self.create_text(cx, cy - 8, text=display_val, fill=self.text_color, font=("Segoe UI", val_font_size, "bold"))
        self.create_text(cx, cy + 16, text=self.sub_str.upper(), fill=self.dim_color, font=("Segoe UI", 8, "bold"))
        self.create_text(cx, self.dial_size - 20, text=self.title_text.upper(), fill=self.dim_color, font=("Segoe UI", 8, "bold"))


class PillToggle(tk.Canvas):
    """Ultra-smooth anti-aliased capsule pill toggle with sliding animation."""

    def __init__(self, parent, initial: bool = True, on_toggle: Optional[Callable[[bool], None]] = None, **kwargs):
        super().__init__(parent, width=46, height=24, highlightthickness=0, cursor="hand2", takefocus=1, **kwargs)
        self.is_on = initial
        self.on_toggle = on_toggle
        self.bg_parent = "#15151a"
        self._is_focused = False

        self.pill_bg_off = "#202026"
        self.pill_border_off = "#343440"
        self.pill_bg_on = "#ffffff"
        self.pill_knob_on = "#08080a"
        self.pill_knob_off = "#8e8e98"

        self._current_knob_x = 25.0 if initial else 3.0
        self._target_knob_x = 25.0 if initial else 3.0
        self._animating = False

        self._track_on_img = None
        self._track_off_img = None
        self._knob_on_img = None
        self._knob_off_img = None

        self.bind("<Button-1>", self._on_click)
        self.bind("<FocusIn>", self._on_focus_in)
        self.bind("<FocusOut>", self._on_focus_out)
        self.bind("<Return>", self._on_key_toggle)
        self.bind("<space>", self._on_key_toggle)
        self._bake_textures()
        self.draw()

    def _on_focus_in(self, event):
        self._is_focused = True
        self.draw()

    def _on_focus_out(self, event):
        self._is_focused = False
        self.draw()

    def _on_key_toggle(self, event):
        self._on_click(event)

    def set_theme(self, bg_parent: str, pill_bg_off: str, pill_border_off: str, pill_bg_on: str, knob_on: str, knob_off: str):
        self.bg_parent = bg_parent
        self.pill_bg_off = pill_bg_off
        self.pill_border_off = pill_border_off
        self.pill_bg_on = pill_bg_on
        self.pill_knob_on = knob_on
        self.pill_knob_off = knob_off
        self.configure(bg=bg_parent)
        self._bake_textures()
        self.draw()

    def _bake_textures(self):
        scale = 2
        w, h = 46, 24
        ws, hs = w * scale, h * scale

        # Track ON
        t_on = Image.new("RGBA", (ws, hs), (0, 0, 0, 0))
        d_on = ImageDraw.Draw(t_on)
        d_on.rounded_rectangle([1, 1, ws - 2, hs - 2], radius=hs / 2.0, fill=self.pill_bg_on)
        self._track_on_img = ImageTk.PhotoImage(t_on.resize((w, h), Image.Resampling.LANCZOS))

        # Track OFF
        t_off = Image.new("RGBA", (ws, hs), (0, 0, 0, 0))
        d_off = ImageDraw.Draw(t_off)
        d_off.rounded_rectangle([1, 1, ws - 2, hs - 2], radius=hs / 2.0, fill=self.pill_bg_off, outline=self.pill_border_off, width=scale)
        self._track_off_img = ImageTk.PhotoImage(t_off.resize((w, h), Image.Resampling.LANCZOS))

        # Knob ON
        ks = 18 * scale
        k_on = Image.new("RGBA", (ks, ks), (0, 0, 0, 0))
        dk_on = ImageDraw.Draw(k_on)
        dk_on.ellipse([1, 1, ks - 2, ks - 2], fill=self.pill_knob_on)
        self._knob_on_img = ImageTk.PhotoImage(k_on.resize((18, 18), Image.Resampling.LANCZOS))

        # Knob OFF
        k_off = Image.new("RGBA", (ks, ks), (0, 0, 0, 0))
        dk_off = ImageDraw.Draw(k_off)
        dk_off.ellipse([1, 1, ks - 2, ks - 2], fill=self.pill_knob_off)
        self._knob_off_img = ImageTk.PhotoImage(k_off.resize((18, 18), Image.Resampling.LANCZOS))

    def _on_click(self, event):
        self.is_on = not self.is_on
        self._target_knob_x = 25.0 if self.is_on else 3.0
        self._start_animation()
        if self.on_toggle:
            self.on_toggle(self.is_on)

    def _start_animation(self):
        if not self._animating:
            self._animating = True
            self._animate_step()

    def _animate_step(self):
        dx = self._target_knob_x - self._current_knob_x
        if abs(dx) <= 2.0:
            self._current_knob_x = self._target_knob_x
            self._animating = False
            self.draw()
        else:
            self._current_knob_x += dx * 0.45
            self.draw()
            self.after(16, self._animate_step)

    def draw(self):
        self.delete("all")
        track_img = self._track_on_img if self.is_on else self._track_off_img
        knob_img = self._knob_on_img if self.is_on else self._knob_off_img

        if track_img:
            self.create_image(0, 0, anchor="nw", image=track_img)
        if knob_img:
            self.create_image(int(round(self._current_knob_x)), 3, anchor="nw", image=knob_img)

        if self._is_focused:
            self.create_rectangle(1, 1, 44, 22, outline="#38bdf8", width=1.5)


class TelemetryWaveCanvas(tk.Canvas):
    """Silky-smooth, tear-free 30fps in-place coords animated telemetry wave."""

    def __init__(self, parent, width=300, height=52, **kwargs):
        super().__init__(parent, width=width, height=height, highlightthickness=0, **kwargs)
        self.w = width
        self.h = height
        self.phase = 0.0
        self.wave_color = "#ffffff"
        self.bg_color = "#15151a"
        self._after_id = None
        self.line_id = self.create_line([0, height / 2.0, width, height / 2.0], fill=self.wave_color, width=2, smooth=True)
        self.bind("<Destroy>", self._on_destroy)
        self._animate()

    def _on_destroy(self, event=None):
        if self._after_id:
            try:
                self.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None

    def set_theme(self, bg: str, wave_color: str):
        self.bg_color = bg
        self.wave_color = wave_color
        self.configure(bg=bg)
        self.itemconfig(self.line_id, fill=wave_color)

    def _animate(self):
        try:
            if not self.winfo_exists():
                return
            self.phase += 0.065
            mid_y = int(round(self.h / 2.0))
            amp1 = 10.0
            amp2 = 4.5

            pts = []
            for x in range(6, self.w - 6, 4):
                y = mid_y + amp1 * math.sin((x * 0.036) + self.phase) + amp2 * math.cos((x * 0.082) - self.phase * 0.4)
                pts.extend([x, y])

            if len(pts) >= 4:
                self.coords(self.line_id, *pts)

            self._after_id = self.after(33, self._animate)  # Smooth 30 FPS tear-free
        except Exception:
            return


class BentoSparklineCanvas(tk.Canvas):
    """Dynamic multi-segment bar sparkline for Bento-Box Studio hero cards."""

    def __init__(self, parent, width=380, height=52, bar_count=20, **kwargs):
        super().__init__(parent, width=width, height=height, highlightthickness=0, bd=0, **kwargs)
        self.w = width
        self.h = height
        self.bar_count = bar_count
        self.values = [0.0] * self.bar_count
        self.bg_color = "#15151a"
        self.bar_color = "#27272e"
        self.bar_mid = "#71717a"
        self.bar_highlight = "#ffffff"
        self.bind("<Configure>", self._on_resize)
        self.draw()

    def _on_resize(self, event):
        if event.width > 20 and event.height > 10:
            self.w = event.width
            self.h = event.height
            self.draw()

    def set_theme(self, bg: str, bar_color: str, bar_highlight: str, bar_mid: Optional[str] = None):
        self.bg_color = bg
        self.bar_color = bar_color
        self.bar_highlight = bar_highlight
        self.bar_mid = bar_mid if bar_mid is not None else bar_color
        self.configure(bg=bg)
        self.draw()

    def update_history(self, new_val: float):
        """Append normalized 0.0-1.0 value and redraw sparkline."""
        clamped = max(0.12, min(1.0, float(new_val)))
        self.values.append(clamped)
        if len(self.values) > self.bar_count:
            self.values.pop(0)
        self.draw()

    def draw(self):
        self.delete("all")
        n = len(self.values)
        if n == 0 or all(v == 0.0 for v in self.values):
            # Draw neutral baseline and empty state text
            y_mid = self.h // 2
            self.create_line(8, y_mid, max(10, self.w - 8), y_mid, fill=self.bar_color, dash=(4, 4), width=1)
            self.create_text(self.w // 2, y_mid, text="No telemetry yet — run scan to profile", fill=self.bar_mid, font=("Segoe UI", 8))
            return

        spacing = 4
        total_spacing = spacing * (n - 1)
        avail_w = max(10, self.w - 16 - total_spacing)
        bar_w = max(3.0, avail_w / float(n))

        x_start = 8.0
        for i, val in enumerate(self.values):
            x1 = int(round(x_start + i * (bar_w + spacing)))
            x2 = int(round(x1 + bar_w))
            bar_h = max(4.0, (self.h - 12) * val)
            y1 = int(round(self.h - 6 - bar_h))
            y2 = int(round(self.h - 6))

            if i >= n - 2:
                color = self.bar_highlight
            elif i >= n - 5:
                color = self.bar_mid
            else:
                color = self.bar_color

            self.create_rectangle(x1, y1, x2, y2, fill=color, outline="", width=0)


class BubbleCapsuleStrip(tk.Canvas):
    """Floating bubble capsule control strip matching the 'ROOM LAMP' / 'ROOM OUTLET' design in 100Days."""

    def __init__(self, parent, icon: str, title: str, desc: str, initial: bool = True, on_toggle: Optional[Callable[[bool], None]] = None, height: int = 54, **kwargs):
        super().__init__(parent, height=height, highlightthickness=0, cursor="hand2", **kwargs)
        self.w = 380
        self.h = height
        self.icon = icon
        self.title = title
        self.desc = desc
        self.is_on = initial
        self.on_toggle = on_toggle

        self.bg_parent = "#15151a"
        self.capsule_bg = "#121217"
        self.capsule_border = "#252532"
        self.text_color = "#ffffff"
        self.dim_color = "#a1a1aa"

        self.pill_bg_off = "#202026"
        self.pill_border_off = "#343440"
        self.pill_bg_on = "#ffffff"
        self.pill_knob_on = "#08080a"
        self.pill_knob_off = "#8e8e98"

        self.track_w = 46
        self.track_h = 24
        self.track_x = self.w - self.track_w - 18
        self.track_y = (self.h - self.track_h) / 2.0

        self._knob_min_x = self.track_x + 3.0
        self._knob_max_x = self.track_x + 25.0
        self._current_knob_x = self._knob_max_x if initial else self._knob_min_x
        self._target_knob_x = self._knob_max_x if initial else self._knob_min_x
        self._animating = False

        self._bg_img: Optional[ImageTk.PhotoImage] = None
        self._track_on_img: Optional[ImageTk.PhotoImage] = None
        self._track_off_img: Optional[ImageTk.PhotoImage] = None
        self._knob_on_img: Optional[ImageTk.PhotoImage] = None
        self._knob_off_img: Optional[ImageTk.PhotoImage] = None

        self.bind("<Configure>", self._on_configure)
        self.bind("<Button-1>", self._on_click)
        self._bake_all()
        self.draw()

    def _on_configure(self, e):
        if e.width > 60 and e.width != self.w:
            self.w = e.width
            self.track_x = self.w - self.track_w - 18
            self._knob_min_x = self.track_x + 3.0
            self._knob_max_x = self.track_x + 25.0
            self._current_knob_x = self._knob_max_x if self.is_on else self._knob_min_x
            self._target_knob_x = self._knob_max_x if self.is_on else self._knob_min_x
            self._bake_bg()
            self.draw()

    def set_theme(self, bg_parent: str, capsule_bg: str, capsule_border: str, text_color: str, dim_color: str, pill_bg_off: str, pill_border_off: str, pill_bg_on: str, knob_on: str, knob_off: str):
        self.bg_parent = bg_parent
        self.capsule_bg = capsule_bg
        self.capsule_border = capsule_border
        self.text_color = text_color
        self.dim_color = dim_color
        self.pill_bg_off = pill_bg_off
        self.pill_border_off = pill_border_off
        self.pill_bg_on = pill_bg_on
        self.pill_knob_on = knob_on
        self.pill_knob_off = knob_off
        self.configure(bg=bg_parent)
        self._bake_all()
        self.draw()

    def _bake_bg(self):
        scale = 2
        ws = max(10, self.w * scale)
        hs = self.h * scale
        rad = hs / 2.0
        bg_im = Image.new("RGBA", (ws, hs), (0, 0, 0, 0))
        d_bg = ImageDraw.Draw(bg_im)
        d_bg.rounded_rectangle([1, 1, ws - 2, hs - 2], radius=rad, fill=self.capsule_bg, outline=self.capsule_border, width=scale)
        self._bg_img = ImageTk.PhotoImage(bg_im.resize((self.w, self.h), Image.Resampling.LANCZOS))

    def _bake_all(self):
        self._bake_bg()
        scale = 2
        t_ws = self.track_w * scale
        t_hs = self.track_h * scale

        t_on = Image.new("RGBA", (t_ws, t_hs), (0, 0, 0, 0))
        d_on = ImageDraw.Draw(t_on)
        d_on.rounded_rectangle([1, 1, t_ws - 2, t_hs - 2], radius=t_hs / 2.0, fill=self.pill_bg_on)
        self._track_on_img = ImageTk.PhotoImage(t_on.resize((self.track_w, self.track_h), Image.Resampling.LANCZOS))

        t_off = Image.new("RGBA", (t_ws, t_hs), (0, 0, 0, 0))
        d_off = ImageDraw.Draw(t_off)
        d_off.rounded_rectangle([1, 1, t_ws - 2, t_hs - 2], radius=t_hs / 2.0, fill=self.pill_bg_off, outline=self.pill_border_off, width=scale)
        self._track_off_img = ImageTk.PhotoImage(t_off.resize((self.track_w, self.track_h), Image.Resampling.LANCZOS))

        ks = 18 * scale
        k_on = Image.new("RGBA", (ks, ks), (0, 0, 0, 0))
        dk_on = ImageDraw.Draw(k_on)
        dk_on.ellipse([1, 1, ks - 2, ks - 2], fill=self.pill_knob_on)
        self._knob_on_img = ImageTk.PhotoImage(k_on.resize((18, 18), Image.Resampling.LANCZOS))

        k_off = Image.new("RGBA", (ks, ks), (0, 0, 0, 0))
        dk_off = ImageDraw.Draw(k_off)
        dk_off.ellipse([1, 1, ks - 2, ks - 2], fill=self.pill_knob_off)
        self._knob_off_img = ImageTk.PhotoImage(k_off.resize((18, 18), Image.Resampling.LANCZOS))

    def _on_click(self, event):
        self.is_on = not self.is_on
        self._target_knob_x = self._knob_max_x if self.is_on else self._knob_min_x
        self._start_animation()
        if self.on_toggle:
            self.on_toggle(self.is_on)

    def _start_animation(self):
        if not self._animating:
            self._animating = True
            self._animate_step()

    def _animate_step(self):
        dx = self._target_knob_x - self._current_knob_x
        if abs(dx) <= 1.5:
            self._current_knob_x = self._target_knob_x
            self._animating = False
            self.draw()
        else:
            self._current_knob_x += dx * 0.45
            self.draw()
            self.after(16, self._animate_step)

    def draw(self):
        self.delete("all")
        if self._bg_img:
            self.create_image(0, 0, anchor="nw", image=self._bg_img)

        mid_y = int(round(self.h / 2.0))
        self.create_text(28, mid_y, text=self.icon, font=("Segoe UI Emoji", 13), anchor="center")

        status_text = "ACTIVE" if self.is_on else "STANDBY"
        self.create_text(54, mid_y - 9, text=self.title.upper(), fill=self.text_color, font=("Segoe UI", 9, "bold"), anchor="w")
        self.create_text(54, mid_y + 9, text=f"{status_text} • {self.desc}", fill=self.dim_color, font=("Segoe UI", 8), anchor="w")

        track_img = self._track_on_img if self.is_on else self._track_off_img
        knob_img = self._knob_on_img if self.is_on else self._knob_off_img
        if track_img:
            self.create_image(int(round(self.track_x)), int(round(self.track_y)), anchor="nw", image=track_img)
        if knob_img:
            self.create_image(int(round(self._current_knob_x)), int(round(self.track_y + 3)), anchor="nw", image=knob_img)


def resolve_os_tool_command(tool_cmd: Union[str, Sequence[str], Sequence[Sequence[str]]]) -> List[str]:
    """Resolve an OS diagnostic tool command or candidate fallback list using safe direct arguments."""
    import shlex
    if isinstance(tool_cmd, str):
        return shlex.split(tool_cmd, posix=(sys.platform != "win32"))
    items = list(tool_cmd)
    if not items:
        return []
    if isinstance(items[0], (list, tuple)):
        candidates = [list(c) for c in items if c]
        for cand in candidates:
            if shutil.which(cand[0]):
                return cand
        return candidates[0] if candidates else []
    return [str(x) for x in items]


def _hide_standalone_console_if_double_clicked() -> None:
    """Hide the auto-created console window on Windows when launched directly from Explorer."""
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        return
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        user32 = ctypes.windll.user32
        pids = (ctypes.c_uint * 2)()
        count = kernel32.GetConsoleProcessList(pids, 2)
        # count == 1 means this executable spawned its own dedicated console window (Explorer double-click)
        if count == 1:
            hwnd = kernel32.GetConsoleWindow()
            if hwnd:
                user32.ShowWindow(hwnd, 0)  # SW_HIDE
    except Exception:
        pass


def enable_high_dpi_awareness() -> None:
    """Enable Per-Monitor v2 or System DPI awareness on Windows systems for razor-sharp rendering."""
    if sys.platform == "win32":
        try:
            import ctypes
            # Per-Monitor V2 (Windows 10 Creators Update 1703+)
            ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        except Exception:
            try:
                # Per-Monitor V1 (Windows 8.1 / 10)
                ctypes.windll.shcore.SetProcessDpiAwareness(2)
            except Exception:
                try:
                    # System DPI Aware (Windows 8.1)
                    ctypes.windll.shcore.SetProcessDpiAwareness(1)
                except Exception:
                    try:
                        # Windows Vista / 7
                        ctypes.windll.user32.SetProcessDPIAware()
                    except Exception:
                        pass


class HardwareGauntletGUI:
    """Orchestrates modern desktop application with 100Days design aesthetic."""

    def __init__(self):
        self.engine = HardwareScannerEngine()
        self.stress_engine = StressTestEngine()
        self.html_reporter = HTMLReporter()
        self.json_reporter = JSONReporter()
        self.csv_reporter = CSVReporter()
        self.bundle_reporter = DiagnosticBundleReporter()
        self.current_report = None
        theme_val = get_setting("theme", "dark")
        self.current_theme = theme_val if theme_val in THEMES else "dark"
        self.anonymize_export = bool(get_setting("anonymize_export", False))
        self._is_scanning = False

    def is_cleanup_blocked(self, action_name: str = "Cleanup") -> Tuple[bool, str]:
        """Return (True, reason) when Master Kill Switch or governance error blocks cleanup."""
        try:
            from hwscan.core.governance import is_kill_switch_active
            if is_kill_switch_active():
                return (
                    True,
                    f"{action_name} is blocked because the Master Kill Switch is ACTIVE.\n\n"
                    "Click 'RESUME ALL' (or run --resume-controls) before executing cleanup actions.",
                )
        except Exception as ex:
            return True, f"{action_name} is blocked due to governance check error: {ex}"
        return False, ""

    def run(self, prefer_engine: str = "auto") -> None:
        """Launch the native desktop application window with single-instance lock."""
        if not acquire_single_instance_lock(WINDOW_TITLE):
            print("[*] Another instance of Hardware Gauntlet is already running. Focus transferred to active window.")
            return

        self._run_tkinter()

    def _run_tkinter(self) -> None:
        """Render native Tkinter GUI with duotone design, radial dials, and pill buttons."""
        enable_high_dpi_awareness()
        root = tk.Tk()
        root.title(WINDOW_TITLE)

        # Calibrate Tk font scaling to native Windows monitor DPI for razor-sharp rendering
        if sys.platform == "win32":
            try:
                import ctypes
                hdc = ctypes.windll.user32.GetDC(0)
                dpi = ctypes.windll.gdi32.GetDeviceCaps(hdc, 88)  # LOGPIXELSX = 88
                ctypes.windll.user32.ReleaseDC(0, hdc)
                if dpi and dpi > 0:
                    root.tk.call('tk', 'scaling', float(dpi) / 72.0)
            except Exception:
                pass

        saved_geom = get_setting("window_geometry", "1180x820")
        if not isinstance(saved_geom, str) or "x" not in saved_geom:
            saved_geom = "1180x820"
        try:
            root.geometry(saved_geom)
        except Exception:
            root.geometry("1180x820")

        root.minsize(980, 700)
        root.update_idletasks()

        ico_path = get_asset_file_path("app.ico")
        if sys.platform == "win32" and os.path.exists(ico_path):
            try:
                root.iconbitmap(ico_path)
            except Exception:
                pass

        png_path = get_asset_file_path("app.png")
        if os.path.exists(png_path):
            try:
                app_png_icon = tk.PhotoImage(file=png_path)
                root.iconphoto(True, app_png_icon)
            except Exception:
                pass

        themed_widgets: Dict[str, List[Any]] = {
            "root_bg": [root],
            "surface": [],
            "cards": [],
            "card_alts": [],
            "borders": [],
            "text_primary": [],
            "text_dim": [],
            "text_muted": [],
            "pill_buttons": [],
            "consoles": [],
            "treeviews": [],
            "dials": [],
            "waves": [],
            "sparklines": [],
            "pill_toggles": [],
            "capsule_strips": []
        }

        style = ttk.Style()
        style.theme_use("clam")

        # -------------------------------------------------------------
        # Header Toolbar (Clean Monochrome + Pill Buttons)
        # -------------------------------------------------------------
        header = tk.Frame(root, padx=24, pady=16, highlightthickness=1)
        header.pack(fill=tk.X, side=tk.TOP)
        themed_widgets["surface"].append(header)
        themed_widgets["borders"].append(header)

        title_box = tk.Frame(header)
        title_box.pack(side=tk.LEFT)
        themed_widgets["surface"].append(title_box)

        lbl_logo = tk.Label(title_box)
        lbl_logo.pack(side=tk.LEFT, padx=(0, 14))
        themed_widgets["surface"].append(lbl_logo)

        title_text_box = tk.Frame(title_box)
        title_text_box.pack(side=tk.LEFT)
        themed_widgets["surface"].append(title_text_box)

        title_row = tk.Frame(title_text_box)
        title_row.pack(anchor="w")
        themed_widgets["surface"].append(title_row)

        lbl_main_title = tk.Label(title_row, text="YOUR SYSTEM — HARDWARE GAUNTLET", font=("Segoe UI", 13, "bold"))
        lbl_main_title.pack(side=tk.LEFT)
        themed_widgets["surface"].append(lbl_main_title)
        themed_widgets["text_primary"].append(lbl_main_title)

        lbl_tag = tk.Label(title_row, text=_t("app.tag", default=f"v{__version__} • Pure Local", version=__version__), font=("Segoe UI", 8, "bold"), padx=6, pady=1)
        lbl_tag.pack(side=tk.LEFT, padx=(10, 0))
        themed_widgets["card_alts"].append(lbl_tag)
        themed_widgets["text_dim"].append(lbl_tag)

        lbl_subtitle = tk.Label(title_text_box, text="System Standby — Click '▶ RUN FULL SCAN' to audit hardware parameters.", font=("Segoe UI", 9))
        lbl_subtitle.pack(anchor="w", pady=(2, 0))
        themed_widgets["surface"].append(lbl_subtitle)
        themed_widgets["text_dim"].append(lbl_subtitle)

        # Header Action Pill Buttons
        btn_frame = tk.Frame(header)
        btn_frame.pack(side=tk.RIGHT)
        themed_widgets["surface"].append(btn_frame)

        def do_scan():
            if self._is_scanning:
                return
            self._is_scanning = True
            btn_scan.set_state(tk.DISABLED)
            btn_scan.set_text("⏳ SCANNING...")
            btn_overview_scan.set_state(tk.DISABLED)
            btn_overview_scan.set_text("⏳ SCANNING...")
            dial_health.update_value("...", 35.0, "AUDITING")
            lbl_subtitle.config(text="Auditing processor architecture, DIMM memory modules, GPU, storage arrays, and UEFI security...")
            threading.Thread(target=run_background_scan, daemon=True).start()

        def toggle_anonymize():
            self.anonymize_export = not self.anonymize_export
            set_setting("anonymize_export", self.anonymize_export)
            anon_text = "🔒 ANON: ON" if self.anonymize_export else "🔓 ANON: OFF"
            btn_anon.set_text(anon_text)

        def do_export_html():
            if not self.current_report:
                messagebox.showinfo("Scan Required", "Please run a hardware scan first before exporting an HTML report.")
                return
            default_name = f"hardware-report-{'anonymized' if self.anonymize_export else self.current_report.system.hostname}.html"
            f = filedialog.asksaveasfilename(
                defaultextension=".html",
                filetypes=[("HTML Diagnostic Report", "*.html")],
                initialfile=default_name
            )
            if f:
                self.html_reporter.write_file(self.current_report, f, anonymize=self.anonymize_export)
                status_msg = " (Sanitized & Anonymized)" if self.anonymize_export else ""
                if messagebox.askyesno("Report Saved", f"Offline HTML report{status_msg} saved successfully to:\n{f}\n\nWould you like to open it now?"):
                    webbrowser.open(f)

        def do_export_json():
            if not self.current_report:
                messagebox.showinfo("Scan Required", "Please run a hardware scan first before exporting JSON data.")
                return
            default_name = f"hardware-report-{'anonymized' if self.anonymize_export else self.current_report.system.hostname}.json"
            f = filedialog.asksaveasfilename(
                defaultextension=".json",
                filetypes=[("JSON Hardware Data", "*.json")],
                initialfile=default_name
            )
            if f:
                self.json_reporter.write_file(self.current_report, f, anonymize=self.anonymize_export)
                status_msg = " (Sanitized & Anonymized)" if self.anonymize_export else ""
                messagebox.showinfo("JSON Saved", f"Machine-readable JSON report{status_msg} saved to:\n{f}")

        def do_export_csv():
            if not self.current_report:
                messagebox.showinfo("Scan Required", "Please run a hardware scan first before exporting CSV data.")
                return
            default_name = f"hardware-report-{'anonymized' if self.anonymize_export else self.current_report.system.hostname}.csv"
            f = filedialog.asksaveasfilename(
                defaultextension=".csv",
                filetypes=[("CSV Diagnostic Report", "*.csv")],
                initialfile=default_name
            )
            if f:
                self.csv_reporter.write_file(self.current_report, f, anonymize=self.anonymize_export)
                status_msg = " (Sanitized & Anonymized)" if self.anonymize_export else ""
                messagebox.showinfo("CSV Saved", f"Tabular CSV report{status_msg} saved to:\n{f}")

        def do_export_bundle():
            if not self.current_report:
                messagebox.showinfo("Scan Required", "Please run a hardware scan first before exporting a diagnostic bundle.")
                return
            default_name = f"hardware-bundle-{'anonymized' if self.anonymize_export else self.current_report.system.hostname}.zip"
            f = filedialog.asksaveasfilename(
                defaultextension=".zip",
                filetypes=[("Diagnostic Bundle ZIP", "*.zip")],
                initialfile=default_name
            )
            if f:
                out_zip = self.bundle_reporter.create_bundle(self.current_report, f, anonymize=self.anonymize_export)
                status_msg = " (Sanitized & Anonymized)" if self.anonymize_export else ""
                messagebox.showinfo("Bundle Exported", f"Diagnostic bundle{status_msg} generated successfully to:\n{out_zip}\n\nContains JSON, HTML, CSV, TXT summary, and environment metadata.")

        def toggle_theme():
            self.current_theme = "light" if self.current_theme == "dark" else "dark"
            set_setting("theme", self.current_theme)
            apply_current_theme()

        def launch_os_tool(tool_cmd):
            try:
                args = resolve_os_tool_command(tool_cmd)
                if not args:
                    raise ValueError("No valid executable command specified.")
                subprocess.Popen(args, shell=False)
            except Exception as err:
                messagebox.showerror("Tool Error", f"Unable to launch {tool_cmd}:\n{err}")

        # Pill Buttons in Header
        btn_scan = PillButton(btn_frame, text="▶ RUN SCAN", command=do_scan, width=116, height=32, is_primary=True)
        btn_scan.pack(side=tk.LEFT, padx=3)
        themed_widgets["pill_buttons"].append(btn_scan)

        btn_theme = PillButton(btn_frame, text="☀️ LIGHT", command=toggle_theme, width=102, height=32, is_primary=False)
        btn_theme.pack(side=tk.LEFT, padx=3)
        themed_widgets["pill_buttons"].append(btn_theme)

        anon_init_text = "🔒 ANON: ON" if self.anonymize_export else "🔓 ANON: OFF"
        btn_anon = PillButton(btn_frame, text=anon_init_text, command=toggle_anonymize, width=102, height=32, is_primary=False)
        btn_anon.pack(side=tk.LEFT, padx=3)
        themed_widgets["pill_buttons"].append(btn_anon)

        from hwscan.core.governance import (
            get_controls_file_path,
            initialize_controls_file_if_missing,
            is_feature_allowed,
            is_kill_switch_active,
            resume_from_kill_switch,
            save_control_setting,
            trigger_kill_switch,
        )

        gov_ui_refs: Dict[str, Any] = {}

        def _sync_kill_switch_ui(active: bool) -> None:
            btn_text = "⚡ RESUME ALL" if active else "🛑 KILL SWITCH"
            btn_kill.set_text(btn_text)
            card_btn = gov_ui_refs.get("card_btn")
            if card_btn is not None:
                card_btn.set_text(btn_text)
            gov_lbl = gov_ui_refs.get("status_lbl")
            if gov_lbl is not None:
                gov_lbl.config(
                    text=f"Configuration: {get_controls_file_path()} | Master Kill: {'ACTIVE' if active else 'INACTIVE'}"
                )

        def toggle_gui_kill_switch():
            if is_kill_switch_active():
                success, msg = resume_from_kill_switch(source="manual_gui")
                active_now = is_kill_switch_active()
                _sync_kill_switch_ui(active_now)
                if not success:
                    lbl_subtitle.config(text=f"Failed to resume controls: {msg}")
                    messagebox.showerror("Governance Save Error", f"Could not persist kill-switch resume:\n\n{msg}")
                    return
                lbl_subtitle.config(text="Master kill switch CLEARED. Normal policies restored.")
            else:
                success, msg = trigger_kill_switch(source="manual_gui")
                active_now = is_kill_switch_active()
                _sync_kill_switch_ui(active_now)
                if not success:
                    lbl_subtitle.config(text=f"Kill switch halted local tasks, but save failed: {msg}")
                    messagebox.showerror("Governance Save Error", f"In-memory tasks halted, but could not persist kill switch:\n\n{msg}")
                    return
                lbl_subtitle.config(text="🛑 MASTER KILL SWITCH ACTIVATED. All background workers & tasks halted.")

        btn_kill = PillButton(
            btn_frame,
            text="⚡ RESUME ALL" if is_kill_switch_active() else "🛑 KILL SWITCH",
            command=toggle_gui_kill_switch,
            width=116,
            height=32,
            is_primary=False
        )
        btn_kill.pack(side=tk.LEFT, padx=3)
        themed_widgets["pill_buttons"].append(btn_kill)

        btn_html = PillButton(btn_frame, text="📄 HTML", command=do_export_html, width=82, height=32, is_primary=False)
        btn_html.pack(side=tk.LEFT, padx=3)
        themed_widgets["pill_buttons"].append(btn_html)

        btn_json = PillButton(btn_frame, text="💾 JSON", command=do_export_json, width=78, height=32, is_primary=False)
        btn_json.pack(side=tk.LEFT, padx=3)
        themed_widgets["pill_buttons"].append(btn_json)

        btn_csv = PillButton(btn_frame, text="📊 CSV", command=do_export_csv, width=78, height=32, is_primary=False)
        btn_csv.pack(side=tk.LEFT, padx=3)
        themed_widgets["pill_buttons"].append(btn_csv)

        btn_bundle = PillButton(btn_frame, text="📦 BUNDLE", command=do_export_bundle, width=88, height=32, is_primary=False)
        btn_bundle.pack(side=tk.LEFT, padx=3)
        themed_widgets["pill_buttons"].append(btn_bundle)

        # -------------------------------------------------------------
        # Bubble Capsule Tab Navigation (Pure 100Days Pill Bar)
        # -------------------------------------------------------------
        tab_bar = tk.Frame(root, padx=24, pady=8)
        tab_bar.pack(fill=tk.X, side=tk.TOP, pady=(10, 0))
        themed_widgets["root_bg"].append(tab_bar)

        pages_container = tk.Frame(root, padx=24, pady=8)
        pages_container.pack(fill=tk.BOTH, expand=True, pady=(0, 16))
        themed_widgets["root_bg"].append(pages_container)

        tab_definitions = [
            ("■ OVERVIEW", 108),
            ("🔥 STRESS TEST", 120),
            ("⚙ CPU & BOARD", 126),
            ("💾 MEMORY", 104),
            ("🎮 GRAPHICS", 108),
            ("💽 STORAGE", 106),
            ("🔒 SECURITY", 104),
            ("🛠 UTILITIES", 108),
        ]

        tab_names = ["overview", "stress", "cpu", "memory", "gpu", "storage", "security", "utilities"]
        tab_pages: List[tk.Frame] = []
        tab_pills: List[PillButton] = []
        active_tab_idx = [0]

        def switch_tab(target_idx: int):
            if not (0 <= target_idx < len(tab_pages)):
                target_idx = 0
            active_tab_idx[0] = target_idx
            tab_val = tab_names[target_idx] if target_idx < len(tab_names) else target_idx
            set_setting("active_tab", tab_val)
            for i, page in enumerate(tab_pages):
                if i == target_idx:
                    page.pack(fill=tk.BOTH, expand=True)
                else:
                    page.pack_forget()

            th = THEMES[self.current_theme]
            for i, pill in enumerate(tab_pills):
                pill.is_primary = (i == target_idx)
                pill.set_theme(
                    bg_parent=th["bg"],
                    fill_primary=th["accent"],
                    text_primary=th["accent_text"],
                    fill_secondary=th["btn_bg"],
                    text_secondary=th["btn_fg"],
                    border_color=th["btn_border"]
                )

        self._root = root
        self._switch_tab = switch_tab

        for idx, (title, width) in enumerate(tab_definitions):
            page_frame = tk.Frame(pages_container)
            tab_pages.append(page_frame)
            themed_widgets["root_bg"].append(page_frame)

            pill = PillButton(tab_bar, text=title, command=lambda i=idx: switch_tab(i), width=width, height=32, is_primary=(idx == 0))
            pill.pack(side=tk.LEFT, padx=3)
            tab_pills.append(pill)
            themed_widgets["pill_buttons"].append(pill)

        tab_overview = tab_pages[0]
        tab_stress = tab_pages[1]
        tab_cpu = tab_pages[2]
        tab_mem = tab_pages[3]
        tab_gpu = tab_pages[4]
        tab_storage = tab_pages[5]
        tab_security = tab_pages[6]
        tab_tools = tab_pages[7]

        # Restore saved active tab or default to overview
        saved_tab_raw = get_setting("active_tab", "overview")
        target_restore = 0
        if isinstance(saved_tab_raw, str):
            raw_clean = saved_tab_raw.strip().lower()
            if raw_clean in tab_names:
                target_restore = tab_names.index(raw_clean)
        elif isinstance(saved_tab_raw, int) and 0 <= saved_tab_raw < len(tab_pages):
            target_restore = saved_tab_raw

        switch_tab(target_restore)

        # -------------------------------------------------------------
        # Tab 1: Concept 3 — Bento-Box Modular Studio Architecture
        # -------------------------------------------------------------
        bento_container = tk.Frame(tab_overview)
        bento_container.pack(fill=tk.X, pady=(0, 14))
        themed_widgets["root_bg"].append(bento_container)

        # -------------------------------------------------------------
        # BENTO BLOCK 1: Hero 2x2 Thermal & Clock Dynamics Card (Left)
        # -------------------------------------------------------------
        bento_hero = tk.Frame(bento_container, width=440, padx=22, pady=16, highlightthickness=1)
        bento_hero.pack(side=tk.LEFT, fill=tk.BOTH, expand=False, padx=(0, 14))
        themed_widgets["cards"].append(bento_hero)
        themed_widgets["borders"].append(bento_hero)

        hero_top_bar = tk.Frame(bento_hero)
        hero_top_bar.pack(fill=tk.X)
        themed_widgets["cards"].append(hero_top_bar)

        lbl_hero_tag = tk.Label(hero_top_bar, text="THERMAL & CLOCK DYNAMICS", font=("Segoe UI", 9, "bold"))
        lbl_hero_tag.pack(side=tk.LEFT)
        themed_widgets["cards"].append(lbl_hero_tag)
        themed_widgets["text_primary"].append(lbl_hero_tag)

        lbl_hero_badge = tk.Label(hero_top_bar, text="STANDBY", font=("Segoe UI", 8, "bold"), fg="#94a3b8", bg="#15151a")
        lbl_hero_badge.pack(side=tk.RIGHT)
        themed_widgets["cards"].append(lbl_hero_badge)

        # Hero Middle Row: Dial + Numeric Readout
        hero_mid_row = tk.Frame(bento_hero)
        hero_mid_row.pack(fill=tk.X, pady=(4, 6))
        themed_widgets["cards"].append(hero_mid_row)

        dial_health = RadialDialWidget(hero_mid_row, size=116, title="INTEGRITY", value_str="--", sub_str="READY", percent=0.0)
        dial_health.pack(side=tk.LEFT, padx=(0, 14))
        themed_widgets["dials"].append((dial_health, "cards"))

        hero_text_col = tk.Frame(hero_mid_row)
        hero_text_col.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        themed_widgets["cards"].append(hero_text_col)

        hero_val_row = tk.Frame(hero_text_col)
        hero_val_row.pack(anchor="w", pady=(0, 2))
        themed_widgets["cards"].append(hero_val_row)

        lbl_hero_temp = tk.Label(hero_val_row, text="--", font=("Segoe UI", 30, "bold"))
        lbl_hero_temp.pack(side=tk.LEFT)
        themed_widgets["cards"].append(lbl_hero_temp)
        themed_widgets["text_primary"].append(lbl_hero_temp)

        lbl_hero_unit = tk.Label(hero_val_row, text="°C", font=("Segoe UI", 16, "bold"))
        lbl_hero_unit.pack(side=tk.LEFT, padx=(2, 0), pady=(8, 0))
        themed_widgets["cards"].append(lbl_hero_unit)
        themed_widgets["text_dim"].append(lbl_hero_unit)

        lbl_hero_clock = tk.Label(hero_text_col, text="CPU Package Temp • Run Scan to Profile", font=("Segoe UI", 8))
        lbl_hero_clock.pack(anchor="w", pady=(0, 4))
        themed_widgets["cards"].append(lbl_hero_clock)
        themed_widgets["text_dim"].append(lbl_hero_clock)

        # Interactive Multi-Bar Sparkline History
        bento_sparkline = BentoSparklineCanvas(bento_hero, width=380, height=52)
        bento_sparkline.pack(fill=tk.X, pady=(4, 10))
        themed_widgets["sparklines"].append((bento_sparkline, "cards"))

        # Action row inside Hero Block
        hero_btn_row = tk.Frame(bento_hero)
        hero_btn_row.pack(fill=tk.X, pady=(6, 8))
        themed_widgets["cards"].append(hero_btn_row)

        btn_overview_scan = PillButton(hero_btn_row, text="▶ RUN AUDIT", command=do_scan, width=120, height=30, is_primary=True)
        btn_overview_scan.pack(side=tk.LEFT, padx=(0, 6))
        themed_widgets["pill_buttons"].append(btn_overview_scan)

        btn_overview_export = PillButton(hero_btn_row, text="📄 REPORT", command=do_export_html, width=105, height=30, is_primary=False)
        btn_overview_export.pack(side=tk.LEFT, padx=(0, 6))
        themed_widgets["pill_buttons"].append(btn_overview_export)

        btn_overview_csv = PillButton(hero_btn_row, text="📊 CSV", command=do_export_csv, width=76, height=30, is_primary=False)
        btn_overview_csv.pack(side=tk.LEFT)
        themed_widgets["pill_buttons"].append(btn_overview_csv)

        # Footer Metrics Row inside Hero Block
        hero_footer = tk.Frame(bento_hero)
        hero_footer.pack(fill=tk.X, side=tk.BOTTOM, pady=(6, 0))
        themed_widgets["cards"].append(hero_footer)

        lbl_hero_tjmax = tk.Label(hero_footer, text="TjMax Delta: -- Headroom", font=("Segoe UI", 8, "bold"))
        lbl_hero_tjmax.pack(side=tk.LEFT)
        themed_widgets["cards"].append(lbl_hero_tjmax)
        themed_widgets["text_dim"].append(lbl_hero_tjmax)

        lbl_hero_fan = tk.Label(hero_footer, text="Fan: --", font=("Segoe UI", 8))
        lbl_hero_fan.pack(side=tk.RIGHT)
        themed_widgets["cards"].append(lbl_hero_fan)
        themed_widgets["text_dim"].append(lbl_hero_fan)

        # -------------------------------------------------------------
        # BENTO RIGHT COLUMN: 1x1 Tiles & Wide Action Banner
        # -------------------------------------------------------------
        bento_right = tk.Frame(bento_container)
        bento_right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        themed_widgets["root_bg"].append(bento_right)

        # Top Row of Right Column: 1x1 Memory Tile & 1x1 SSD Health Tile
        bento_top_tiles = tk.Frame(bento_right)
        bento_top_tiles.pack(fill=tk.X, pady=(0, 10))
        themed_widgets["root_bg"].append(bento_top_tiles)

        # Tile 1: Memory Allocation
        tile_mem = tk.Frame(bento_top_tiles, padx=16, pady=12, highlightthickness=1)
        tile_mem.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 6))
        themed_widgets["cards"].append(tile_mem)
        themed_widgets["borders"].append(tile_mem)

        lbl_tmem_hdr = tk.Label(tile_mem, text="MEMORY ALLOCATION", font=("Segoe UI", 8, "bold"))
        lbl_tmem_hdr.pack(anchor="w")
        themed_widgets["cards"].append(lbl_tmem_hdr)
        themed_widgets["text_dim"].append(lbl_tmem_hdr)

        lbl_tmem_val = tk.Label(tile_mem, text="-- / -- GB", font=("Segoe UI", 13, "bold"))
        lbl_tmem_val.pack(anchor="w", pady=(4, 2))
        themed_widgets["cards"].append(lbl_tmem_val)
        themed_widgets["text_primary"].append(lbl_tmem_val)

        # Horizontal capacity bar with crisp duotone styling
        mem_bar_bg = tk.Frame(tile_mem, height=7, highlightthickness=1)
        mem_bar_bg.pack(fill=tk.X, pady=(4, 9))
        themed_widgets["card_alts"].append(mem_bar_bg)
        themed_widgets["borders"].append(mem_bar_bg)

        mem_bar_fill = tk.Frame(mem_bar_bg, height=5, width=0)
        mem_bar_fill.place(x=0, y=0, relheight=1.0, relwidth=0.0)

        def do_trim_ram():
            blocked, block_reason = self.is_cleanup_blocked("RAM Working Set Trim")
            if blocked:
                messagebox.showwarning("Cleanup Blocked", block_reason)
                return
            btn_tmem_trim.set_state(tk.DISABLED)
            btn_tmem_trim.set_text("TRIMMING...")
            def worker():
                res = clean_ram()
                def done():
                    vm = psutil.virtual_memory()
                    lbl_tmem_val.config(text=f"{vm.used / (1024**3):.1f} / {vm.total / (1024**3):.1f} GB")
                    mem_bar_fill.place(x=0, y=0, relheight=1.0, relwidth=max(0.05, min(1.0, vm.percent / 100.0)))
                    btn_tmem_trim.set_state(tk.NORMAL)
                    if res.get("blocked"):
                        btn_tmem_trim.set_text("BLOCKED")
                        messagebox.showwarning("Cleanup Blocked", res.get("reason", "Master Kill Switch is active."))
                        root.after(2000, lambda: btn_tmem_trim.set_text("TRIM RAM"))
                        return
                    btn_tmem_trim.set_text("TRIMMED")
                    freed_amount = res.get("reclaimed_str") or res.get("freed_str") or "Working set trimmed"
                    messagebox.showinfo("RAM Trim Complete", f"Working set memory trimmed successfully!\n\nFreed: {freed_amount}\nActive Memory: {vm.percent}%")
                    root.after(2000, lambda: btn_tmem_trim.set_text("TRIM RAM"))
                root.after(0, done)
            threading.Thread(target=worker, daemon=True).start()

        def do_retrim_ssd():
            btn_tssd_trim.set_state(tk.DISABLED)
            btn_tssd_trim.set_text("TRIMMING...")
            def worker():
                res = optimize_ssd_trim()
                def done():
                    btn_tssd_trim.set_state(tk.NORMAL)
                    btn_tssd_trim.set_text("OPTIMIZED")
                    messagebox.showinfo("SSD ReTRIM Complete", f"Storage trim optimization finished!\n\n{res.get('message', 'TRIM issued.')}")
                    root.after(2000, lambda: btn_tssd_trim.set_text("ISSUE RETRIM"))
                root.after(0, done)
            threading.Thread(target=worker, daemon=True).start()

        def do_purge_deep():
            blocked, block_reason = self.is_cleanup_blocked("Deep Storage Purge")
            if blocked:
                messagebox.showwarning("Cleanup Blocked", block_reason)
                return
            confirm_msg = (
                "Execute Deep Storage Hygiene & OS Maintenance?\n\n"
                "Target Scope:\n"
                "  • Windows Component Store (WinSxS superseded packages & update cache)\n"
                "  • Driver Store (Superseded OEM INF catalog audit)\n"
                "  • System Storage Overhead (hiberfil.sys, error reports, shader caches)\n"
                "  • Developer Toolchain Caches (Pip, NPM, Cargo, Docker, Go, Gradle)\n"
                "  • User & System Temp Files (unlocked contents of %TEMP% and Temp)\n\n"
                "Safety Guarantees:\n"
                "  • Locked and in-use files are skipped automatically.\n"
                "  • No personal documents, registry entries, or active drivers are removed.\n"
                "  • Complies with active dry-run governance policy.\n\n"
                "Do you want to proceed?"
            )
            if not messagebox.askyesno("Confirm Deep Storage Purge", confirm_msg):
                return
            btn_purge_action.set_state(tk.DISABLED)
            btn_purge_action.set_text("PURGING...")
            def worker():
                res = run_deep_system_optimization()
                def done():
                    btn_purge_action.set_state(tk.NORMAL)
                    if res.get("blocked"):
                        btn_purge_action.set_text("BLOCKED")
                        messagebox.showwarning("Cleanup Blocked", res.get("reason", "Master Kill Switch is active."))
                        root.after(3000, lambda: btn_purge_action.set_text("PURGE STORAGE"))
                        return
                    reclaimed = res.get('total_freed_formatted', '0 B')
                    is_dry = res.get('dry_run', False)
                    if is_dry:
                        btn_purge_action.set_text("PREVIEWED")
                        messagebox.showinfo(
                            "Dry-Run Preview Complete",
                            f"Dry-run inspection finished (no files deleted per controls.json require_cleanup_dry_run=true).\n\n"
                            f"Preview Reclaimable: {reclaimed}\n\n"
                            f"To enable live file deletion, set 'require_cleanup_dry_run': false via EDIT CONTROLS.JSON in Utilities."
                        )
                    else:
                        btn_purge_action.set_text("✓ PURGED")
                        messagebox.showinfo("Deep Storage Cleaned", f"Deep OS component and toolchain maintenance complete!\n\nReclaimed: {reclaimed}")
                    try:
                        rem_res = clean_storage(dry_run=True)
                        rem_str = rem_res.get('freed_str', 'STORAGE')
                        root.after(3000, lambda: btn_purge_action.set_text(f"PURGE {rem_str}"))
                    except Exception:
                        root.after(3000, lambda: btn_purge_action.set_text("PURGE STORAGE"))
                root.after(0, done)
            threading.Thread(target=worker, daemon=True).start()

        btn_tmem_trim = PillButton(tile_mem, text="TRIM RAM", command=do_trim_ram, width=110, height=26, is_primary=False)
        btn_tmem_trim.pack(anchor="w")
        themed_widgets["pill_buttons"].append(btn_tmem_trim)

        # Tile 2: SSD Health & TRIM
        tile_ssd = tk.Frame(bento_top_tiles, padx=16, pady=12, highlightthickness=1)
        tile_ssd.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(6, 0))
        themed_widgets["cards"].append(tile_ssd)
        themed_widgets["borders"].append(tile_ssd)

        lbl_tssd_hdr = tk.Label(tile_ssd, text="SSD HEALTH & WEAR", font=("Segoe UI", 8, "bold"))
        lbl_tssd_hdr.pack(anchor="w")
        themed_widgets["cards"].append(lbl_tssd_hdr)
        themed_widgets["text_dim"].append(lbl_tssd_hdr)

        lbl_tssd_val = tk.Label(tile_ssd, text="-- (--% FREE)", font=("Segoe UI", 13, "bold"), fg="#94a3b8")
        lbl_tssd_val.pack(anchor="w", pady=(4, 2))
        themed_widgets["cards"].append(lbl_tssd_val)

        lbl_tssd_sub = tk.Label(tile_ssd, text="SLC Over-Provisioning Headroom", font=("Segoe UI", 8))
        lbl_tssd_sub.pack(anchor="w", pady=(0, 6))
        themed_widgets["cards"].append(lbl_tssd_sub)
        themed_widgets["text_dim"].append(lbl_tssd_sub)

        btn_tssd_trim = PillButton(tile_ssd, text="ISSUE RETRIM", command=do_retrim_ssd, width=120, height=26, is_primary=False)
        btn_tssd_trim.pack(anchor="w")
        themed_widgets["pill_buttons"].append(btn_tssd_trim)

        # Bottom Tile of Right Column: 2x1 Wide Action Banner
        tile_purge_banner = tk.Frame(bento_right, padx=18, pady=12, highlightthickness=1)
        tile_purge_banner.pack(fill=tk.BOTH, expand=True)
        themed_widgets["cards"].append(tile_purge_banner)
        themed_widgets["borders"].append(tile_purge_banner)

        purge_info_box = tk.Frame(tile_purge_banner)
        purge_info_box.pack(side=tk.LEFT, fill=tk.Y)
        themed_widgets["cards"].append(purge_info_box)

        lbl_purge_title = tk.Label(purge_info_box, text="OS DEEP STORAGE HYGIENE & TOOLCHAINS", font=("Segoe UI", 10, "bold"))
        lbl_purge_title.pack(anchor="w")
        themed_widgets["cards"].append(lbl_purge_title)
        themed_widgets["text_primary"].append(lbl_purge_title)

        lbl_purge_sub = tk.Label(purge_info_box, text="WinSxS component store, stale driver packages, and dev caches ready for purge", font=("Segoe UI", 8))
        lbl_purge_sub.pack(anchor="w", pady=(2, 0))
        themed_widgets["cards"].append(lbl_purge_sub)
        themed_widgets["text_dim"].append(lbl_purge_sub)

        # Dynamic telemetry wave spline bridging storage text and purge action
        banner_wave = TelemetryWaveCanvas(tile_purge_banner, width=160, height=36)
        banner_wave.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=14)
        themed_widgets["waves"].append(banner_wave)

        btn_purge_action = PillButton(
            tile_purge_banner,
            text="PURGE STORAGE",
            command=do_purge_deep,
            width=140,
            height=32,
            is_primary=True
        )
        btn_purge_action.pack(side=tk.RIGHT)
        themed_widgets["pill_buttons"].append(btn_purge_action)

        # Findings Box (Styled Bento Card matching dashboard containers)
        findings_card = tk.Frame(tab_overview, padx=18, pady=12, highlightthickness=1)
        findings_card.pack(fill=tk.BOTH, expand=True)
        themed_widgets["cards"].append(findings_card)
        themed_widgets["borders"].append(findings_card)

        findings_hdr_row = tk.Frame(findings_card)
        findings_hdr_row.pack(fill=tk.X, pady=(0, 8))
        themed_widgets["cards"].append(findings_hdr_row)

        lbl_findings_hdr = tk.Label(findings_hdr_row, text="HARDWARE AUDIT FINDINGS & ALERTS —", font=("Segoe UI", 9, "bold"))
        lbl_findings_hdr.pack(side=tk.LEFT)
        themed_widgets["cards"].append(lbl_findings_hdr)
        themed_widgets["text_primary"].append(lbl_findings_hdr)

        lbl_findings_badge = tk.Label(findings_hdr_row, text="● AWAITING SCAN", font=("Segoe UI", 8, "bold"), fg="#94a3b8", bg="#15151a")
        lbl_findings_badge.pack(side=tk.LEFT, padx=(10, 0))
        themed_widgets["cards"].append(lbl_findings_badge)

        lbl_findings_hint = tk.Label(findings_hdr_row, text="Double-click any entry to copy diagnostic trace", font=("Segoe UI", 8))
        lbl_findings_hint.pack(side=tk.RIGHT)
        themed_widgets["cards"].append(lbl_findings_hint)
        themed_widgets["text_muted"].append(lbl_findings_hint)

        def sort_treeview_column(tree, col, reverse):
            items = [(tree.set(k, col), k) for k in tree.get_children("")]
            if col == "level":
                sev_rank = {"CRITICAL": 3, "WARNING": 2, "ATTENTION": 1, "READY": 0, "STANDBY": 0, "HEALTHY": 0}
                items.sort(key=lambda t: (sev_rank.get(str(t[0]).upper(), -1), str(t[0])), reverse=reverse)
            else:
                def sort_key(t):
                    val = t[0]
                    try:
                        return (0, float(val))
                    except (ValueError, TypeError):
                        return (1, str(val).lower())
                items.sort(key=sort_key, reverse=reverse)

            for index, (_val, k) in enumerate(items):
                tree.move(k, "", index)
                tag = "even" if index % 2 == 0 else "odd"
                tree.item(k, tags=(tag,))

            tree.heading(col, command=lambda: sort_treeview_column(tree, col, not reverse))

        tree_warn = ttk.Treeview(findings_card, columns=("level", "category", "details"), show="headings", height=6)
        tree_warn.heading("level", text="Severity", command=lambda: sort_treeview_column(tree_warn, "level", False))
        tree_warn.heading("category", text="Category", command=lambda: sort_treeview_column(tree_warn, "category", False))
        tree_warn.heading("details", text="Observation & Recommendation", command=lambda: sort_treeview_column(tree_warn, "details", False))
        tree_warn.column("level", width=110, anchor="center")
        tree_warn.column("category", width=140)
        tree_warn.column("details", width=760)
        tree_warn.pack(fill=tk.BOTH, expand=True)
        themed_widgets["treeviews"].append(tree_warn)
        tree_warn.insert("", tk.END, values=("READY", "Scanner", "System audit ready. Click '▶ RUN FULL SCAN' in the toolbar to begin analysis."), tags=("even",))

        # -------------------------------------------------------------
        # Tab 2: 🔥 Stress Test with Dual Thermostat Dials & Pill Toggles
        # -------------------------------------------------------------
        stress_top = tk.Frame(tab_stress)
        stress_top.pack(fill=tk.X, pady=(0, 12))
        themed_widgets["root_bg"].append(stress_top)

        # Dial 1: Thermal Dial (matching exact 26°C thermostat from image)
        card_thermal_dial = tk.Frame(stress_top, width=240, padx=16, pady=14, highlightthickness=1)
        card_thermal_dial.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 10))
        themed_widgets["cards"].append(card_thermal_dial)
        themed_widgets["borders"].append(card_thermal_dial)

        lbl_td_title = tk.Label(card_thermal_dial, text="THERMAL DIAL —", font=("Segoe UI", 9, "bold"))
        lbl_td_title.pack(anchor="w")
        themed_widgets["cards"].append(lbl_td_title)
        themed_widgets["text_primary"].append(lbl_td_title)

        dial_thermal = RadialDialWidget(card_thermal_dial, size=160, title="TEMP", value_str="--", unit="°C", sub_str="IDLE", percent=0.0)
        dial_thermal.pack(pady=4)
        themed_widgets["dials"].append((dial_thermal, "cards"))

        # Dial 2: CPU Torture Dial
        card_cpu_dial = tk.Frame(stress_top, width=240, padx=16, pady=14, highlightthickness=1)
        card_cpu_dial.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 12))
        themed_widgets["cards"].append(card_cpu_dial)
        themed_widgets["borders"].append(card_cpu_dial)

        lbl_cd_title = tk.Label(card_cpu_dial, text="CPU TORTURE —", font=("Segoe UI", 9, "bold"))
        lbl_cd_title.pack(anchor="w")
        themed_widgets["cards"].append(lbl_cd_title)
        themed_widgets["text_primary"].append(lbl_cd_title)

        dial_cpu = RadialDialWidget(card_cpu_dial, size=160, title="LOAD", value_str="0.0", unit="%", sub_str="READY", percent=0.0)
        dial_cpu.pack(pady=4)
        themed_widgets["dials"].append((dial_cpu, "cards"))

        # Controls & Bubble Capsule Switches Card (matching 'ROOM LAMP', 'ROOM OUTLET' design)
        card_controls = tk.Frame(stress_top, padx=22, pady=16, highlightthickness=1)
        card_controls.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        themed_widgets["cards"].append(card_controls)
        themed_widgets["borders"].append(card_controls)

        lbl_ctrl_title = tk.Label(card_controls, text="SUBSYSTEM BENCHMARK CONTROLS ——", font=("Segoe UI", 9, "bold"))
        lbl_ctrl_title.pack(anchor="w")
        themed_widgets["cards"].append(lbl_ctrl_title)
        themed_widgets["text_primary"].append(lbl_ctrl_title)

        lbl_ctrl_desc = tk.Label(card_controls, text="Toggle targeted hardware pipelines for torture benchmarking", font=("Segoe UI", 8))
        lbl_ctrl_desc.pack(anchor="w", pady=(1, 12))
        themed_widgets["cards"].append(lbl_ctrl_desc)
        themed_widgets["text_dim"].append(lbl_ctrl_desc)

        # 3 Floating Bubble Capsule Strips
        strip_cpu = BubbleCapsuleStrip(card_controls, icon="🧠", title="CPU Multi-Core Torture", desc="Math, trigonometry & SHA-256 on all logical cores", initial=True)
        strip_cpu.pack(fill=tk.X, pady=(0, 6))
        themed_widgets["capsule_strips"].append(strip_cpu)

        strip_ram = BubbleCapsuleStrip(card_controls, icon="💾", title="RAM Bit-Flip Integrity", desc="1GB alternating pattern buffers (0xAA, 0x55)", initial=True)
        strip_ram.pack(fill=tk.X, pady=(0, 6))
        themed_widgets["capsule_strips"].append(strip_ram)

        strip_disk = BubbleCapsuleStrip(card_controls, icon="💽", title="Disk Sequential I/O", desc="Sequential write and read speed benchmark", initial=True)
        strip_disk.pack(fill=tk.X, pady=(0, 6))
        themed_widgets["capsule_strips"].append(strip_disk)

        strip_gpu = BubbleCapsuleStrip(card_controls, icon="🎮", title="GPU VRAM Torture", desc="OpenCL hardware memory stress & pattern verify", initial=get_setting("stress_gpu", False))
        strip_gpu.pack(fill=tk.X, pady=(0, 10))
        themed_widgets["capsule_strips"].append(strip_gpu)

        # Duration & Pill Execution buttons
        stress_act_row = tk.Frame(card_controls)
        stress_act_row.pack(fill=tk.X, pady=(4, 0))
        themed_widgets["cards"].append(stress_act_row)

        lbl_dur = tk.Label(stress_act_row, text="DURATION:", font=("Segoe UI", 8, "bold"))
        lbl_dur.pack(side=tk.LEFT, padx=(2, 8))
        themed_widgets["cards"].append(lbl_dur)
        themed_widgets["text_dim"].append(lbl_dur)

        combo_duration = ttk.Combobox(stress_act_row, values=["15s (Quick Check)", "30s (Standard Run)", "60s (Heavy Torture)", "120s (Burn-in)"], state="readonly", width=18)
        combo_duration.current(1)
        combo_duration.pack(side=tk.LEFT, padx=(0, 12))

        # Pill buttons for stress start and stop
        btn_start_stress = PillButton(stress_act_row, text="▶ START TORTURE", width=132, height=32, is_primary=True)
        btn_start_stress.pack(side=tk.LEFT, padx=(0, 6))
        themed_widgets["pill_buttons"].append(btn_start_stress)

        btn_stop_stress = PillButton(stress_act_row, text="⏹ STOP", width=78, height=32, is_primary=False)
        btn_stop_stress.pack(side=tk.LEFT)
        btn_stop_stress.set_state(tk.DISABLED)
        themed_widgets["pill_buttons"].append(btn_stop_stress)

        # Progress bar
        stress_progress_frame = tk.Frame(tab_stress)
        stress_progress_frame.pack(fill=tk.X, pady=(0, 8))
        themed_widgets["root_bg"].append(stress_progress_frame)

        stress_progress = ttk.Progressbar(stress_progress_frame, mode="determinate", length=600)
        stress_progress.pack(fill=tk.X)

        lbl_stress_status = tk.Label(stress_progress_frame, text="Status: Ready to benchmark. Select duration and click '▶ START TORTURE'.", font=("Segoe UI", 9))
        lbl_stress_status.pack(anchor="w", pady=(3, 0))
        themed_widgets["root_bg"].append(lbl_stress_status)
        themed_widgets["text_dim"].append(lbl_stress_status)

        # Bottom Split: Live Diagnostics Console & Windows Benchmarks
        stress_bottom = tk.Frame(tab_stress)
        stress_bottom.pack(fill=tk.BOTH, expand=True)
        themed_widgets["root_bg"].append(stress_bottom)

        console_frame = tk.Frame(stress_bottom, highlightthickness=1)
        console_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 10))
        themed_widgets["surface"].append(console_frame)
        themed_widgets["borders"].append(console_frame)

        console_title_bar = tk.Frame(console_frame, padx=12, pady=6)
        console_title_bar.pack(fill=tk.X)
        themed_widgets["surface"].append(console_title_bar)

        lbl_console_title = tk.Label(console_title_bar, text="REAL-TIME DIAGNOSTIC CONSOLE —", font=("Segoe UI", 8, "bold"))
        lbl_console_title.pack(side=tk.LEFT)
        themed_widgets["surface"].append(lbl_console_title)
        themed_widgets["text_dim"].append(lbl_console_title)

        txt_console = tk.Text(console_frame, font=("Consolas", 9), relief=tk.FLAT, padx=12, pady=8, height=8)
        txt_console.pack(fill=tk.BOTH, expand=True)
        themed_widgets["consoles"].append(txt_console)

        def log_console(msg: str):
            timestamp = time.strftime("%H:%M:%S")
            txt_console.insert(tk.END, f"[{timestamp}] {msg}\n")
            txt_console.see(tk.END)

        log_console("Hardware Gauntlet Torture Engine online.")
        log_console("Multi-core CPU mathematical torture, RAM pattern integrity, and thermal telemetry active.")

        # Windows Benchmarks Box with Pill buttons
        win_tools_box = tk.Frame(stress_bottom, width=280, padx=14, pady=12, highlightthickness=1)
        win_tools_box.pack(side=tk.RIGHT, fill=tk.Y)
        themed_widgets["surface"].append(win_tools_box)
        themed_widgets["borders"].append(win_tools_box)

        lbl_win_bench = tk.Label(win_tools_box, text=f"{platform.system().upper()} BENCHMARKS —", font=("Segoe UI", 9, "bold"))
        lbl_win_bench.pack(anchor="w", pady=(0, 8))
        themed_widgets["surface"].append(lbl_win_bench)
        themed_widgets["text_primary"].append(lbl_win_bench)

        def add_quick_tool(title, cmd):
            f = tk.Frame(win_tools_box, pady=3)
            f.pack(fill=tk.X)
            themed_widgets["surface"].append(f)
            b = PillButton(f, text=title, command=lambda: launch_os_tool(cmd), width=236, height=30, is_primary=False)
            b.pack(fill=tk.X)
            themed_widgets["pill_buttons"].append(b)

        if sys.platform == "win32":
            add_quick_tool("🧠 MEMORY CHECK (mdsched)", "mdsched.exe")
            add_quick_tool("📈 PERF REPORT (perfmon)", "perfmon.exe /report")
            add_quick_tool("⚡ WINSAT BENCHMARK", "winsat.exe formal")
            add_quick_tool("🎮 DIRECTX DIAGNOSTIC", "dxdiag.exe")
        else:
            add_quick_tool("🧠 MEMORY CHECK", [["x-terminal-emulator", "-e", "sh", "-c", "free -h; read -p 'Press Enter...'"], ["gnome-terminal", "--", "bash", "-c", "free -h; read -p 'Press Enter...'"], ["gnome-system-monitor"], ["xfce4-taskmanager"]])
            add_quick_tool("📈 SYSTEM TOP", [["gnome-system-monitor"], ["plasma-systemmonitor"], ["xfce4-taskmanager"], ["x-terminal-emulator", "-e", "top"], ["xterm", "-e", "top"]])
            add_quick_tool("⚡ STORAGE IO", [["x-terminal-emulator", "-e", "iostat", "-x", "1", "5"], ["gnome-terminal", "--", "iostat", "-x", "1", "5"], ["gnome-disks"], ["baobab"]])
            add_quick_tool("🎮 PCI BUS REPORT", [["x-terminal-emulator", "-e", "sh", "-c", "lspci; read -p 'Press Enter...'"], ["gnome-terminal", "--", "bash", "-c", "lspci; read -p 'Press Enter...'"], ["hardinfo"]])

        # Stress Execution logic
        def on_stress_telemetry(t: Dict[str, Any]):
            def update():
                progress = t.get("progress_percent", 0.0)
                stress_progress["value"] = progress

                cpu_pct = t.get("cpu_percent", 0.0)
                freq = t.get("cpu_freq_mhz", 0.0)
                dial_cpu.update_value(f"{cpu_pct:.0f}", cpu_pct, f"{freq/1000:.1f} GHz" if freq > 0 else "ACTIVE")

                gpu_temp = t.get("gpu_temp")
                cpu_temp = t.get("cpu_temp")
                eff_temp = max(filter(lambda x: x is not None, [gpu_temp, cpu_temp]), default=None)
                thermal_unmonitored = (t.get("thermal_protection_status") == "UNMONITORED")
                if eff_temp is not None:
                    t_pct = min(100.0, (eff_temp / 100.0) * 100.0)
                    if thermal_unmonitored:
                        status_str = "UNMONITORED"
                    else:
                        status_str = "NOMINAL" if eff_temp < 75 else ("WARM" if eff_temp < 85 else "CRITICAL")
                    dial_thermal.update_value(str(int(round(eff_temp))), t_pct, status_str)
                else:
                    dial_thermal.update_value("N/A", 0.0, "UNMONITORED")

                extra_stat = ""
                if t.get("gpu_vram_tested_mb", 0) > 0:
                    extra_stat = f" • VRAM: {t.get('gpu_vram_tested_mb')}MB ({t.get('gpu_backend')})"
                lbl_stress_status.config(text=f"Status: Stress testing in progress... Elapsed: {t.get('elapsed', 0)}s / {t.get('duration', 30)}s ({progress:.0f}%){extra_stat}")
            root.after(0, update)

        def on_stress_complete(summary: Dict[str, Any]):
            def update():
                btn_start_stress.set_state(tk.NORMAL)
                btn_stop_stress.set_state(tk.DISABLED)

                if summary.get("status") == "disabled":
                    stress_progress["value"] = 0
                    dial_cpu.update_value("OFF", 0.0, "DISABLED")
                    msg = summary.get("message", "Hardware stress testing is disabled by governance policy.")
                    lbl_stress_status.config(text=f"Status: DISABLED • {msg}")
                    log_console(f"[GOVERNANCE] {msg}")
                    messagebox.showwarning("Stress Test Disabled", msg)
                    return

                if summary.get("status") == "confirmation_required":
                    stress_progress["value"] = 0
                    dial_cpu.update_value("0.0", 0.0, "STANDBY")
                    dial_thermal.update_value("N/A", 0.0, "UNMONITORED")
                    msg = summary.get("message", "Thermal sensors are unreadable for selected components.")
                    lbl_stress_status.config(text=f"Status: UNMONITORED • {msg}")
                    log_console(f"[THERMAL GUARD] {msg}")
                    messagebox.showwarning("Thermal Sensor Required", msg)
                    return

                verdict = summary.get("stability_status", "FAILED")
                is_error = bool(summary.get("status") == "error" or summary.get("error") is not None or str(verdict).startswith("ERROR"))
                is_aborted = bool(summary.get("aborted_by_kill_switch") or summary.get("thermal_emergency_aborted"))
                is_stopped = bool(summary.get("stopped_by_user"))
                is_unmonitored = bool(summary.get("thermal_protection_status") == "UNMONITORED" or "UNMONITORED" in verdict)
                is_incomplete = bool(
                    summary.get("status") == "incomplete"
                    or "INCOMPLETE" in verdict
                    or summary.get("skipped_stages")
                    or summary.get("unfinished_stages")
                    or summary.get("incomplete_reasons")
                )
                is_failed = bool(summary.get("passed") is False and not (is_error or is_aborted or is_stopped or is_unmonitored or is_incomplete))
                stress_progress["value"] = 0 if is_error else 100
                if is_error:
                    dial_state = "ERROR"
                elif is_aborted:
                    dial_state = "ABORTED"
                elif is_stopped:
                    dial_state = "STOPPED"
                elif is_incomplete and not is_unmonitored:
                    dial_state = "INCOMPLETE"
                elif is_unmonitored:
                    dial_state = "UNMONITORED"
                elif is_failed:
                    dial_state = "FAILED"
                else:
                    dial_state = "COMPLETE"
                dial_cpu.update_value("0.0", 0.0, dial_state)
                lbl_stress_status.config(text=f"Status: {dial_state} in {summary.get('total_elapsed', 0)}s • Verdict: {verdict}")
                log_console(f"Torture benchmark finished. Verdict: {verdict}")
                
                t_parts = []
                if summary.get("peak_cpu_temp"):
                    t_parts.append(f"Peak CPU Temp: {summary['peak_cpu_temp']} °C")
                if summary.get("peak_gpu_temp"):
                    t_parts.append(f"Peak GPU Temp: {summary['peak_gpu_temp']} °C")
                t_str = " | ".join(t_parts) if t_parts else "Peak Thermals: N/A"

                log_console(f"Peak CPU Load: {summary.get('peak_cpu_load', 0)}% | {t_str}")
                log_console(f"RAM Integrity Errors: {summary.get('ram_errors', 0)}")
                if summary.get("gpu_vram_tested_mb", 0) > 0:
                    log_console(f"GPU VRAM Tortured: {summary.get('gpu_vram_tested_mb')} MB ({summary.get('gpu_backend')}) | Errors: {summary.get('gpu_vram_errors', 0)}")
                if summary.get("disk_write_speed", 0) > 0:
                    log_console(f"Disk Sequential Write: {summary.get('disk_write_speed')} MB/s | Read: {summary.get('disk_read_speed')} MB/s")
                if is_error:
                    messagebox.showerror("Stress Test Error", f"Hardware Stress Test Failed to Complete!\n\nVerdict: {verdict}\n{summary.get('message', '')}")
                elif is_aborted:
                    messagebox.showwarning("Stress Test Aborted", f"Hardware Stress Test Aborted!\n\nVerdict: {verdict}\nPeak CPU Load: {summary.get('peak_cpu_load', 0)}%\n{t_str}\nRAM Bit Errors: {summary.get('ram_errors', 0)}")
                elif is_stopped:
                    messagebox.showinfo("Stress Test Stopped", f"Hardware Stress Test Stopped Before Completion.\n\nVerdict: {verdict}\nPeak CPU Load: {summary.get('peak_cpu_load', 0)}%\n{t_str}\nRAM Bit Errors: {summary.get('ram_errors', 0)}")
                elif is_incomplete:
                    messagebox.showwarning("Stress Test Incomplete", f"Hardware Stress Test is INCOMPLETE (NOT PASSED)!\n\nVerdict: {verdict}\nPeak CPU Load: {summary.get('peak_cpu_load', 0)}%\n{t_str}\nRAM Bit Errors: {summary.get('ram_errors', 0)}")
                elif is_unmonitored:
                    messagebox.showwarning("Stress Test Unmonitored", f"Hardware Stress Test Ran Without Full Thermal Protection!\n\nVerdict: {verdict}\nPeak CPU Load: {summary.get('peak_cpu_load', 0)}%\n{t_str}\nRAM Bit Errors: {summary.get('ram_errors', 0)}")
                elif is_failed:
                    messagebox.showerror("Stress Test Failed", f"Hardware Stress Test Failed Integrity Verification!\n\nVerdict: {verdict}\nPeak CPU Load: {summary.get('peak_cpu_load', 0)}%\n{t_str}\nRAM Bit Errors: {summary.get('ram_errors', 0)}")
                else:
                    messagebox.showinfo("Stress Test Complete", f"Hardware Torture Benchmark Finished!\n\nVerdict: {verdict}\nPeak CPU Load: {summary.get('peak_cpu_load', 0)}%\n{t_str}\nRAM Bit Errors: {summary.get('ram_errors', 0)}")
            root.after(0, update)

        def start_stress():
            if is_kill_switch_active():
                messagebox.showwarning(
                    "Master Kill Switch Active",
                    "Cannot start stress torture while the Master Kill Switch is active.\n\nClick '⚡ RESUME ALL' to restore operations."
                )
                return

            if not is_feature_allowed("allow_stress_engine"):
                enable_ok = messagebox.askyesno(
                    "Enable Stress Engine?",
                    "Hardware stress testing is currently disabled by manual governance policy (controls.json).\n\n"
                    "Would you like to enable 'allow_stress_engine' and run the torture benchmark now?"
                )
                if not enable_ok:
                    log_console("Stress test cancelled: allow_stress_engine remains disabled.")
                    return
                save_control_setting("allow_stress_engine", True, source="manual_gui")
                log_console("[GOVERNANCE] Stress engine manually enabled via GUI confirmation.")

            duration_map = {0: 15, 1: 30, 2: 60, 3: 120}
            dur = duration_map.get(combo_duration.current(), 30)

            c_on = strip_cpu.is_on
            r_on = strip_ram.is_on
            d_on = strip_disk.is_on
            g_on = strip_gpu.is_on

            if not (c_on or r_on or d_on or g_on):
                messagebox.showwarning("Selection Required", "Please select at least one subsystem to stress test.")
                return

            confirmed_unmonitored: set[str] = set()
            probe = self.stress_engine.check_thermal_monitoring(test_cpu=c_on, test_gpu=g_on)
            if probe["unmonitored_components"]:
                comps = ", ".join(probe["unmonitored_components"])
                cap = self.stress_engine.UNMONITORED_MAX_DURATION_SECONDS
                ok_unmon = messagebox.askyesno(
                    "Unmonitored Thermal Warning",
                    f"Temperature sensors could not be read for: {comps}.\n\n"
                    f"Automatic overheating protection is NOT active for those components. "
                    f"If you proceed, runtime will be hard-capped at {cap}s and reported as UNMONITORED.\n\n"
                    "Continue without full thermal protection?"
                )
                if not ok_unmon:
                    log_console(f"Stress test cancelled: unreadable temperature for {comps}.")
                    return
                confirmed_unmonitored = {str(c).strip().upper() for c in probe["unmonitored_components"]}
                dur = min(dur, cap)

            set_setting("stress_gpu", g_on)

            btn_start_stress.set_state(tk.DISABLED)
            btn_stop_stress.set_state(tk.NORMAL)
            stress_progress["value"] = 0
            lbl_stress_status.config(text="Status: Launching hardware stress workers...")

            log_console(f"Starting {dur}s stress test [CPU: {c_on}, RAM: {r_on}, Disk: {d_on}, GPU: {g_on}]...")
            self.stress_engine.start_test(
                duration_seconds=dur,
                test_cpu=c_on,
                test_ram=r_on,
                test_disk=d_on,
                test_gpu=g_on,
                ram_mb=1024,
                gpu_vram_mb=256,
                on_telemetry=on_stress_telemetry,
                on_completion=on_stress_complete,
                confirm_unmonitored=bool(confirmed_unmonitored),
                confirmed_unmonitored_components=confirmed_unmonitored,
            )

        def stop_stress():
            self.stress_engine.stop_test()
            btn_start_stress.set_state(tk.NORMAL)
            btn_stop_stress.set_state(tk.DISABLED)
            lbl_stress_status.config(text="Status: Test stopped by user.")
            log_console("Stress test aborted by user.")

        btn_start_stress.command = start_stress
        btn_stop_stress.command = stop_stress

        # -------------------------------------------------------------
        # Tab 3: CPU & Motherboard
        # -------------------------------------------------------------
        tree_cpu = ttk.Treeview(tab_cpu, columns=("prop", "val"), show="headings")
        tree_cpu.heading("prop", text="Hardware Specification")
        tree_cpu.heading("val", text="Observed Value")
        tree_cpu.column("prop", width=280)
        tree_cpu.column("val", width=760)
        tree_cpu.pack(fill=tk.BOTH, expand=True)
        themed_widgets["treeviews"].append(tree_cpu)

        # -------------------------------------------------------------
        # Tab 4: RAM & DIMMs
        # -------------------------------------------------------------
        tree_mem = ttk.Treeview(tab_mem, columns=("slot", "cap", "type", "speed", "mfg", "part"), show="headings")
        tree_mem.heading("slot", text="DIMM Slot / Bank")
        tree_mem.heading("cap", text="Module Capacity")
        tree_mem.heading("type", text="Memory Gen")
        tree_mem.heading("speed", text="Clock Speed")
        tree_mem.heading("mfg", text="Manufacturer")
        tree_mem.heading("part", text="Module Part Number")
        for col in ("slot", "cap", "type", "speed", "mfg", "part"):
            tree_mem.column(col, width=160)
        tree_mem.pack(fill=tk.BOTH, expand=True)
        themed_widgets["treeviews"].append(tree_mem)

        # -------------------------------------------------------------
        # Tab 5: GPU & Displays
        # -------------------------------------------------------------
        tree_gpu = ttk.Treeview(tab_gpu, columns=("name", "vendor", "vram", "driver", "res"), show="headings")
        tree_gpu.heading("name", text="Graphics Accelerator")
        tree_gpu.heading("vendor", text="Vendor")
        tree_gpu.heading("vram", text="Dedicated VRAM")
        tree_gpu.heading("driver", text="Driver Version")
        tree_gpu.heading("res", text="Resolution & Refresh")
        tree_gpu.column("name", width=280)
        tree_gpu.column("vendor", width=120)
        tree_gpu.column("vram", width=140)
        tree_gpu.column("driver", width=160)
        tree_gpu.column("res", width=200)
        tree_gpu.pack(fill=tk.BOTH, expand=True)
        themed_widgets["treeviews"].append(tree_gpu)

        # -------------------------------------------------------------
        # Tab 6: Storage & Partitions
        # -------------------------------------------------------------
        tree_storage = ttk.Treeview(tab_storage, columns=("mount", "fs", "total", "used", "free", "percent"), show="headings")
        tree_storage.heading("mount", text="Drive / Physical Mount")
        tree_storage.heading("fs", text="Filesystem / Type")
        tree_storage.heading("total", text="Total Capacity")
        tree_storage.heading("used", text="Used Space")
        tree_storage.heading("free", text="Free Space")
        tree_storage.heading("percent", text="Utilization")
        for col in ("mount", "fs", "total", "used", "free", "percent"):
            tree_storage.column(col, width=150)
        tree_storage.pack(fill=tk.BOTH, expand=True)
        themed_widgets["treeviews"].append(tree_storage)

        # -------------------------------------------------------------
        # Tab 7: Security & Network
        # -------------------------------------------------------------
        tree_sec = ttk.Treeview(tab_security, columns=("component", "status", "details"), show="headings")
        tree_sec.heading("component", text="Security Subsystem")
        tree_sec.heading("status", text="Operational State")
        tree_sec.heading("details", text="Technical Cryptographic Details")
        tree_sec.column("component", width=220)
        tree_sec.column("status", width=160)
        tree_sec.column("details", width=620)
        tree_sec.pack(fill=tk.BOTH, expand=True)
        themed_widgets["treeviews"].append(tree_sec)

        # -------------------------------------------------------------
        # Tab 8: System Tools, Diagnostics & Installation (Scrollable)
        # -------------------------------------------------------------
        canvas_tools = tk.Canvas(tab_tools, highlightthickness=0, bd=0)
        scroll_tools = ttk.Scrollbar(tab_tools, orient=tk.VERTICAL, command=canvas_tools.yview)
        tools_scroll_content = tk.Frame(canvas_tools)

        tools_scroll_content.bind(
            "<Configure>",
            lambda e: canvas_tools.configure(scrollregion=canvas_tools.bbox("all"))
        )
        canvas_window = canvas_tools.create_window((0, 0), window=tools_scroll_content, anchor="nw")

        def _on_canvas_configure(event):
            canvas_tools.itemconfig(canvas_window, width=event.width)

        canvas_tools.bind("<Configure>", _on_canvas_configure)
        canvas_tools.configure(yscrollcommand=scroll_tools.set)

        # Mouse wheel support
        def _on_mousewheel(event):
            if active_tab_idx[0] != 7:
                return
            if hasattr(event, "delta") and event.delta:
                canvas_tools.yview_scroll(int(-1 * (event.delta / 120)), "units")
            elif getattr(event, "num", None) == 4:
                canvas_tools.yview_scroll(-1, "units")
            elif getattr(event, "num", None) == 5:
                canvas_tools.yview_scroll(1, "units")

        canvas_tools.bind_all("<MouseWheel>", _on_mousewheel)
        canvas_tools.bind_all("<Button-4>", _on_mousewheel)
        canvas_tools.bind_all("<Button-5>", _on_mousewheel)

        canvas_tools.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll_tools.pack(side=tk.RIGHT, fill=tk.Y)
        themed_widgets["root_bg"].append(canvas_tools)
        themed_widgets["root_bg"].append(tools_scroll_content)

        lbl_tools_hdr = tk.Label(tools_scroll_content, text="DIRECT OPERATING SYSTEM DIAGNOSTIC SHORTCUTS —", font=("Segoe UI", 11, "bold"))
        lbl_tools_hdr.pack(anchor="w", pady=(0, 14))
        themed_widgets["root_bg"].append(lbl_tools_hdr)
        themed_widgets["text_primary"].append(lbl_tools_hdr)

        tools_grid = tk.Frame(tools_scroll_content)
        tools_grid.pack(fill=tk.X, pady=(0, 16))
        themed_widgets["root_bg"].append(tools_grid)

        def add_tool_card(parent, title, desc, cmd):
            card = tk.Frame(parent, padx=14, pady=14, highlightthickness=1)
            card.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5)
            themed_widgets["surface"].append(card)
            themed_widgets["borders"].append(card)

            t = tk.Label(card, text=title, font=("Segoe UI", 10, "bold"))
            t.pack(anchor="w")
            themed_widgets["surface"].append(t)
            themed_widgets["text_primary"].append(t)

            d = tk.Label(card, text=desc, font=("Segoe UI", 8))
            d.pack(anchor="w", pady=(2, 10))
            themed_widgets["surface"].append(d)
            themed_widgets["text_dim"].append(d)

            b = PillButton(card, text="LAUNCH TOOL", command=lambda: launch_os_tool(cmd), width=180, height=30, is_primary=False)
            b.pack(fill=tk.X)
            themed_widgets["pill_buttons"].append(b)

        if sys.platform == "win32":
            add_tool_card(tools_grid, "🔌 Device Manager", "Hardware drivers & controllers", "devmgmt.msc")
            add_tool_card(tools_grid, "📈 Task Manager", "Real-time thread utilization", "taskmgr.exe")
            add_tool_card(tools_grid, "💾 Disk Management", "Partition layouts & health", "diskmgmt.msc")
            add_tool_card(tools_grid, "ℹ️ System Info", "MSInfo32 firmware tables", "msinfo32.exe")
        else:
            add_tool_card(tools_grid, "📈 System Monitor", "Real-time thread utilization", [["gnome-system-monitor"], ["plasma-systemmonitor"], ["xfce4-taskmanager"], ["x-terminal-emulator", "-e", "top"]])
            add_tool_card(tools_grid, "💾 Disk Utility", "Partition layouts & health", [["gnome-disks"], ["partitionmanager"], ["gparted"], ["baobab"]])
            add_tool_card(tools_grid, "ℹ️ Hardware Lister", "Kernel hardware topology", [["hardinfo"], ["kinfocenter"], ["x-terminal-emulator", "-e", "lscpu"], ["gnome-terminal", "--", "lscpu"]])
            add_tool_card(tools_grid, "🔌 Device Control", "Drivers & PCI/USB buses", [["x-terminal-emulator", "-e", "sh", "-c", "lspci; read -p 'Press Enter...'"], ["gnome-terminal", "--", "bash", "-c", "lspci; read -p 'Press Enter...'"], ["xterm", "-e", "lspci"]])

        # -------------------------------------------------------------
        # CARD 05 — All-Round System Optimization (Storage, RAM, CPU & Network)
        # -------------------------------------------------------------
        cleanup_card = tk.Frame(tools_scroll_content, padx=18, pady=14, highlightthickness=1)
        cleanup_card.pack(fill=tk.X, pady=(0, 14))
        themed_widgets["surface"].append(cleanup_card)
        themed_widgets["borders"].append(cleanup_card)

        clean_hdr_row = tk.Frame(cleanup_card)
        clean_hdr_row.pack(fill=tk.X, pady=(0, 4))
        themed_widgets["surface"].append(clean_hdr_row)

        lbl_clean_title = tk.Label(clean_hdr_row, text="CARD 05 — ALL-ROUND SYSTEM OPTIMIZATION (STORAGE, RAM & CPU)", font=("Segoe UI", 11, "bold"))
        lbl_clean_title.pack(side=tk.LEFT)
        themed_widgets["surface"].append(lbl_clean_title)
        themed_widgets["text_primary"].append(lbl_clean_title)

        lbl_clean_sub = tk.Label(
            cleanup_card,
            text=f"Automated hardware-aligned maintenance engine for Storage, RAM, CPU & Network (Active Platform: {platform.system()}).",
            font=("Segoe UI", 8)
        )
        lbl_clean_sub.pack(anchor="w", pady=(0, 8))
        themed_widgets["surface"].append(lbl_clean_sub)
        themed_widgets["text_dim"].append(lbl_clean_sub)

        # Execution console inside cleanup card
        clean_console_frame = tk.Frame(cleanup_card, highlightthickness=1)
        clean_console_frame.pack(fill=tk.X, side=tk.BOTTOM, pady=(8, 0))
        themed_widgets["surface"].append(clean_console_frame)
        themed_widgets["borders"].append(clean_console_frame)

        clean_console_bar = tk.Frame(clean_console_frame, padx=8, pady=3)
        clean_console_bar.pack(fill=tk.X)
        themed_widgets["surface"].append(clean_console_bar)

        lbl_clean_console = tk.Label(clean_console_bar, text="SYSTEM OPTIMIZATION STREAM [CROSS-PLATFORM] —", font=("Segoe UI", 8, "bold"))
        lbl_clean_console.pack(side=tk.LEFT)
        themed_widgets["surface"].append(lbl_clean_console)
        themed_widgets["text_dim"].append(lbl_clean_console)

        txt_clean_log = tk.Text(clean_console_frame, font=("Consolas", 8), relief=tk.FLAT, padx=8, pady=4, height=4)
        txt_clean_log.pack(fill=tk.X)
        themed_widgets["consoles"].append(txt_clean_log)

        def log_clean(msg: str):
            timestamp = time.strftime("%H:%M:%S")
            txt_clean_log.insert(tk.END, f"[{timestamp}] {msg}\n")
            txt_clean_log.see(tk.END)

        log_clean(f"All-Round System Optimizer online for {platform.system()} ({platform.machine()}).")
        log_clean("Select a subsystem optimization module below or trigger full pipeline.")

        DESTRUCTIVE_CLEANUP_ACTIONS = {
            "Storage Purge": "User Temporary directory (%TEMP%), Windows system Temp, crash dumps, and error reports.",
            "Component Store Optimization": "Windows Update download cache and superseded update components.",
            "Developer Cache Purge": "Python Pip wheel cache, NPM global cache, Docker dangling images/build cache, and Cargo/Go/Gradle caches.",
            "Deep Software & OS Component Suite": "WinSxS component store, superseded drivers audit, hiberfil sizing, and developer caches.",
            "Full Standard Optimization Pipeline": "Temporary storage files, cache queues, memory working sets, and DNS resolver."
        }

        def run_cleanup_worker(action_name: str, target_fn: Callable):
            blocked, block_reason = self.is_cleanup_blocked(action_name)
            if blocked:
                log_clean(f"[BLOCKED] {block_reason.splitlines()[0]}")
                messagebox.showwarning("Cleanup Blocked", block_reason)
                return
            if action_name in DESTRUCTIVE_CLEANUP_ACTIONS:
                scope = DESTRUCTIVE_CLEANUP_ACTIONS[action_name]
                msg = (
                    f"Execute {action_name}?\n\n"
                    f"Target scope:\n{scope}\n\n"
                    "Safety Guarantees:\n"
                    "• Locked and in-use files will be skipped automatically.\n"
                    "• No personal files or active system drivers will be deleted.\n\n"
                    "Do you want to proceed?"
                )
                if not messagebox.askyesno(f"Confirm {action_name}", msg):
                    log_clean(f"Action '{action_name}' cancelled by user.")
                    return

            def worker():
                root.after(0, lambda: log_clean(f"Executing: {action_name}..."))
                try:
                    logger = lambda m: root.after(0, lambda msg=m: log_clean(msg))
                    sig = inspect.signature(target_fn)
                    if "log_fn" in sig.parameters or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()):
                        res = target_fn(log_fn=logger)
                    else:
                        res = target_fn()
                    if isinstance(res, dict) and res.get("blocked"):
                        block_msg = res.get("reason", "Master Kill Switch is active.")
                        root.after(0, lambda m=block_msg: log_clean(f"[BLOCKED] {m}"))
                    elif res is None or (isinstance(res, dict) and res.get("success", True)):
                        root.after(0, lambda: log_clean(f"✓ {action_name} executed successfully."))
                except Exception as ex:
                    err_msg = str(ex)
                    root.after(0, lambda msg=err_msg: log_clean(f"Execution error: {msg}"))

            threading.Thread(target=worker, daemon=True).start()

        btn_deep_clean = PillButton(
            clean_hdr_row,
            text="🚀 DEEP OS CLEANUP",
            command=lambda: run_cleanup_worker("Deep Software & OS Component Suite", run_deep_system_optimization),
            width=175,
            height=30,
            is_primary=False
        )
        btn_deep_clean.pack(side=tk.RIGHT, padx=(4, 0))
        themed_widgets["pill_buttons"].append(btn_deep_clean)

        btn_full_clean = PillButton(
            clean_hdr_row,
            text="⚡ STANDARD OPTIMIZE",
            command=lambda: run_cleanup_worker("Full Standard Optimization Pipeline", run_full_system_cleanup),
            width=175,
            height=30,
            is_primary=True
        )
        btn_full_clean.pack(side=tk.RIGHT)
        themed_widgets["pill_buttons"].append(btn_full_clean)

        clean_grid = tk.Frame(cleanup_card)
        clean_grid.pack(fill=tk.X, pady=(0, 4))
        themed_widgets["surface"].append(clean_grid)

        def add_clean_tile(parent, title, desc, action_text, fn, target_name):
            tile = tk.Frame(parent, padx=12, pady=8, highlightthickness=1)
            tile.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=4)
            themed_widgets["cards"].append(tile)
            themed_widgets["borders"].append(tile)

            t = tk.Label(tile, text=title, font=("Segoe UI", 9, "bold"))
            t.pack(anchor="w")
            themed_widgets["cards"].append(t)
            themed_widgets["text_primary"].append(t)

            d = tk.Label(tile, text=desc, font=("Segoe UI", 8))
            d.pack(anchor="w", pady=(2, 6))
            themed_widgets["cards"].append(d)
            themed_widgets["text_dim"].append(d)

            b = PillButton(tile, text=action_text, command=lambda: run_cleanup_worker(target_name, fn), width=150, height=28, is_primary=False)
            b.pack(fill=tk.X)
            themed_widgets["pill_buttons"].append(b)

        add_clean_tile(clean_grid, "💾 Storage Purge", "Temp, Trash & Caches", "PURGE STORAGE", clean_storage, "Storage Purge")
        add_clean_tile(clean_grid, "⚡ RAM Reclamation", "Trim Working Sets & Standby", "RECLAIM RAM", clean_ram, "RAM Working Set Reclamation")
        add_clean_tile(clean_grid, "🧠 CPU & Processes", "Reap Zombies & Tune Queues", "OPTIMIZE CPU", clean_cpu, "CPU & Process Optimization")
        add_clean_tile(clean_grid, "🌐 Network & DNS", "Flush Resolver & Sockets", "FLUSH DNS", clean_network_cache, "Network & DNS Resolver Flush")

        lbl_deep_sub = tk.Label(cleanup_card, text="DEEP OS COMPONENT & DEVELOPER TOOLCHAINS —", font=("Segoe UI", 8, "bold"))
        lbl_deep_sub.pack(anchor="w", pady=(6, 2))
        themed_widgets["surface"].append(lbl_deep_sub)
        themed_widgets["text_dim"].append(lbl_deep_sub)

        deep_clean_grid = tk.Frame(cleanup_card)
        deep_clean_grid.pack(fill=tk.X, pady=(0, 4))
        themed_widgets["surface"].append(deep_clean_grid)

        add_clean_tile(deep_clean_grid, "🛠️ Component Store", "WinSxS & Package Cache", "CLEAN STORE", clean_component_store, "Component Store Optimization")
        add_clean_tile(deep_clean_grid, "🚗 Driver Store", "Audit OEM INF Packages", "AUDIT DRIVERS", clean_driver_and_kernel_store, "Driver & Kernel Store Audit")
        add_clean_tile(deep_clean_grid, "🔋 System Overhead", "Hiberfil & Log Vacuum", "TRIM OVERHEAD", optimize_system_storage_overhead, "System Overhead Optimization")
        add_clean_tile(deep_clean_grid, "📦 Developer Caches", "Docker, NPM, Pip, Cargo", "PURGE DEV CACHES", clean_developer_caches, "Developer Cache Purge")

        lbl_hw_sub = tk.Label(cleanup_card, text="HARDWARE HEALTH, THERMAL HEADROOM & SSD HYGIENE —", font=("Segoe UI", 8, "bold"))
        lbl_hw_sub.pack(anchor="w", pady=(6, 2))
        themed_widgets["surface"].append(lbl_hw_sub)
        themed_widgets["text_dim"].append(lbl_hw_sub)

        hw_clean_grid = tk.Frame(cleanup_card)
        hw_clean_grid.pack(fill=tk.X, pady=(0, 4))
        themed_widgets["surface"].append(hw_clean_grid)

        add_clean_tile(hw_clean_grid, "🌡️ Thermals & Paste", "Audit TjMax & Dust Delta", "AUDIT THERMALS", audit_thermal_health, "Thermal & Heatsink Audit")
        add_clean_tile(hw_clean_grid, "🔋 Battery Longevity", "Wear Level & 80% Threshold", "AUDIT BATTERY", audit_battery_longevity, "Battery Longevity Audit")
        add_clean_tile(hw_clean_grid, "💽 SSD ReTRIM & Health", "Hardware TRIM & SLC Margins", "OPTIMIZE SSD", optimize_ssd_trim, "SSD TRIM Optimization")
        add_clean_tile(hw_clean_grid, "🛡️ Full Hardware Audit", "Thermals, Battery & Storage", "RUN HW AUDIT", run_hardware_health_suite, "Full Hardware Health Suite")

        lbl_phys_sub = tk.Label(cleanup_card, text="PHYSICAL MAINTENANCE & HARDWARE LIFESPAN PROTOCOLS —", font=("Segoe UI", 8, "bold"))
        lbl_phys_sub.pack(anchor="w", pady=(6, 2))
        themed_widgets["surface"].append(lbl_phys_sub)
        themed_widgets["text_dim"].append(lbl_phys_sub)

        phys_clean_grid = tk.Frame(cleanup_card)
        phys_clean_grid.pack(fill=tk.X, pady=(0, 4))
        themed_widgets["surface"].append(phys_clean_grid)

        def log_fan_protocol(log_fn=None):
            logger = log_fn or (lambda m: None)
            p = get_fan_and_heatsink_cleaning_protocol()
            logger(f"=== FAN & HEATSINK CLEANING PROTOCOL ({p['chassis']}) ===")
            logger("REQUIRED TOOLS:")
            for t in p["tools_required"]:
                logger(f"  • {t}")
            logger("\nCRITICAL SAFETY WARNINGS:")
            for w in p["warnings"]:
                logger(f"  [!] {w}")
            logger("\nSTEP-BY-STEP PROCEDURE:")
            for s in p["steps"]:
                logger(f"  {s}")
            return {"status": "Complete", "success": True}

        def log_tim_advisor(log_fn=None):
            logger = log_fn or (lambda m: None)
            t = get_thermal_repasting_advisor()
            logger(f"=== THERMAL REPASTING & TIM ADVISOR (Status: {t['urgency']}) ===")
            logger(f"Recommended Interval: {t['interval_years']}")
            logger("\nRECOMMENDED COMPOUNDS:")
            for c in t["recommended_compounds"]:
                logger(f"  • {c['name']} ({c['best_for']})")
                logger(f"    Advantage: {c['advantage']}")
            logger("\nAPPLICATION TECHNIQUE:")
            for a in t["application_technique"]:
                logger(f"  -> {a}")
            logger("\nWARNINGS:")
            for w in t["warnings"]:
                logger(f"  [!] {w}")
            return {"status": "Complete", "success": True}

        def log_peripherals_guide(log_fn=None):
            logger = log_fn or (lambda m: None)
            g = get_peripherals_and_ports_hygiene_guide()
            logger("=== SCREEN, PORT & PERIPHERAL HYGIENE GUIDE ===")
            logger(f"Display Cleaning:\n  {g['display_cleaning']['technique']}\n  AVOID: {g['display_cleaning']['avoid']}")
            logger(f"\nPort Cleaning:\n  {g['port_cleaning']['technique']}\n  AVOID: {g['port_cleaning']['avoid']}")
            logger(f"\nKeyboard Care:\n  {g['keyboard_cleaning']['technique']}\n  AVOID: {g['keyboard_cleaning']['avoid']}")
            return {"status": "Complete", "success": True}

        add_clean_tile(phys_clean_grid, "📋 System Plan", "Chassis-Tailored Checklist", "GENERATE PLAN", generate_physical_maintenance_guide, "Physical Maintenance Plan")
        add_clean_tile(phys_clean_grid, "💨 Fan & Dust De-Clog", "Back-EMF Bearing Safety", "DUST PROTOCOL", log_fan_protocol, "Fan & Dust Safety Protocol")
        add_clean_tile(phys_clean_grid, "🧪 Thermal Repasting", "PTM7950 & TIM Advisor", "REPASTE GUIDE", log_tim_advisor, "Thermal Repasting Advisor")
        add_clean_tile(phys_clean_grid, "🖥️ Screen & Port Care", "USB-C Lint & AR Coatings", "PORT/SCREEN CARE", log_peripherals_guide, "Peripherals & Port Hygiene")

        lbl_tune_sub = tk.Label(cleanup_card, text="STARTUP HYGIENE, BACKGROUND SERVICES & LATENCY TUNER —", font=("Segoe UI", 8, "bold"))
        lbl_tune_sub.pack(anchor="w", pady=(6, 2))
        themed_widgets["surface"].append(lbl_tune_sub)
        themed_widgets["text_dim"].append(lbl_tune_sub)

        tune_clean_grid = tk.Frame(cleanup_card)
        tune_clean_grid.pack(fill=tk.X, pady=(0, 4))
        themed_widgets["surface"].append(tune_clean_grid)

        add_clean_tile(tune_clean_grid, "🚀 Startup Audit", "Impact Scores & Delay", "AUDIT STARTUP", audit_startup_applications, "Startup Application Audit")
        add_clean_tile(tune_clean_grid, "⚙️ Service Profiler", "Telemetry & Pollers", "PROFILE SERVICES", audit_background_services, "Service Overhead Profiler")
        add_clean_tile(tune_clean_grid, "⚡ Power & Latency", "Core Parking & Plans", "AUDIT POWER", audit_power_and_latency_profiles, "Power & Latency Profiler")
        add_clean_tile(tune_clean_grid, "🛡️ Full Startup Suite", "Unified Latency Analysis", "RUN STARTUP SUITE", run_startup_optimization_suite, "Startup & Latency Suite")

        # Installation & System Registration Card
        install_card = tk.Frame(tools_scroll_content, padx=20, pady=16, highlightthickness=1)
        install_card.pack(fill=tk.BOTH, expand=True)
        themed_widgets["surface"].append(install_card)
        themed_widgets["borders"].append(install_card)

        lbl_inst_title = tk.Label(install_card, text="CARD 06 — SINGLE-INSTANCE APPLICATION ARCHITECTURE", font=("Segoe UI", 11, "bold"))
        lbl_inst_title.pack(anchor="w")
        themed_widgets["surface"].append(lbl_inst_title)
        themed_widgets["text_primary"].append(lbl_inst_title)

        lbl_install_status = tk.Label(
            install_card,
            text="Status: Active (Strict Single-Instance Enforcement & In-Memory Execution)",
            font=("Segoe UI", 9)
        )
        lbl_install_status.pack(anchor="w", pady=(4, 12))
        themed_widgets["surface"].append(lbl_install_status)
        themed_widgets["text_dim"].append(lbl_install_status)

        inst_btn_row = tk.Frame(install_card)
        inst_btn_row.pack(anchor="w", pady=(0, 14))
        themed_widgets["surface"].append(inst_btn_row)

        def do_open_folder():
            p = os.getcwd()
            if sys.platform == "win32":
                os.startfile(p)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", p])
            else:
                subprocess.Popen(["xdg-open", p])

        btn_folder = PillButton(inst_btn_row, text="📂 OPEN APPLICATION FOLDER", command=do_open_folder, width=200, height=34, is_primary=True)
        btn_folder.pack(side=tk.LEFT)
        themed_widgets["pill_buttons"].append(btn_folder)

        info_text = (
            "• Single-Instance Guard: Strictly 1 instance permitted at a time (restores & focuses existing window)\n"
            "• Running Mode: Native Offline Client Application (Zero Network / No Localhost Required)\n"
            "• Scanning Architecture: In-Memory Multi-Threaded Telemetry Collector\n"
            "• Torture & Benchmarks: CPU torture, RAM pattern integrity check, disk throughput, thermal monitor\n"
            "• Storage Footprint: Standalone execution with zero registry pollution and zero installation files"
        )
        lbl_info_body = tk.Label(install_card, text=info_text, font=("Segoe UI", 9), justify=tk.LEFT)
        lbl_info_body.pack(anchor="w")
        themed_widgets["surface"].append(lbl_info_body)
        themed_widgets["text_dim"].append(lbl_info_body)

        # Manual Governance & Safety Control Card
        gov_card = tk.Frame(tools_scroll_content, padx=20, pady=16, highlightthickness=1)
        gov_card.pack(fill=tk.BOTH, expand=True, pady=(16, 0))
        themed_widgets["surface"].append(gov_card)
        themed_widgets["borders"].append(gov_card)

        lbl_gov_title = tk.Label(gov_card, text="CARD 07 — MANUAL GOVERNANCE & EMERGENCY KILL SWITCH", font=("Segoe UI", 11, "bold"))
        lbl_gov_title.pack(anchor="w")
        themed_widgets["surface"].append(lbl_gov_title)
        themed_widgets["text_primary"].append(lbl_gov_title)

        lbl_gov_status = tk.Label(
            gov_card,
            text=f"Configuration: {get_controls_file_path()} | Master Kill: {'ACTIVE' if is_kill_switch_active() else 'INACTIVE'}",
            font=("Segoe UI", 9)
        )
        lbl_gov_status.pack(anchor="w", pady=(4, 10))
        themed_widgets["surface"].append(lbl_gov_status)
        themed_widgets["text_dim"].append(lbl_gov_status)
        gov_ui_refs["status_lbl"] = lbl_gov_status

        gov_btn_row = tk.Frame(gov_card)
        gov_btn_row.pack(anchor="w", pady=(0, 10))
        themed_widgets["surface"].append(gov_btn_row)

        def do_open_controls_file():
            p = initialize_controls_file_if_missing()
            if sys.platform == "win32":
                os.startfile(p)
            else:
                subprocess.Popen(["xdg-open", p])

        btn_gov_card_kill = PillButton(
            gov_btn_row,
            text="⚡ RESUME ALL" if is_kill_switch_active() else "🛑 KILL SWITCH",
            command=toggle_gui_kill_switch,
            width=150,
            height=34,
            is_primary=True
        )
        btn_gov_card_kill.pack(side=tk.LEFT, padx=(0, 10))
        themed_widgets["pill_buttons"].append(btn_gov_card_kill)
        gov_ui_refs["card_btn"] = btn_gov_card_kill

        btn_open_ctrl = PillButton(gov_btn_row, text="📝 EDIT CONTROLS.JSON", command=do_open_controls_file, width=190, height=34, is_primary=False)
        btn_open_ctrl.pack(side=tk.LEFT)
        themed_widgets["pill_buttons"].append(btn_open_ctrl)

        gov_info_text = (
            "• Plain-Text Governance: All toggles live in controls.json, directly editable by hand.\n"
            "• Master Kill Switch: Halts all workers, web services, and disk writes instantly.\n"
            "• Deterministic Overrides: Automation cannot re-enable disabled features without human action.\n"
            "• Safe Defaults: Corrupt or missing config defaults all background & mutating features to OFF."
        )
        lbl_gov_body = tk.Label(gov_card, text=gov_info_text, font=("Segoe UI", 9), justify=tk.LEFT)
        lbl_gov_body.pack(anchor="w", pady=(6, 0))
        themed_widgets["surface"].append(lbl_gov_body)
        themed_widgets["text_dim"].append(lbl_gov_body)

        # -------------------------------------------------------------
        # Theme Dispatcher
        # -------------------------------------------------------------
        logo_cache: Dict[str, Any] = {}

        def get_theme_logo(theme_name: str):
            if theme_name in logo_cache:
                return logo_cache[theme_name]
            cfg = THEMES[theme_name]
            p = get_asset_file_path(cfg["logo_file"])
            if not os.path.exists(p):
                p = get_asset_file_path(cfg["logo_fallback"])
            if os.path.exists(p):
                try:
                    img = tk.PhotoImage(file=p)
                    logo_cache[theme_name] = img
                    return img
                except Exception:
                    pass
            # Robust fallback to embedded base64 in binary or isolated memory
            try:
                b64_data = LOGO_WHITE_B64 if theme_name == "dark" else LOGO_BLACK_B64
                img = tk.PhotoImage(data=b64_data)
                logo_cache[theme_name] = img
                return img
            except Exception:
                pass
            return None

        def apply_current_theme():
            th = THEMES[self.current_theme]

            for w in themed_widgets["root_bg"]:
                try:
                    w.config(bg=th["bg"])
                except Exception:
                    pass

            for w in themed_widgets["surface"]:
                try:
                    w.config(bg=th["surface"])
                except Exception:
                    pass

            for w in themed_widgets["cards"]:
                try:
                    w.config(bg=th["card"])
                except Exception:
                    pass

            for w in themed_widgets["card_alts"]:
                try:
                    w.config(bg=th["card_alt"])
                except Exception:
                    pass

            for w in themed_widgets["borders"]:
                try:
                    w.config(highlightbackground=th["border"], highlightcolor=th["border"])
                except Exception:
                    pass

            for w in themed_widgets["text_primary"]:
                try:
                    w.config(fg=th["text"])
                except Exception:
                    pass

            for w in themed_widgets["text_dim"]:
                try:
                    w.config(fg=th["text_dim"])
                except Exception:
                    pass

            for w in themed_widgets["text_muted"]:
                try:
                    w.config(fg=th["text_muted"])
                except Exception:
                    pass

            for btn in themed_widgets["pill_buttons"]:
                try:
                    if btn.master == btn_frame:
                        parent_bg = th["surface"]
                    elif btn.master == tab_bar:
                        parent_bg = th["bg"]
                    elif btn.master in themed_widgets["surface"]:
                        parent_bg = th["surface"]
                    else:
                        parent_bg = th["card"]
                    btn.set_theme(
                        bg_parent=parent_bg,
                        fill_primary=th["accent"],
                        text_primary=th["accent_text"],
                        fill_secondary=th["btn_bg"],
                        text_secondary=th["btn_fg"],
                        border_color=th["btn_border"]
                    )
                except Exception:
                    pass

            for c in themed_widgets["consoles"]:
                try:
                    c.config(
                        bg=th["console_bg"],
                        fg=th["console_fg"],
                        insertbackground=th["text"],
                        highlightbackground=th["border"],
                        highlightcolor=th["border"]
                    )
                except Exception:
                    pass

            for dial, container_key in themed_widgets["dials"]:
                try:
                    parent_bg = th[container_key] if container_key in th else th["card"]
                    dial.set_theme(
                        bg=parent_bg,
                        active_color=th["dial_active"],
                        inactive_color=th["dial_inactive"],
                        text_color=th["text"],
                        dim_color=th["text_dim"]
                    )
                except Exception:
                    pass

            for wave in themed_widgets["waves"]:
                try:
                    wave.set_theme(bg=th["card"], wave_color=th["wave_color"])
                except Exception:
                    pass

            for spark, container_key in themed_widgets.get("sparklines", []):
                try:
                    parent_bg = th[container_key] if container_key in th else th["card"]
                    if self.current_theme == "dark":
                        spark.set_theme(
                            bg=parent_bg,
                            bar_color="#27272e",
                            bar_highlight="#ffffff",
                            bar_mid="#71717a"
                        )
                    else:
                        spark.set_theme(
                            bg=parent_bg,
                            bar_color="#e2e8f0",
                            bar_highlight="#09090b",
                            bar_mid="#94a3b8"
                        )
                except Exception:
                    pass

            for toggle, container_key in themed_widgets["pill_toggles"]:
                try:
                    parent_bg = th[container_key] if container_key in th else th["card"]
                    toggle.set_theme(
                        bg_parent=parent_bg,
                        pill_bg_off=th["pill_bg_off"],
                        pill_border_off=th["pill_border_off"],
                        pill_bg_on=th["pill_bg_on"],
                        knob_on=th["pill_knob_on"],
                        knob_off=th["pill_knob_off"]
                    )
                except Exception:
                    pass

            for strip in themed_widgets.get("capsule_strips", []):
                try:
                    strip.set_theme(
                        bg_parent=th["card"],
                        capsule_bg=th["capsule_bg"],
                        capsule_border=th["capsule_border"],
                        text_color=th["text"],
                        dim_color=th["text_dim"],
                        pill_bg_off=th["pill_bg_off"],
                        pill_border_off=th["pill_border_off"],
                        pill_bg_on=th["pill_bg_on"],
                        knob_on=th["pill_knob_on"],
                        knob_off=th["pill_knob_off"]
                    )
                except Exception:
                    pass

            # Update memory progress bar to match theme
            try:
                mem_bar_bg.config(bg=th["card_alt"], highlightbackground=th["border"], highlightcolor=th["border"])
                mem_bar_fill.config(bg=th["accent"])
            except Exception:
                pass

            btn_theme.set_text(th["toggle_text"])

            logo_img = get_theme_logo(self.current_theme)
            if logo_img:
                lbl_logo.config(image=logo_img)
                lbl_logo.image = logo_img

            # TTK Styles for Treeviews, Progressbars, Comboboxes and Notebook
            style.configure("TNotebook", background=th["bg"], borderwidth=0)
            style.configure(
                "TNotebook.Tab",
                background=th["tab_bg"],
                foreground=th["tab_fg"],
                padding=[16, 8],
                font=("Segoe UI", 10, "bold"),
                borderwidth=1,
                lightcolor=th["border"],
                darkcolor=th["border"]
            )
            style.map(
                "TNotebook.Tab",
                background=[("selected", th["tab_sel_bg"])],
                foreground=[("selected", th["tab_sel_fg"])]
            )

            style.configure(
                "Horizontal.TProgressbar",
                troughcolor=th["card_alt"],
                background=th["accent"],
                bordercolor=th["border"],
                lightcolor=th["accent"],
                darkcolor=th["accent"]
            )
            style.configure(
                "TCombobox",
                fieldbackground=th["card"],
                background=th["card_alt"],
                foreground=th["text"],
                arrowcolor=th["text"],
                bordercolor=th["border"]
            )

            style.configure(
                "Treeview",
                background=th["tree_bg"],
                foreground=th["tree_fg"],
                fieldbackground=th["tree_bg"],
                font=("Segoe UI", 10),
                rowheight=28,
                borderwidth=0
            )
            style.configure(
                "Treeview.Heading",
                background=th["tree_head_bg"],
                foreground=th["tree_head_fg"],
                font=("Segoe UI", 9, "bold"),
                relief=tk.FLAT,
                padding=[6, 6]
            )
            style.map(
                "Treeview",
                background=[("selected", th["tree_sel_bg"])],
                foreground=[("selected", th["tree_sel_fg"])]
            )

            for tree in themed_widgets["treeviews"]:
                tree.tag_configure("even", background=th["tree_bg"])
                tree.tag_configure("odd", background=th["tree_alt"])

        # -------------------------------------------------------------
        # Telemetry Data Populate
        # -------------------------------------------------------------
        def update_ui_with_report(report):
            self._is_scanning = False
            self.current_report = report
            score = report.health_score
            report_status = getattr(report, "health_status", None)

            if report_status == "INCOMPLETE":
                status_text = "INCOMPLETE"
            else:
                status_text = report_status or ("HEALTHY" if score >= 85 else ("ATTENTION" if score >= 70 else "CRITICAL"))
            dial_health.update_value(str(score), float(score), status_text)

            lbl_subtitle.config(text=f"Host: {report.system.hostname} • OS: {report.system.os_name} ({report.system.os_arch}) • Uptime: {report.system.uptime_formatted}")
            btn_scan.set_state(tk.NORMAL)
            btn_scan.set_text("⟳ RE-SCAN")
            btn_overview_scan.set_state(tk.NORMAL)
            btn_overview_scan.set_text("⟳ RE-SCAN")

            # ---------------------------------------------------------
            # Update Bento-Box Studio Cards
            # ---------------------------------------------------------
            # Hero Block: CPU Thermal & Boost Dynamics
            cpu_pkg_temp = getattr(report.cpu, "temperature_c", None)
            if cpu_pkg_temp is None:
                try:
                    th = audit_thermal_health(log_fn=None)
                    cpu_pkg_temp = th.get("cpu_temp_c")
                except Exception:
                    cpu_pkg_temp = None

            if cpu_pkg_temp is not None:
                lbl_hero_temp.config(text=f"{int(round(cpu_pkg_temp))}")
                tjmax_delta = max(0.0, 100.0 - cpu_pkg_temp)
                lbl_hero_tjmax.config(text=f"TjMax Delta: {int(round(tjmax_delta))}°C Headroom")
                lbl_hero_badge.config(
                    text="STABLE" if cpu_pkg_temp < 80 else ("WARM" if cpu_pkg_temp < 90 else "THROTTLED"),
                    fg="#10b981" if cpu_pkg_temp < 80 else ("#f59e0b" if cpu_pkg_temp < 90 else "#ef4444")
                )
                load_fraction = min(1.0, max(0.15, cpu_pkg_temp / 100.0))
            else:
                lbl_hero_temp.config(text="--")
                lbl_hero_tjmax.config(text="TjMax Delta: N/A")
                lbl_hero_badge.config(text="ONLINE", fg="#10b981")
                load_fraction = 0.20

            lbl_hero_clock.config(text=f"{report.cpu.model[:28]} • {format_hz(report.cpu.max_clock_mhz)} Boost")
            bento_sparkline.update_history(load_fraction)

            # Probe fan speed
            fan_speed = None
            if hasattr(psutil, "sensors_fans"):
                try:
                    fmap = psutil.sensors_fans()
                    if fmap:
                        for f_entries in fmap.values():
                            for fe in f_entries:
                                if getattr(fe, "current", 0) > 0:
                                    fan_speed = fe.current
                                    break
                            if fan_speed:
                                break
                except Exception:
                    pass
            if fan_speed is not None:
                lbl_hero_fan.config(text=f"Fan: {fan_speed:,} RPM")
            else:
                lbl_hero_fan.config(text="Fan: N/A")

            # Bento Tile 1: Memory Allocation
            lbl_tmem_val.config(text=f"{format_bytes(report.memory.used_bytes)} / {format_bytes(report.memory.total_bytes)}")
            mem_pct = report.memory.percent / 100.0
            mem_bar_fill.place(x=0, y=0, relheight=1.0, relwidth=max(0.05, min(1.0, mem_pct)))

            # Bento Tile 2: SSD Health & TRIM
            has_storage_warning = any(w.category.lower() == "storage" for w in (report.warnings or []))
            if not report.storage.partitions:
                lbl_tssd_val.config(text="INCOMPLETE (N/A)", fg="#f59e0b")
            else:
                p0 = report.storage.partitions[0]
                free_pct = max(0, int(round((p0.free_bytes / max(1, p0.total_bytes)) * 100)))
                if has_storage_warning:
                    lbl_tssd_val.config(text=f"WARNING ({free_pct}% FREE)", fg="#f59e0b")
                else:
                    lbl_tssd_val.config(text=f"HEALTHY ({free_pct}% FREE)", fg="#10b981")

            # Update Purge Button with real calculated reclaimable bytes
            try:
                cs_dry = clean_storage(dry_run=True)
                f_str = cs_dry.get("freed_str")
                if f_str and f_str != "0 B":
                    btn_purge_action.set_text(f"PURGE {f_str}")
                else:
                    btn_purge_action.set_text("PURGE STORAGE")
            except Exception:
                btn_purge_action.set_text("PURGE STORAGE")

            def populate_tree(tree, rows):
                tree.delete(*tree.get_children())
                for idx, r in enumerate(rows):
                    tag = "even" if idx % 2 == 0 else "odd"
                    tree.insert("", tk.END, values=r, tags=(tag,))

            # Findings
            warn_rows = []
            if report.warnings:
                for w in report.warnings:
                    warn_rows.append((w.level, w.category, f"{w.title}: {w.description}"))
                w_cnt = len(report.warnings)
                lbl_findings_badge.config(
                    text=f"● {'INCOMPLETE • ' if status_text == 'INCOMPLETE' else ''}{w_cnt} NOTICE{'S' if w_cnt > 1 else ''}",
                    fg="#f59e0b"
                )
            elif status_text == "INCOMPLETE":
                warn_rows.append(("INFO", "Telemetry", "Critical hardware telemetry could not be read."))
                lbl_findings_badge.config(
                    text="● INCOMPLETE",
                    fg="#f59e0b"
                )
            else:
                warn_rows.append(("HEALTHY", "System", "All hardware components operating with optimal parameters."))
                lbl_findings_badge.config(
                    text="● HEALTHY (0 NOTICES)",
                    fg="#10b981"
                )
            populate_tree(tree_warn, warn_rows)

            # CPU & Motherboard
            cpu_rows = [
                ("Operating System", f"{report.system.os_name} (Build {report.system.os_build})"),
                ("Kernel & Architecture", f"{report.system.kernel} ({report.system.os_arch})"),
                ("Firmware Boot Mode", report.system.boot_mode),
                ("Processor (CPU)", report.cpu.model),
                ("Cores & Threads", f"{report.cpu.physical_cores} Physical Cores / {report.cpu.logical_cores} Threads"),
                ("Frequencies", f"Max: {format_hz(report.cpu.max_clock_mhz)} (Base: {format_hz(report.cpu.base_clock_mhz)})"),
                ("Cache Architecture", f"L2: {report.cpu.cache_l2} | L3: {report.cpu.cache_l3}"),
                ("Instruction Sets", ", ".join(report.cpu.features[:8])),
                ("Motherboard Vendor", report.motherboard.manufacturer),
                ("Motherboard Model", report.motherboard.product_name),
                ("Motherboard Serial", report.motherboard.serial_number or "N/A"),
                ("BIOS Firmware", f"{report.motherboard.bios_vendor} - v{report.motherboard.bios_version} ({report.motherboard.bios_release_date})"),
                ("Chassis Form Factor", report.motherboard.chassis_type),
                ("System Uptime", report.system.uptime_formatted),
            ]
            populate_tree(tree_cpu, cpu_rows)

            # RAM
            mem_rows = []
            if report.memory.modules:
                for m in report.memory.modules:
                    mem_rows.append((m.bank_label, m.capacity_formatted, m.memory_type, f"{m.speed_mhz} MHz", m.manufacturer, m.part_number))
            else:
                mem_rows.append(("System RAM", format_bytes(report.memory.total_bytes), "RAM", "Standard", "OEM", "N/A"))
            populate_tree(tree_mem, mem_rows)

            # GPU
            gpu_rows = []
            for g in report.gpu.devices:
                gpu_rows.append((g.name, g.vendor, g.vram_formatted, g.driver_version, g.resolution or "N/A"))
            populate_tree(tree_gpu, gpu_rows)

            # Storage
            storage_rows = []
            for d in report.storage.physical_disks:
                status_parts = [d.smart_status]
                if d.wear_percent is not None:
                    status_parts.append(f"Wear: {d.wear_percent}%")
                if d.temperature_c is not None:
                    status_parts.append(f"{d.temperature_c}°C")
                health_display = " • ".join(status_parts)
                storage_rows.append((f"[Physical] {d.model}", d.media_type, d.size_formatted, d.interface_type, health_display, "Physical Disk"))
            for p in report.storage.partitions:
                storage_rows.append((p.mountpoint, p.fstype, p.total_formatted, p.used_formatted, p.free_formatted, f"{p.percent}%"))
            populate_tree(tree_storage, storage_rows)

            # Security & Network
            tpm_details = (
                f"Spec: {report.security.tpm_version or '2.0'} - Hardware cryptography & BitLocker anchor"
                if report.security.tpm_present
                else "Not Detected (Disabled in BIOS or No TPM Hardware)"
            )
            sec_rows = [
                ("UEFI Secure Boot", "Enabled" if report.security.secure_boot else "Disabled", "Protects boot integrity against unauthorized bootloaders and rootkits"),
                ("TPM 2.0 Security", "Active" if report.security.tpm_present else "Not Detected", tpm_details),
                ("Hardware Virtualization", "Enabled" if report.security.virtualization_enabled else "Disabled", "Firmware virtualization enabled for WSL2, Hyper-V, Docker, and VMs")
            ]
            for iface in report.network.interfaces:
                if iface.is_up or iface.ipv4:
                    status = "CONNECTED" if iface.is_up else "DISCONNECTED"
                    ips = ", ".join(iface.ipv4) if iface.ipv4 else "No IPv4"
                    sec_rows.append((f"Net: {iface.name}", status, f"MAC: {iface.mac_address} | IP: {ips} | Speed: {iface.speed_mbps} Mbps"))
            populate_tree(tree_sec, sec_rows)

        def run_background_scan():
            try:
                rep = self.engine.run_full_scan()
                root.after(0, update_ui_with_report, rep)
            except Exception as ex:
                err_msg = str(ex)
                def on_error():
                    self._is_scanning = False
                    btn_scan.set_state(tk.NORMAL)
                    btn_scan.set_text("▶ RUN SCAN")
                    btn_overview_scan.set_state(tk.NORMAL)
                    btn_overview_scan.set_text("▶ RUN SCAN")
                    dial_health.update_value("ERR", 0.0, "FAILED")
                    lbl_subtitle.config(text=f"Scan error: {err_msg}")
                    messagebox.showerror("Scan Failed", f"Hardware diagnostic scan encountered an error:\n{err_msg}")
                root.after(0, on_error)

        def on_window_close():
            try:
                set_setting("window_geometry", root.geometry())
            except Exception:
                pass
            try:
                self.stress_engine.stop_test()
            except Exception:
                pass
            try:
                release_single_instance_lock()
            except Exception:
                pass
            try:
                root.destroy()
            except Exception:
                pass
            os._exit(0)

        root.protocol("WM_DELETE_WINDOW", on_window_close)

        # Double-click copy-to-clipboard on specification Treeviews
        def on_tree_double_click(event):
            widget = event.widget
            if not isinstance(widget, ttk.Treeview):
                return
            item_id = widget.identify_row(event.y)
            if not item_id:
                return
            vals = widget.item(item_id, "values")
            if not vals:
                return
            if len(vals) == 2:
                copied_text = str(vals[1])
            else:
                copied_text = " | ".join(str(v) for v in vals)

            if getattr(self, "anonymize_export", False):
                from hwscan.core.anonymizer import scrub_pii_text
                import socket
                copied_text = scrub_pii_text(copied_text)
                try:
                    hname = socket.gethostname()
                    if hname:
                        copied_text = copied_text.replace(hname, "DESKTOP-ANONYMIZED")
                except Exception:
                    pass

            root.clipboard_clear()
            root.clipboard_append(copied_text)
            orig_txt = lbl_subtitle.cget("text")
            lbl_subtitle.config(text=f"📋 Copied to clipboard: {copied_text[:60]}")
            root.after(2500, lambda: lbl_subtitle.config(text=orig_txt))

        for tree in themed_widgets["treeviews"]:
            tree.bind("<Double-1>", on_tree_double_click)

        # Productivity Hotkeys
        def _bind_tab_hotkey(key_num: int, tab_idx: int) -> None:
            root.bind(f"<Control-Key-{key_num}>", lambda _e: switch_tab(tab_idx))

        for num in range(1, min(9, len(tab_pages) + 1)):
            _bind_tab_hotkey(num, num - 1)

        root.bind("<F5>", lambda e: do_scan())
        root.bind("<Control-r>", lambda e: do_scan())
        root.bind("<Control-R>", lambda e: do_scan())

        def on_hotkey_stress(e):
            switch_tab(1)
            if self.stress_engine.is_running:
                stop_stress()
            else:
                start_stress()

        root.bind("<Control-t>", on_hotkey_stress)
        root.bind("<Control-T>", on_hotkey_stress)
        root.bind("<Control-s>", lambda e: do_export_html())
        root.bind("<Control-S>", lambda e: do_export_html())
        root.bind("<Escape>", lambda e: stop_stress() if self.stress_engine.is_running else None)

        # Prime initial instant metrics (<2ms, zero overhead)
        try:
            import socket
            hname = socket.gethostname()
            u = platform.uname()
            lbl_subtitle.config(text=f"Host: {hname} • OS: {u.system} {u.release} ({u.machine}) • Ready to audit")

            vm = psutil.virtual_memory()
            lbl_tmem_val.config(text=f"{vm.used / (1024**3):.1f} / {vm.total / (1024**3):.1f} GB")
            mem_bar_fill.place(x=0, y=0, relheight=1.0, relwidth=max(0.05, min(1.0, vm.percent / 100.0)))

            cpu_name = platform.processor() or u.processor or "CPU Package"
            lbl_hero_clock.config(text=f"{cpu_name} • System Standby")

            root_drive = os.path.splitdrive(os.path.abspath("."))[0] or "/"
            du = psutil.disk_usage(root_drive)
            free_pct = max(0, int(round((du.free / max(1, du.total)) * 100)))
            lbl_tssd_val.config(text=f"AWAITING SCAN ({free_pct}% FREE)")

            # Check for fan sensor availability
            has_fans = False
            if hasattr(psutil, "sensors_fans"):
                try:
                    fmap = psutil.sensors_fans()
                    has_fans = bool(fmap)
                except Exception:
                    pass
            if not has_fans:
                lbl_hero_fan.config(text="Fan: N/A")

            # Asynchronously calculate purgeable storage space without freezing UI
            def _prime_purge_calc():
                try:
                    p_res = clean_storage(dry_run=True)
                    p_str = p_res.get("freed_str")
                    if p_str and p_str != "0 B":
                        root.after(0, lambda: btn_purge_action.set_text(f"PURGE {p_str}"))
                except Exception:
                    pass
            threading.Thread(target=_prime_purge_calc, daemon=True).start()
        except Exception:
            pass

        # Apply initial dark theme
        apply_current_theme()
        root.mainloop()


def launch_gui(prefer_engine: str = "auto") -> None:
    """Convenience launcher for HardwareGauntletGUI."""
    _hide_standalone_console_if_double_clicked()
    enable_high_dpi_awareness()
    gui = HardwareGauntletGUI()
    gui.run(prefer_engine=prefer_engine)


if __name__ == "__main__":
    launch_gui()
