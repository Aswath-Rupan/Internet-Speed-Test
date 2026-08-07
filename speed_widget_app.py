"""Main window for the Internet Speed Meter widget.

This module is intentionally "thin": it builds the Tk widgets and wires
callbacks between them and the extracted components (SpeedGauge,
CompactBar, SessionLogger, network_utils, speed_test_logic). Drawing math,
CSV handling, and network probing all live elsewhere and can be tested
independently of this file.
"""

import sys
import os

# Redirect stdout and stderr to devnull to prevent 'fileno' errors in pyinstaller --noconsole mode
if sys.stdout is None:
    sys.stdout = open(os.devnull, 'w')
if sys.stderr is None:
    sys.stderr = open(os.devnull, 'w')

import datetime
import socket
import threading
import tkinter as tk
from tkinter import ttk

import speedtest

from compact_bar import CompactBar
from gauge import SpeedGauge
from models import Phase, Reading
from network_utils import NetworkStatus, check_network_status
from session_logger import SessionLogger
from speed_test_logic import run_speed_test, SpeedTestError
from theme import DARK_THEME, LIGHT_THEME
from tooltip import Tooltip  # noqa: F401  (re-exported for convenience / callers importing from here)

WINDOW_SIZE = "340x510"
COMPACT_SIZE = (400, 44)
COMPACT_MARGIN = 10
ANIMATION_INTERVAL_MS = 30

INTERVAL_OPTIONS = {
    "30 sec": 30, "1 min": 60, "2 min": 120,
    "5 min": 300, "10 min": 600, "15 min": 900,
}

STATUS_COLORS = {
    "info": "#00e5ff", "ping": "#ffb74d", "download": "#00e5ff",
    "upload": "#ab47bc", "success": "#4caf50", "warn": "#ff9800", "error": "#f44336",
}


class SpeedTestWidget:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.theme = DARK_THEME
        self.logger = SessionLogger()

        self.is_testing = False
        self.is_paused = False
        self.is_compact = False
        self.current_phase = Phase.IDLE
        self.refresh_interval = 60
        self.timer_id = None
        self._normal_geometry = None
        self.persistent_status_text = "Ready"
        self.persistent_status_color = self.theme["accent_down"]
        self._status_restore_timer_id = None

        self.average_limit = 5
        self.avg_menu = tk.Menu(self.root, tearoff=0, bg=self.theme["compact_btn_bg"], fg=self.theme["text_muted"],
                                 activebackground=self.theme["btn_active"], activeforeground="white", font=("Segoe UI", 9))

        self._configure_root()
        self._build_style()
        self._build_main_ui()
        self._build_compact_bar()

        self.root.bind("<Configure>", self._on_window_configure)

        self._animate()
        self.update_speed()

    # ---------- construction ----------

    def _configure_root(self):
        self.root.title("Internet Speed Meter")
        self.root.geometry(WINDOW_SIZE)
        self.root.resizable(True, True)
        self.root.configure(bg=self.theme["bg"])
        self.root.attributes("-topmost", True)

    def _build_style(self):
        self.style = ttk.Style()
        self.style.theme_use("default")
        self._apply_ttk_style()

    def _apply_ttk_style(self):
        t = self.theme
        self.style.configure("TFrame", background=t["bg"])
        self.style.configure("TLabel", foreground=t["text"], background=t["bg"], font=("Segoe UI", 10))
        self.style.configure("TButton", font=("Segoe UI", 9, "bold"), background=t["btn_bg"], foreground=t["text"])

    def _build_main_ui(self):
        # One container frame: compact-mode toggling is then a single pack/pack_forget
        # instead of remembering each child widget's original pack() arguments.
        self.main_frame = tk.Frame(self.root, bg=self.theme["bg"])
        self.main_frame.pack(fill="both", expand=True)

        self.title_label = tk.Label(self.main_frame, text="INTERNET SPEED METER", font=("Segoe UI", 11, "bold"),
                                     fg=self.theme["text_secondary"], bg=self.theme["bg"], pady=6)
        self.title_label.pack()

        self.gauge = SpeedGauge(self.main_frame, width=220, height=180, theme=self.theme)
        self.gauge.pack()

        self._build_metrics_frame()
        self._build_averages_frame()
        self._build_options_frame()
        self._build_button_frame()

        self.label_error = tk.Label(self.main_frame, text="Ready", font=("Segoe UI", 9),
                                     fg=self.theme["accent_down"], bg=self.theme["bg"])
        self.label_error.pack(pady=2)

    def _build_metrics_frame(self):
        t = self.theme
        frame = tk.Frame(self.main_frame, bg=t["card_bg"], bd=1, relief="solid")
        frame.pack(padx=16, pady=4, fill="x")
        for i in range(3):
            frame.columnconfigure(i, weight=1)
        self.metrics_frame = frame

        self.lbl_down_val, self.lbl_down_title = self._metric_cell(frame, 0, "⬇ Download", t["accent_down"])
        self.lbl_up_val, self.lbl_up_title = self._metric_cell(frame, 1, "⬆ Upload", t["accent_up"])
        self.lbl_ping_val, self.lbl_ping_title = self._metric_cell(frame, 2, "⚡ Ping (ms)", t["accent_ping"])

    def _metric_cell(self, parent, col, title, color, value_font=("Segoe UI", 11, "bold")):
        val = tk.Label(parent, text="--", font=value_font, fg=color, bg=self.theme["card_bg"])
        val.grid(row=0, column=col, pady=(4, 0))
        lbl = tk.Label(parent, text=title, font=("Segoe UI", 7), fg=self.theme["text_secondary"], bg=self.theme["card_bg"])
        lbl.grid(row=1, column=col, pady=(0, 4))
        return val, lbl

    def _build_averages_frame(self):
        t = self.theme
        frame = tk.Frame(self.main_frame, bg=t["card_bg"], bd=1, relief="solid")
        frame.pack(padx=16, pady=4, fill="x")
        self.avg_frame = frame

        self.lbl_avg_title = tk.Label(frame, text="📊 Session Averages", font=("Segoe UI", 8, "bold"),
                                       fg=t["text_secondary"], bg=t["card_bg"])
        self.lbl_avg_title.pack(anchor="w", padx=8, pady=(4, 2))

        box = tk.Frame(frame, bg=t["card_bg"])
        box.pack(fill="x", padx=4, pady=(0, 4))
        for i in range(3):
            box.columnconfigure(i, weight=1)
        self.avg_box = box

        self.lbl_avg_down, self.lbl_avg_down_title = self._metric_cell(
            box, 0, "Avg Down", t["accent_down"], value_font=("Segoe UI", 10, "bold"))
        self.lbl_avg_up, self.lbl_avg_up_title = self._metric_cell(
            box, 1, "Avg Up", t["accent_up"], value_font=("Segoe UI", 10, "bold"))
        self.lbl_avg_ping, self.lbl_avg_ping_title = self._metric_cell(
            box, 2, "Avg Ping", t["accent_ping"], value_font=("Segoe UI", 10, "bold"))

        # Bind click event to show average configuration menu
        widgets = [
            frame, self.lbl_avg_title, box,
            self.lbl_avg_down, self.lbl_avg_down_title,
            self.lbl_avg_up, self.lbl_avg_up_title,
            self.lbl_avg_ping, self.lbl_avg_ping_title
        ]
        for w in widgets:
            w.bind("<Button-1>", self._show_avg_menu)
            w.config(cursor="hand2")

    def _build_options_frame(self):
        t = self.theme
        frame = tk.Frame(self.main_frame, bg=t["bg"])
        frame.pack(pady=4)
        self.options_frame = frame

        tk.Label(frame, text="⏱ Interval:", font=("Segoe UI", 8, "bold"), fg=t["text_secondary"],
                 bg=t["bg"]).pack(side="left", padx=(0, 4))

        self.combo_interval = ttk.Combobox(frame, values=list(INTERVAL_OPTIONS.keys()),
                                            state="readonly", width=7, font=("Segoe UI", 8))
        self.combo_interval.set("1 min")
        self.combo_interval.pack(side="left")
        self.combo_interval.bind("<<ComboboxSelected>>", self._on_interval_changed)

        self.topmost_var = tk.BooleanVar(value=True)
        self.chk_topmost = tk.Checkbutton(
            frame, text="📌 Pin on Top", variable=self.topmost_var, command=self._toggle_topmost,
            font=("Segoe UI", 8, "bold"), fg=t["text_muted"], bg=t["bg"], selectcolor=t["select_color"],
            activebackground=t["bg"], activeforeground=t["text"], cursor="hand2",
        )
        self.chk_topmost.pack(side="left", padx=(8, 0))

        self.btn_theme = tk.Button(
            frame, text="☀", font=("Segoe UI", 9, "bold"), bg=t["btn_bg"], fg=t["accent_ping"],
            activebackground=t["btn_active"], activeforeground=t["accent_ping"], bd=0, padx=6, pady=0,
            cursor="hand2", command=self.toggle_theme,
        )
        self.btn_theme.pack(side="left", padx=(8, 0))

    def _build_button_frame(self):
        t = self.theme
        frame = tk.Frame(self.main_frame, bg=t["bg"])
        frame.pack(pady=4)
        self.btn_frame = frame

        self.btn_refresh = tk.Button(frame, text="🔄 Test Now", font=("Segoe UI", 9, "bold"), bg="#00b0ff",
                                      fg="white", activebackground="#0081cb", activeforeground="white", bd=0,
                                      padx=8, pady=4, cursor="hand2", command=self.update_speed)
        self.btn_refresh.pack(side="left", padx=4)

        self.btn_pause = tk.Button(frame, text="⏸ Pause", font=("Segoe UI", 9), bg=t["btn_bg"],
                                    fg=t["text_muted"], activebackground=t["btn_active"], activeforeground="white",
                                    bd=0, padx=8, pady=4, cursor="hand2", command=self.toggle_pause)
        self.btn_pause.pack(side="left", padx=4)

        self.btn_export = tk.Button(frame, text="📁 Export CSV", font=("Segoe UI", 9), bg=t["btn_bg"],
                                     fg=t["text_muted"], activebackground=t["btn_active"], activeforeground="white",
                                     bd=0, padx=8, pady=4, cursor="hand2", command=self._export_csv)
        self.btn_export.pack(side="left", padx=4)

        self.btn_compact = tk.Button(frame, text="🔲 Mini", font=("Segoe UI", 9), bg=t["btn_bg"],
                                      fg=t["text_muted"], activebackground=t["btn_active"], activeforeground="white",
                                      bd=0, padx=8, pady=4, cursor="hand2", command=self.toggle_compact_mode)
        self.btn_compact.pack(side="left", padx=4)

    def _build_compact_bar(self):
        self.compact_bar = CompactBar(
            self.root, self.theme,
            on_expand=self.toggle_compact_mode,
            on_theme_toggle=self.toggle_theme,
            on_test_now=self.update_speed,
            on_pause_toggle=self.toggle_pause,
        )

    # ---------- speed test orchestration ----------

    def update_speed(self):
        if self.is_testing:
            return
        self.is_testing = True
        self.btn_refresh.config(state="disabled", text="⏳ Testing...")
        self._set_status("Connecting to Speedtest...", key="info")
        if self.is_compact:
            self.compact_bar.set_status("⏳ Testing...", STATUS_COLORS["info"])

        threading.Thread(target=self._run_test, daemon=True).start()

    def _run_test(self):
        timestamp = datetime.datetime.now().strftime("%d-%m-%Y %H:%M:%S")

        net_status = check_network_status()
        if net_status != NetworkStatus.ONLINE:
            self.root.after(0, self._handle_network_error, timestamp, net_status)
            return

        try:
            download, upload, ping = run_speed_test(
                on_progress=lambda phase, speed: self.root.after(0, self._on_live_progress, phase, speed),
                on_phase=lambda phase: self.root.after(0, self._on_phase_change, phase),
            )
            self.root.after(0, self._on_success, timestamp, download, upload, ping)
        except (SpeedTestError, speedtest.ConfigRetrievalError, speedtest.NoMatchedServers, socket.error, OSError):
            recheck = check_network_status()
            if recheck != NetworkStatus.ONLINE:
                self.root.after(0, self._handle_network_error, timestamp, recheck)
            else:
                self.root.after(0, self._on_error, timestamp, "Server Error", "❌ Speedtest server error (Try again)")
        except Exception as exc:
            import traceback
            print(f"Unexpected exception during speed test: {type(exc).__name__}: {exc}")
            traceback.print_exc()
            recheck = check_network_status()
            if recheck != NetworkStatus.ONLINE:
                self.root.after(0, self._handle_network_error, timestamp, recheck)
            else:
                self.root.after(0, self._on_error, timestamp, "Server Error", "❌ Speedtest server error (Try again)")

    def _handle_network_error(self, timestamp, status: NetworkStatus):
        message = {
            NetworkStatus.DISCONNECTED: "❌ No Wi-Fi / Ethernet connection",
            NetworkStatus.NO_INTERNET: "❌ Connected to Wi-Fi, but internet is paused or offline",
        }.get(status, "❌ Network error")
        self._on_error(timestamp, status.value.replace("_", " ").title(), message)

    def _on_phase_change(self, phase: str):
        self.current_phase = Phase(phase)
        self.gauge.is_live = self.current_phase in (Phase.DOWNLOAD, Phase.UPLOAD)

        labels = {
            Phase.PING: ("🔍 Measuring Ping & Server...", STATUS_COLORS["ping"], "🔍 Ping..."),
            Phase.DOWNLOAD: ("⬇ Measuring Download Speed...", STATUS_COLORS["download"], "⬇ Testing..."),
            Phase.UPLOAD: ("⬆ Measuring Upload Speed...", STATUS_COLORS["upload"], "⬆ Testing..."),
        }
        phase_info = labels.get(self.current_phase)
        if phase_info:
            full_text, color, compact_text = phase_info
            self._set_status(full_text, color_hex=color)
            if self.is_compact:
                self.compact_bar.set_status(compact_text, color)

    def _on_live_progress(self, phase: str, speed: float):
        self.gauge.set_target(speed)
        if phase == Phase.DOWNLOAD:
            self.lbl_down_val.config(text=f"{speed:.1f}")
            if self.is_compact:
                self.compact_bar.down_lbl.config(text=f"⬇ {speed:.1f}")
        elif phase == Phase.UPLOAD:
            self.lbl_up_val.config(text=f"{speed:.1f}")
            if self.is_compact:
                self.compact_bar.up_lbl.config(text=f"⬆ {speed:.1f}")

    def _on_success(self, timestamp, download, upload, ping):
        self.current_phase = Phase.COMPLETE
        self.gauge.is_live = False
        self.gauge.set_target(download)

        self.lbl_down_val.config(text=f"{download:.1f}")
        self.lbl_up_val.config(text=f"{upload:.1f}")
        self.lbl_ping_val.config(text=f"{int(ping)}")
        self._set_status(f"Updated: {timestamp.split()[1]}", color_hex=self.theme["text_secondary"])

        if self.is_compact:
            self.compact_bar.set_values(f"{download:.1f}", f"{upload:.1f}", f"{int(ping)}")
            self.compact_bar.set_status(f"✓ {timestamp.split()[1]}", STATUS_COLORS["success"])

        self.logger.add(Reading(timestamp, download, upload, ping, status="OK"))
        self._update_averages_display()
        self._finish_test_cycle()

    def _on_error(self, timestamp, status: str, message: str):
        self.current_phase = Phase.IDLE
        self.gauge.is_live = False
        self._set_status(message, color_hex=STATUS_COLORS["warn"])
        if self.is_compact:
            self.compact_bar.set_status("❌ Error", STATUS_COLORS["warn"])

        self.logger.add(Reading(timestamp, 0, 0, 0, status=status))
        self._finish_test_cycle()

    def _finish_test_cycle(self):
        self.is_testing = False
        self.btn_refresh.config(state="normal", text="🔄 Test Now")
        if self.timer_id:
            self.root.after_cancel(self.timer_id)
            self.timer_id = None
        if not self.is_paused:
            self.timer_id = self.root.after(self.refresh_interval * 1000, self.update_speed)

    def _update_averages_display(self):
        avg = self.logger.averages(limit=self.average_limit)
        label_map = {
            5: "Last 5",
            10: "Last 10",
            30: "Last 30",
            60: "Last 60",
            None: "Session"
        }
        name = label_map.get(self.average_limit, "Session")
        if not avg:
            self.lbl_avg_title.config(text=f"📊 Averages ({name})")
            self.lbl_avg_down.config(text="--")
            self.lbl_avg_up.config(text="--")
            self.lbl_avg_ping.config(text="--")
            return
        noun = "test" if avg["count"] == 1 else "tests"
        self.lbl_avg_title.config(text=f"📊 Averages ({name}: {avg['count']} {noun})")
        self.lbl_avg_down.config(text=f"{avg['download']:.1f}")
        self.lbl_avg_up.config(text=f"{avg['upload']:.1f}")
        self.lbl_avg_ping.config(text=f"{int(avg['ping'])}")

    def _set_status(self, text: str, key: str = None, color_hex: str = None):
        color = color_hex or STATUS_COLORS.get(key, self.theme["text"])
        self.persistent_status_text = text
        self.persistent_status_color = color
        if self._status_restore_timer_id:
            self.root.after_cancel(self._status_restore_timer_id)
            self._status_restore_timer_id = None
        self.label_error.config(text=text, fg=color)

    def _set_temporary_status(self, text: str, key: str = None, color_hex: str = None, duration_ms: int = 3000):
        if self._status_restore_timer_id:
            self.root.after_cancel(self._status_restore_timer_id)
            self._status_restore_timer_id = None
        color = color_hex or STATUS_COLORS.get(key, self.theme["text"])
        self.label_error.config(text=text, fg=color)
        self._status_restore_timer_id = self.root.after(duration_ms, self._restore_persistent_status)

    def _restore_persistent_status(self):
        self._status_restore_timer_id = None
        color = self.persistent_status_color or self.theme["text"]
        self.label_error.config(text=self.persistent_status_text, fg=color)

    # ---------- options ----------

    def _toggle_topmost(self):
        is_top = self.topmost_var.get()
        self.root.attributes("-topmost", is_top)
        self._set_temporary_status(f"📌 Pin on top {'enabled' if is_top else 'disabled'}", key="info")

    def _on_interval_changed(self, _event=None):
        selected = self.combo_interval.get()
        if selected not in INTERVAL_OPTIONS:
            return
        self.refresh_interval = INTERVAL_OPTIONS[selected]
        if not self.is_testing and self.timer_id:
            self.root.after_cancel(self.timer_id)
            self.timer_id = None
        if not self.is_testing and not self.is_paused:
            self.timer_id = self.root.after(self.refresh_interval * 1000, self.update_speed)
        self._set_temporary_status(f"⏱ Auto-test set to {selected}", key="info")

    def toggle_pause(self):
        self.is_paused = not self.is_paused
        if self.is_paused:
            self.btn_pause.config(text="▶ Resume")
            self._set_status("Auto-test paused", key="warn")
            if self.timer_id:
                self.root.after_cancel(self.timer_id)
                self.timer_id = None
        else:
            self.btn_pause.config(text="⏸ Pause")
            self._set_temporary_status("Auto-test resumed", key="info")
            if not self.is_testing:
                self.timer_id = self.root.after(self.refresh_interval * 1000, self.update_speed)
        self.compact_bar.set_paused_state(self.is_paused)

    def _show_avg_menu(self, event):
        self._populate_avg_menu()
        self.avg_menu.tk_popup(event.x_root, event.y_root)

    def _populate_avg_menu(self):
        self.avg_menu.delete(0, "end")
        options = [
            ("Last 5 readings", 5),
            ("Last 10 readings", 10),
            ("Last 30 readings", 30),
            ("Last 60 readings", 60),
            ("All readings in session", None)
        ]
        for label, val in options:
            self._add_avg_menu_item(label, val)

    def _add_avg_menu_item(self, label, val):
        is_selected = (self.average_limit == val)
        prefix = "✓ " if is_selected else "  "
        self.avg_menu.add_command(
            label=f"{prefix}{label}",
            command=lambda: self._set_average_limit(val)
        )

    def _set_average_limit(self, val):
        self.average_limit = val
        self._update_averages_display()
        label_map = {
            5: "Last 5 readings",
            10: "Last 10 readings",
            30: "Last 30 readings",
            60: "Last 60 readings",
            None: "All readings"
        }
        name = label_map.get(val, "All readings")
        self._set_temporary_status(f"📊 Averaging set to {name}", key="info")

    def _export_csv(self):
        try:
            filename = self.logger.export_csv()
        except ValueError:
            self._set_temporary_status("⚠️ No readings to export yet.", key="warn")
            return
        self._set_temporary_status(f"✅ Saved: {filename}", key="success")
        try:
            os.startfile(filename)  # type: ignore[attr-defined]
        except AttributeError:
            pass  # os.startfile only exists on Windows
        except OSError:
            pass

    # ---------- animation ----------

    def _animate(self):
        self.gauge.tick()
        self.root.after(ANIMATION_INTERVAL_MS, self._animate)

    # ---------- compact mode ----------

    def toggle_compact_mode(self):
        if self.is_compact:
            self._exit_compact_mode()
        else:
            self._enter_compact_mode()

    def _enter_compact_mode(self):
        self.is_compact = True
        self._normal_geometry = self.root.geometry()
        self.main_frame.pack_forget()

        self.compact_bar.set_values(self.lbl_down_val.cget("text"), self.lbl_up_val.cget("text"),
                                     self.lbl_ping_val.cget("text"))
        self.compact_bar.set_status("⏳ Testing..." if self.is_testing else "", STATUS_COLORS["info"])
        self.compact_bar.pack(fill="both", expand=True)

        w, h = COMPACT_SIZE
        x, y = self._bottom_right_corner(w, h)
        self.root.geometry(f"{w}x{h}+{x}+{y}")
        self.root.overrideredirect(True)  # borderless floating look
        self.root.attributes("-topmost", True)

    def _exit_compact_mode(self):
        self.is_compact = False
        self.compact_bar.hide()
        self.root.overrideredirect(False)
        self.root.attributes("-topmost", self.topmost_var.get())
        self.main_frame.pack(fill="both", expand=True)
        self.root.geometry(self._normal_geometry or WINDOW_SIZE)

    def _bottom_right_corner(self, w: int, h: int):
        """Best-effort placement above the Windows taskbar; falls back elsewhere."""
        margin = COMPACT_MARGIN
        try:
            import ctypes
            from ctypes import wintypes
            rect = wintypes.RECT()
            ctypes.windll.user32.SystemParametersInfoW(48, 0, ctypes.byref(rect), 0)  # SPI_GETWORKAREA
            work_right, work_bottom = rect.right, rect.bottom
        except (ImportError, AttributeError, OSError):
            work_right = self.root.winfo_screenwidth()
            work_bottom = self.root.winfo_screenheight() - 48
        return work_right - w - margin, work_bottom - h - margin

    def _on_window_configure(self, event):
        """Intercept the OS maximize button and enter compact mode instead."""
        if event.widget is self.root and not self.is_compact and self.root.state() == "zoomed":
            self.root.state("normal")
            self.root.after(10, self._enter_compact_mode)

    # ---------- theme ----------

    def toggle_theme(self):
        self.theme = LIGHT_THEME if self.theme is DARK_THEME else DARK_THEME
        is_dark = self.theme is DARK_THEME
        self.btn_theme.config(text="☀" if is_dark else "🌙")
        self.compact_bar.set_theme_icon(is_dark=is_dark)
        self._apply_theme()

    def _apply_theme(self):
        t = self.theme
        self.root.configure(bg=t["bg"])
        self._apply_ttk_style()

        self.main_frame.config(bg=t["bg"])
        self.title_label.config(fg=t["text_secondary"], bg=t["bg"])
        self.gauge.set_theme(t)

        self.metrics_frame.config(bg=t["card_bg"])
        self.avg_frame.config(bg=t["card_bg"])
        self.avg_box.config(bg=t["card_bg"])
        self.lbl_avg_title.config(fg=t["text_secondary"], bg=t["card_bg"])

        for val, lbl, color in (
            (self.lbl_down_val, self.lbl_down_title, t["accent_down"]),
            (self.lbl_up_val, self.lbl_up_title, t["accent_up"]),
            (self.lbl_ping_val, self.lbl_ping_title, t["accent_ping"]),
            (self.lbl_avg_down, self.lbl_avg_down_title, t["accent_down"]),
            (self.lbl_avg_up, self.lbl_avg_up_title, t["accent_up"]),
            (self.lbl_avg_ping, self.lbl_avg_ping_title, t["accent_ping"]),
        ):
            val.config(fg=color, bg=t["card_bg"])
            lbl.config(fg=t["text_secondary"], bg=t["card_bg"])

        self.options_frame.config(bg=t["bg"])
        self.chk_topmost.config(fg=t["text_muted"], bg=t["bg"], selectcolor=t["select_color"],
                                 activebackground=t["bg"], activeforeground=t["text"])
        self.btn_theme.config(bg=t["btn_bg"], activebackground=t["btn_active"])

        self.btn_frame.config(bg=t["bg"])
        is_dark = t is DARK_THEME
        self.btn_refresh.config(bg="#00b0ff" if is_dark else "#0097a7",
                                 activebackground="#0081cb" if is_dark else "#00796b")
        self.btn_pause.config(bg=t["btn_bg"], fg=t["text_muted"], activebackground=t["btn_active"])
        self.btn_export.config(bg=t["btn_bg"], fg=t["text_muted"], activebackground=t["btn_active"])
        self.btn_compact.config(bg=t["btn_bg"], fg=t["text_muted"], activebackground=t["btn_active"])

        self.label_error.config(bg=t["bg"])
        self.avg_menu.config(bg=t["compact_btn_bg"], fg=t["text_muted"], activebackground=t["btn_active"])
        self.compact_bar.apply_theme(t)


if __name__ == "__main__":
    root = tk.Tk()
    app = SpeedTestWidget(root)
    root.mainloop()
