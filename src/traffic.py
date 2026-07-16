"""
Real-time traffic monitor — line-chart popup (Toplevel).
Follows the main window's theme (dark / light).

Uses psutil to read bytes sent / received on the USB adapter.
Samples every second, draws a scrolling graph of last 60 points.
"""

import threading
import time as _time
import tkinter as tk
from collections import deque

# Try psutil, fall back gracefully
try:
    import psutil
    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False


# =========================================================================
#  Traffic Monitor Window
# =========================================================================
class TrafficMonitor(tk.Toplevel):
    WIDTH = 420; HEIGHT = 260
    MAX_POINTS = 60          # 60 seconds visible
    SAMPLE_INTERVAL = 1.0    # seconds

    def __init__(self, parent, adapter_name: str, theme_colors: dict):
        super().__init__(parent)
        self.title("Traffic Monitor")
        self.geometry(f"{self.WIDTH}x{self.HEIGHT}")
        self.minsize(300, 200)
        self.resizable(True, True)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self._adapter = adapter_name
        self._theme = theme_colors                # dict with bg, card, text, text_dim, green, blue, accent
        self._running = True

        # Data buffers  (timestamp, bytes_per_sec)
        self._rx_data = deque(maxlen=self.MAX_POINTS)
        self._tx_data = deque(maxlen=self.MAX_POINTS)
        self._timestamps = deque(maxlen=self.MAX_POINTS)

        # Previous counters for delta calculation
        self._prev_rx = 0
        self._prev_tx = 0
        self._prev_time = _time.time()

        self._init_counters()

        # Build UI
        self.configure(bg=self._theme["bg"])
        self._build()
        self.bind("<Configure>", self._on_resize)

        # Start polling
        self._poll_thread = threading.Thread(target=self._poll_loop, daemon=True)
        self._poll_thread.start()

    # ------------------------------------------------------------------
    #  UI
    # ------------------------------------------------------------------
    def _build(self):
        t = self._theme

        # Title bar
        bar = tk.Frame(self, bg=t["bg"])
        bar.pack(fill=tk.X, padx=14, pady=(10, 0))
        tk.Label(bar, text="Traffic Monitor", font=("Segoe UI", 11, "bold"),
                 fg=t["text"], bg=t["bg"]).pack(side=tk.LEFT)
        self._speed_lbl = tk.Label(bar, text="0 B/s | 0 B/s", font=("Segoe UI", 9),
                                    fg=t["text_dim"], bg=t["bg"])
        self._speed_lbl.pack(side=tk.RIGHT)

        # Legend
        leg = tk.Frame(self, bg=t["bg"])
        leg.pack(fill=tk.X, padx=14, pady=(2, 4))
        tk.Label(leg, text=" \u25CF", fg=t["green"], bg=t["bg"],
                 font=("Segoe UI", 8)).pack(side=tk.LEFT)
        tk.Label(leg, text="Download  ", fg=t["text_dim"], bg=t["bg"],
                 font=("Segoe UI", 8)).pack(side=tk.LEFT)
        tk.Label(leg, text=" \u25CF", fg=t["blue"], bg=t["bg"],
                 font=("Segoe UI", 8)).pack(side=tk.LEFT)
        tk.Label(leg, text="Upload", fg=t["text_dim"], bg=t["bg"],
                 font=("Segoe UI", 8)).pack(side=tk.LEFT)

        # Canvas for the graph
        self._canvas = tk.Canvas(self, bg=t["card"], highlightthickness=0)
        self._canvas.pack(fill=tk.BOTH, expand=True, padx=12, pady=(2, 12))

    def _on_resize(self, event):
        if hasattr(self, "_canvas"):
            self._draw()

    # ------------------------------------------------------------------
    #  Data collection
    # ------------------------------------------------------------------
    def _init_counters(self):
        if not HAS_PSUTIL:
            return
        try:
            stats = psutil.net_io_counters(pernic=True)
            for name, s in stats.items():
                if self._adapter.lower() in name.lower():
                    self._prev_rx = s.bytes_recv
                    self._prev_tx = s.bytes_sent
                    self._prev_time = _time.time()
                    return
        except Exception:
            pass

    def _poll_loop(self):
        """Background thread: sample every second."""
        while self._running:
            try:
                self._sample()
            except Exception:
                pass
            _time.sleep(self.SAMPLE_INTERVAL)

    def _sample(self):
        if not HAS_PSUTIL:
            return
        now = _time.time()
        try:
            stats = psutil.net_io_counters(pernic=True)
            for name, s in stats.items():
                if self._adapter.lower() in name.lower():
                    rx = s.bytes_recv
                    tx = s.bytes_sent
                    dt = now - self._prev_time
                    if dt > 0 and self._prev_rx > 0:
                        rx_bps = (rx - self._prev_rx) / dt
                        tx_bps = (tx - self._prev_tx) / dt
                        self._rx_data.append(max(0, rx_bps))
                        self._tx_data.append(max(0, tx_bps))
                        self._timestamps.append(now)
                    self._prev_rx = rx
                    self._prev_tx = tx
                    self._prev_time = now
                    break
        except Exception:
            pass

        # Update UI (on main thread)
        try:
            self.after(0, self._draw)
        except Exception:
            pass

    # ------------------------------------------------------------------
    #  Drawing
    # ------------------------------------------------------------------
    def _draw(self):
        cv = self._canvas
        if not cv.winfo_exists():
            return
        cv.delete("all")

        t = self._theme
        w = cv.winfo_width() or self.WIDTH
        h = cv.winfo_height() or 200

        if w < 40 or h < 40:
            return

        # Margins
        ml, mr, mt, mb = 40, 8, 10, 22
        gw = w - ml - mr
        gh = h - mt - mb
        if gw <= 0 or gh <= 0:
            return

        # Grid lines
        for i in range(5):
            y = mt + gh * i / 4
            cv.create_line(ml, y, ml + gw, y, fill=t["border"], dash=(2, 4))

        # Y-axis labels (speed)
        max_val = 1
        if self._rx_data:
            max_val = max(max(self._rx_data), max(self._tx_data), 1)
        # Round up to nice number
        if max_val < 1024:
            unit = "B/s"
            scale = 1
        elif max_val < 1024 * 1024:
            unit = "KB/s"
            scale = 1024
        else:
            unit = "MB/s"
            scale = 1024 * 1024

        for i in range(5):
            val = max_val * (4 - i) / 4 / scale
            y = mt + gh * i / 4
            cv.create_text(ml - 4, y, text=f"{val:.0f}", anchor=tk.E,
                           fill=t["text_dim"], font=("Consolas", 7))

        cv.create_text(ml + gw // 2, h - 4, text=unit, anchor=tk.S,
                       fill=t["text_dim"], font=("Consolas", 7))

        # Build point arrays
        n = len(self._timestamps)
        if n < 2:
            # Draw labels
            cv.create_text(w // 2, h // 2, text="Collecting data...",
                           fill=t["text_dim"], font=("Segoe UI", 10))
            return

        rx_pts = []
        tx_pts = []
        for i in range(n):
            x = ml + gw * i / (self.MAX_POINTS - 1)
            ry = mt + gh * (1 - self._rx_data[i] / max_val) if max_val > 0 else mt + gh
            ty = mt + gh * (1 - self._tx_data[i] / max_val) if max_val > 0 else mt + gh
            rx_pts.extend([x, ry])
            tx_pts.extend([x, ty])

        # Draw lines
        if len(rx_pts) >= 4:
            cv.create_line(*rx_pts, fill=t["green"], width=1.5, smooth=True)
        if len(tx_pts) >= 4:
            cv.create_line(*tx_pts, fill=t["blue"], width=1.5, smooth=True)

        # Speed labels
        rx_now = self._rx_data[-1] / scale if self._rx_data else 0
        tx_now = self._tx_data[-1] / scale if self._tx_data else 0
        self._speed_lbl.configure(text=f"{rx_now:.1f} {unit} | {tx_now:.1f} {unit}")

    # ------------------------------------------------------------------
    #  Theme
    # ------------------------------------------------------------------
    def apply_theme(self, theme_colors: dict):
        self._theme = theme_colors
        self.configure(bg=self._theme["bg"])
        self._draw()

    # ------------------------------------------------------------------
    #  Close
    # ------------------------------------------------------------------
    def _on_close(self):
        self._running = False
        self.destroy()

    def stop(self):
        self._running = False
        try:
            self.destroy()
        except Exception:
            pass
