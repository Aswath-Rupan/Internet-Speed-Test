"""Floating draggable mini status bar shown in 'compact mode'."""

import tkinter as tk
from typing import Callable, List

from tooltip import Tooltip


class CompactBar:
    """Self-contained mini widget: labels, drag-to-move, right-click menu, theming."""

    def __init__(
        self,
        root: tk.Tk,
        theme: dict,
        on_expand: Callable[[], None],
        on_theme_toggle: Callable[[], None],
        on_test_now: Callable[[], None],
        on_pause_toggle: Callable[[], None],
    ):
        self.root = root
        self.theme = theme
        self._drag_origin = (0, 0)
        self._tooltips: List[Tooltip] = []

        self.frame = tk.Frame(root, bg=theme["compact_bg"],
                               highlightbackground=theme["compact_border"], highlightthickness=2)
        self.inner = tk.Frame(self.frame, bg=theme["compact_bg"])
        self.inner.pack(fill="both", expand=True, padx=8, pady=6)

        self.down_lbl = self._make_metric_label("⬇ --", theme["accent_down"])
        self.up_lbl = self._make_metric_label("⬆ --", theme["accent_up"])
        self.ping_lbl = self._make_metric_label("⚡ --", theme["accent_ping"])
        self.status_lbl = self._make_metric_label("", theme["text_secondary"])

        self.btn_frame = tk.Frame(self.inner, bg=theme["compact_bg"])
        self.btn_frame.pack(side="right")

        self.expand_btn = self._make_button("⬜", theme["text_muted"], on_expand, "Expand to full view")
        self.theme_btn = self._make_button("☀", theme["accent_ping"], on_theme_toggle, "Toggle light/dark mode")
        self.close_btn = self._make_button("✕", "#ff5555", root.destroy, "Close application", active_bg="#ff3333")

        draggable = (self.frame, self.inner, self.down_lbl, self.up_lbl, self.ping_lbl, self.status_lbl)
        for widget in draggable:
            widget.bind("<Button-1>", self._start_drag)
            widget.bind("<B1-Motion>", self._on_drag)
            widget.bind("<Button-3>", self._show_context_menu)

        self.menu = tk.Menu(root, tearoff=0, bg=theme["compact_btn_bg"], fg=theme["text_muted"],
                             activebackground=theme["btn_active"], activeforeground="white", font=("Segoe UI", 9))
        self.menu.add_command(label="🔄 Test Now", command=on_test_now)
        self.menu.add_command(label="⏸ Pause Auto-test", command=on_pause_toggle)
        self.menu.add_command(label="⬜ Expand", command=on_expand)
        self.menu.add_separator()
        self.menu.add_command(label="✕ Close", command=root.destroy)

    # ---------- construction helpers ----------

    def _make_metric_label(self, text: str, fg: str) -> tk.Label:
        lbl = tk.Label(self.inner, text=text, font=("Segoe UI", 10, "bold"), fg=fg, bg=self.theme["compact_bg"])
        lbl.pack(side="left", padx=(0, 14))
        return lbl

    def _make_button(self, text: str, fg: str, command: Callable[[], None], tooltip_text: str,
                      active_bg: str = None) -> tk.Button:
        btn = tk.Button(self.btn_frame, text=text, font=("Segoe UI", 8), bg=self.theme["compact_btn_bg"], fg=fg,
                         activebackground=active_bg or self.theme["btn_active"], bd=0, padx=4, pady=0,
                         cursor="hand2", command=command)
        btn.pack(side="left", padx=2)
        self._tooltips.append(Tooltip(btn, tooltip_text, self.theme))
        return btn

    # ---------- public API used by the main widget ----------

    def pack(self, **kwargs):
        self.frame.pack(**kwargs)

    def hide(self):
        self.frame.pack_forget()

    def set_values(self, download_text: str, upload_text: str, ping_text: str) -> None:
        self.down_lbl.config(text=f"⬇ {download_text}")
        self.up_lbl.config(text=f"⬆ {upload_text}")
        self.ping_lbl.config(text=f"⚡ {ping_text}")

    def set_status(self, text: str, fg: str) -> None:
        self.status_lbl.config(text=text, fg=fg)

    def set_theme_icon(self, is_dark: bool) -> None:
        self.theme_btn.config(text="☀" if is_dark else "🌙")

    def set_paused_state(self, is_paused: bool) -> None:
        label = "▶ Resume Auto-test" if is_paused else "⏸ Pause Auto-test"
        self.menu.entryconfig(1, label=label)

    def apply_theme(self, theme: dict) -> None:
        self.theme = theme
        self.frame.config(bg=theme["compact_bg"], highlightbackground=theme["compact_border"])
        self.inner.config(bg=theme["compact_bg"])
        self.down_lbl.config(fg=theme["accent_down"], bg=theme["compact_bg"])
        self.up_lbl.config(fg=theme["accent_up"], bg=theme["compact_bg"])
        self.ping_lbl.config(fg=theme["accent_ping"], bg=theme["compact_bg"])
        self.status_lbl.config(bg=theme["compact_bg"])
        self.btn_frame.config(bg=theme["compact_bg"])
        self.expand_btn.config(bg=theme["compact_btn_bg"], fg=theme["text_muted"], activebackground=theme["btn_active"])
        self.theme_btn.config(bg=theme["compact_btn_bg"], activebackground=theme["btn_active"])
        self.close_btn.config(bg=theme["compact_btn_bg"])
        self.menu.config(bg=theme["compact_btn_bg"], fg=theme["text_muted"], activebackground=theme["btn_active"])
        for tip in self._tooltips:
            tip.update_theme(theme)

    # ---------- dragging / context menu ----------

    def _start_drag(self, event):
        self._drag_origin = (event.x_root - self.root.winfo_x(), event.y_root - self.root.winfo_y())

    def _on_drag(self, event):
        x = event.x_root - self._drag_origin[0]
        y = event.y_root - self._drag_origin[1]
        self.root.geometry(f"+{x}+{y}")

    def _show_context_menu(self, event):
        self.menu.tk_popup(event.x_root, event.y_root)
