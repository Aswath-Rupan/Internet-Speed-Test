"""Animated speedometer gauge, drawn on its own tkinter Canvas.

Separated from the main widget so the drawing/animation math can be reasoned
about (and tested) independently of window layout, theming toggles, etc.
"""

import math
import random
import tkinter as tk

GAUGE_START_ANGLE_DEG = 225
GAUGE_SWEEP_DEG = 270
TICKS = (0, 0.25, 0.5, 0.75, 1.0)
SCALE_STEPS_MBPS = (10.0, 50.0, 100.0, 500.0, 1000.0)

ANIMATION_INTERVAL_MS = 30
SPRING_FACTOR = 0.18          # how quickly the needle eases toward its target
SETTLE_THRESHOLD = 0.05       # snap to target once this close
LIVE_JITTER_FRACTION = 0.03   # +/- jitter applied while a transfer is in progress


class SpeedGauge:
    """Owns a Canvas and renders/animates a needle gauge in Mbps."""

    def __init__(self, parent: tk.Widget, width: int, height: int, theme: dict):
        self.canvas = tk.Canvas(parent, width=width, height=height, bg=theme["bg"], highlightthickness=0)
        self.width = width
        self.height = height
        self.theme = theme

        self.current_value = 0.0
        self.target_value = 0.0
        self.max_scale = SCALE_STEPS_MBPS[2]  # 100 Mbps default, matches original behavior
        self.is_live = False  # True while DOWNLOAD/UPLOAD is actively streaming (adds jitter)

    def pack(self, **kwargs):
        self.canvas.pack(**kwargs)

    def set_theme(self, theme: dict) -> None:
        self.theme = theme
        self.canvas.config(bg=theme["bg"])

    def set_target(self, value: float) -> None:
        self.target_value = value
        self.max_scale = next((step for step in SCALE_STEPS_MBPS if value <= step), SCALE_STEPS_MBPS[-1])

    def tick(self) -> None:
        """Advance one animation frame and redraw. Caller is responsible for scheduling this."""
        diff = self.target_value - self.current_value
        if self.is_live and self.target_value > 0:
            jitter = (random.random() - 0.5) * (self.target_value * LIVE_JITTER_FRACTION)
            diff = max(0.0, self.target_value + jitter) - self.current_value

        if abs(diff) <= SETTLE_THRESHOLD:
            self.current_value = self.target_value
        else:
            self.current_value += diff * SPRING_FACTOR

        self._draw(self.current_value)

    def _draw(self, val: float) -> None:
        t = self.theme
        c = self.canvas
        c.delete("all")
        cx, cy, r = self.width // 2, 95, 65

        c.create_arc(cx - r, cy - r, cx + r, cy + r, start=GAUGE_START_ANGLE_DEG,
                     extent=-GAUGE_SWEEP_DEG, style="arc", width=12, outline=t["gauge_track"])

        fraction = min(max(val, 0.0), self.max_scale) / self.max_scale
        filled_extent = -(fraction * GAUGE_SWEEP_DEG)
        if abs(filled_extent) > 0.1:
            c.create_arc(cx - r, cy - r, cx + r, cy + r, start=GAUGE_START_ANGLE_DEG,
                         extent=filled_extent, style="arc", width=12, outline=t["accent_down"])

        for tick in TICKS:
            angle = math.radians(GAUGE_START_ANGLE_DEG - tick * GAUGE_SWEEP_DEG)
            x1, y1 = cx + (r + 8) * math.cos(angle), cy - (r + 8) * math.sin(angle)
            x2, y2 = cx + (r - 2) * math.cos(angle), cy - (r - 2) * math.sin(angle)
            c.create_line(x1, y1, x2, y2, fill=t["gauge_tick"], width=2)

            lx, ly = cx + (r + 18) * math.cos(angle), cy - (r + 18) * math.sin(angle)
            label = int(tick * self.max_scale) if self.max_scale >= 1 else round(tick * self.max_scale, 1)
            c.create_text(lx, ly, text=str(label), font=("Segoe UI", 7), fill=t["text_secondary"])

        needle_angle = math.radians(GAUGE_START_ANGLE_DEG - fraction * GAUGE_SWEEP_DEG)
        needle_len = r - 10
        nx = cx + needle_len * math.cos(needle_angle)
        ny = cy - needle_len * math.sin(needle_angle)
        c.create_line(cx, cy, nx, ny, fill=t["needle"], width=3, capstyle="round")
        c.create_oval(cx - 6, cy - 6, cx + 6, cy + 6, fill=t["needle_center"], outline=t["needle"], width=2)

        c.create_text(cx, cy + 26, text=f"{val:.1f}", font=("Segoe UI", 20, "bold"), fill=t["text"])
        c.create_text(cx, cy + 46, text="Mbps", font=("Segoe UI", 9, "bold"), fill=t["text_secondary"])
