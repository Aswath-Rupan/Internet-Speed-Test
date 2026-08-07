"""Minimal hover tooltip for tkinter widgets."""

import tkinter as tk
from typing import Optional


class Tooltip:
    def __init__(self, widget: tk.Widget, text: str, theme: dict):
        self.widget = widget
        self.text = text
        self.theme = theme
        self._window: Optional[tk.Toplevel] = None
        widget.bind("<Enter>", self._show)
        widget.bind("<Leave>", self._hide)

    def update_theme(self, theme: dict) -> None:
        self.theme = theme

    def _show(self, _event=None):
        if self._window:
            return
        x = self.widget.winfo_rootx() + self.widget.winfo_width() // 2
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        self._window = tk.Toplevel(self.widget)
        self._window.wm_overrideredirect(True)
        self._window.wm_attributes("-topmost", True)
        self._window.wm_geometry(f"+{x}+{y}")
        tk.Label(
            self._window, text=self.text, font=("Segoe UI", 8),
            fg=self.theme["tooltip_fg"], bg=self.theme["tooltip_bg"],
            relief="solid", borderwidth=1, padx=6, pady=2,
        ).pack()

    def _hide(self, _event=None):
        if self._window:
            self._window.destroy()
            self._window = None
