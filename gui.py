#!/usr/bin/env python3
"""
Internet Sharing Tool - GUI
Dual-theme (dark / light), Cloudflare WARP inspired, polished interface.
"""

import sys, os, threading, logging, queue, tkinter as tk
from tkinter import ttk

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.utils import ensure_admin, is_admin
from src.network import (
    get_network_adapters, detect_internet_adapter, detect_usb_adapter,
    rescan_hardware, detect_android_pnp_devices, get_tethering_guide,
)
from src.core import InternetSharer, TARGET_IP, TARGET_SUBNET, PHONE_IP
from src.gnirehtet import GnirehtetRunner

log_queue = queue.Queue()


class QueueHandler(logging.Handler):
    def emit(self, record):
        log_queue.put(self.format(record))


def setup_gui_logging():
    fmt = logging.Formatter('%(asctime)s  %(message)s', datefmt='%H:%M:%S')
    qh = QueueHandler(); qh.setFormatter(fmt)
    sh = logging.StreamHandler(); sh.setFormatter(fmt)
    root = logging.getLogger(); root.handlers.clear()
    root.addHandler(qh); root.addHandler(sh); root.setLevel(logging.DEBUG)


# =========================================================================
#  Theme
# =========================================================================
class Theme:
    """Holds the current palette.  Swap `Theme.current` to switch themes."""

    DARK = {
        "bg": "#1a1b1e", "card": "#252629", "surface": "#2e3034",
        "border": "#383a3e", "text": "#e4e4e4", "text_dim": "#8b8d91",
        "accent": "#f6821f", "green": "#3ba55c", "red": "#ed4245",
        "blue": "#5865f2", "white": "#ffffff",
        "slider_bg": "#3e4044", "slider_on": "#3ba55c",
        "log_bg": "#1e1f22", "log_fg": "#9a9b9e",
        "name": "dark",
    }
    LIGHT = {
        "bg": "#f5f5f5", "card": "#ffffff", "surface": "#e8e8e8",
        "border": "#d4d4d4", "text": "#1a1a1a", "text_dim": "#6e6e6e",
        "accent": "#e67314", "green": "#2d8a4e", "red": "#d93025",
        "blue": "#3b5cf6", "white": "#ffffff",
        "slider_bg": "#c4c4c4", "slider_on": "#2d8a4e",
        "log_bg": "#f0f0f0", "log_fg": "#555555",
        "name": "light",
    }
    current = DARK

    @classmethod
    def get(cls, key: str) -> str:
        return cls.current[key]

    @classmethod
    def toggle(cls):
        cls.current = cls.LIGHT if cls.current is cls.DARK else cls.DARK
        return cls.current["name"]


# =========================================================================
#  Rounded toggle switch (Canvas)
# =========================================================================
class ToggleSwitch(tk.Canvas):
    def __init__(self, parent, width=120, height=56, command=None, **kw):
        super().__init__(parent, width=width, height=height,
                         highlightthickness=0, **kw)
        self._on = False; self._cmd = command
        self._tw = width; self._th = height
        self._r = height // 2; self._kr = self._r - 4
        self._redraw()

    def _redraw(self):
        self.delete("all")
        bg = Theme.get("slider_bg"); on = Theme.get("slider_on")
        track_fill = on if self._on else bg
        self._track = self.create_oval(0, 0, self._tw, self._th,
                                       fill=track_fill, outline="")
        knob_x = self._tw - self._th // 2 if self._on else self._th // 2
        self._knob = self.create_oval(
            knob_x - self._kr, self._th // 2 - self._kr,
            knob_x + self._kr, self._th // 2 + self._kr,
            fill=Theme.get("white"), outline="")
        self.bind("<Button-1>", self._flip)

    def _flip(self, event=None):
        self._on = not self._on; self._redraw()
        if self._cmd: self._cmd(self._on)

    def set(self, on: bool):
        self._on = on; self._redraw()

    def apply_theme(self):
        self._redraw()


# =========================================================================
#  Main App
# =========================================================================
def main():
    setup_gui_logging()

    class App:
        def __init__(self, root):
            self.root = root
            self.root.title("USB Internet Sharing")
            self.root.geometry("440x640"); self.root.minsize(400, 560)

            self.sharer = InternetSharer()
            self.gnirehtet = GnirehtetRunner()
            self.adapters = []; self.is_connected = False; self._busy = False

            self.root.protocol("WM_DELETE_WINDOW", self._on_close_window)
            self._apply_theme()
            self._build()
            self._refresh_adapters()
            self._poll_logs()

        # ================================================================
        #  Theme
        # ================================================================
        def _apply_theme(self):
            T = Theme
            self.root.configure(bg=T.get("bg"))

            style = ttk.Style(); style.theme_use("clam")
            style.configure("TFrame", background=T.get("bg"))
            style.configure("Card.TFrame", background=T.get("card"))
            style.configure("TLabel", background=T.get("bg"), foreground=T.get("text"))
            style.configure("Card.TLabel", background=T.get("card"), foreground=T.get("text"))
            style.configure("Dim.TLabel", foreground=T.get("text_dim"), background=T.get("bg"))
            style.configure("CardDim.TLabel", foreground=T.get("text_dim"), background=T.get("card"))
            # Combobox theming
            style.configure("TCombobox", fieldbackground=T.get("card"),
                            background=T.get("surface"), foreground=T.get("text"))
            style.map("TCombobox", fieldbackground=[("readonly", T.get("card"))])

            # Dark title bar on Windows
            try:
                import ctypes
                hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id())
                val = 1 if T.current is T.DARK else 0
                ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(ctypes.c_int(val)), 4)
            except: pass

        def _toggle_theme(self):
            name = Theme.toggle()
            self._apply_theme()
            # Refresh all themed widgets
            self._toggle_switch.apply_theme()
            self._status_ring_cv.configure(bg=Theme.get("bg"))
            self._status_lbl.configure(bg=Theme.get("bg"))
            self._theme_btn.configure(text="\u2600" if name == "dark" else "\u263E")
            self._phone_lbl.configure(bg=Theme.get("card"))
            self._log_txt.configure(bg=Theme.get("log_bg"), fg=Theme.get("log_fg"))
            # Rebuild card backgrounds
            for w in self._card_widgets:
                try:
                    if isinstance(w, tk.Label):
                        w.configure(bg=Theme.get("card"))
                except: pass
            self._set_status(self._last_status_text, self._last_status_color)

        # ================================================================
        #  Build UI
        # ================================================================
        def _build(self):
            T = Theme
            self._last_status_text = "Disconnected"
            self._last_status_color = T.get("text_dim")
            self._card_widgets = []

            # -- Title bar row --
            bar = ttk.Frame(self.root); bar.pack(fill=tk.X, padx=20, pady=(16, 4))
            ttk.Label(bar, text="Internet Sharing", font=("Segoe UI", 13, "bold")).pack(side=tk.LEFT)
            self._theme_btn = tk.Label(
                bar, text="\u263E", font=("Segoe UI", 14),
                bg=T.get("bg"), fg=T.get("text_dim"), cursor="hand2"
            )
            self._theme_btn.pack(side=tk.RIGHT)
            self._theme_btn.bind("<Button-1>", lambda e: self._toggle_theme())

            # -- Status ring --
            self._status_ring_cv = tk.Canvas(self.root, width=108, height=108,
                                             highlightthickness=0, bg=T.get("bg"))
            self._status_ring_cv.pack(pady=(8, 0))
            # Outer glow ring
            self._ring_glow = self._status_ring_cv.create_oval(4, 4, 104, 104,
                outline=T.get("text_dim"), width=1)
            self._ring = self._status_ring_cv.create_oval(8, 8, 100, 100,
                outline=T.get("text_dim"), width=3)
            self._dot = self._status_ring_cv.create_oval(40, 40, 68, 68,
                fill=T.get("text_dim"), outline="")

            # -- Status label --
            self._status_lbl = tk.Label(self.root, text="Disconnected",
                font=("Segoe UI", 23, "bold"), fg=T.get("text_dim"), bg=T.get("bg"))
            self._status_lbl.pack(pady=(10, 18))

            # -- Connect toggle --
            self._toggle_switch = ToggleSwitch(self.root, command=self._on_toggle,
                                               bg=T.get("bg"))
            self._toggle_switch.pack(pady=(0, 20))

            # -- Info card --
            card1 = self._make_card(self.root, padx=20)
            self._info_vals: list[tk.Label] = []
            rows = [("Source", "---"), ("USB Adapter", "---"),
                    ("Gateway IP", TARGET_IP), ("Phone IP", PHONE_IP),
                    ("Subnet", TARGET_SUBNET)]
            for label, value in rows:
                r = tk.Frame(card1, bg=T.get("card"))
                r.pack(fill=tk.X, pady=2)
                self._card_widgets.append(r)
                tk.Label(r, text=label, font=("Segoe UI", 9), fg=T.get("text_dim"),
                         bg=T.get("card"), anchor=tk.W, width=13).pack(side=tk.LEFT)
                v = tk.Label(r, text=value, font=("Segoe UI", 9, "bold"),
                             fg=T.get("text"), bg=T.get("card"), anchor=tk.W)
                v.pack(side=tk.LEFT)
                self._info_vals.append(v); self._card_widgets.extend([v])

            # -- Adapter selector card --
            card2 = self._make_card(self.root, padx=20)
            self._card_widgets.append(card2)

            ttk.Label(card2, text="Internet Source", style="CardDim.TLabel",
                      font=("Segoe UI", 8)).pack(anchor=tk.W, pady=(0, 2))
            self._src_var = tk.StringVar()
            self._src_cb = ttk.Combobox(card2, textvariable=self._src_var,
                                        state="readonly", font=("Segoe UI", 9))
            self._src_cb.pack(fill=tk.X, pady=(0, 8))

            ttk.Label(card2, text="USB Adapter", style="CardDim.TLabel",
                      font=("Segoe UI", 8)).pack(anchor=tk.W, pady=(0, 2))
            self._tgt_var = tk.StringVar()
            self._tgt_cb = ttk.Combobox(card2, textvariable=self._tgt_var,
                                        state="readonly", font=("Segoe UI", 9))
            self._tgt_cb.pack(fill=tk.X, pady=(0, 8))

            # Button row
            btn_row = tk.Frame(card2, bg=T.get("card"))
            btn_row.pack(fill=tk.X); self._card_widgets.append(btn_row)
            self._make_btn(btn_row, "Refresh", self._refresh_adapters).pack(side=tk.LEFT)
            self._make_btn(btn_row, "Rescan", self._rescan_hardware).pack(side=tk.LEFT, padx=(6, 0))

            self._phone_lbl = tk.Label(btn_row, text="", font=("Segoe UI", 8),
                                       fg=T.get("text_dim"), bg=T.get("card"), anchor=tk.E)
            self._phone_lbl.pack(side=tk.RIGHT)

            # -- Log card --
            log_card = self._make_card(self.root, expand=True, padx=20, pady_bottom=16)
            self._card_widgets.append(log_card)
            self._log_txt = tk.Text(log_card, height=8, font=("Consolas", 8),
                bg=T.get("log_bg"), fg=T.get("log_fg"),
                insertbackground=T.get("text"), borderwidth=0,
                padx=12, pady=10, state=tk.DISABLED, wrap=tk.WORD)
            self._log_txt.pack(fill=tk.BOTH, expand=True)

        # ================================================================
        #  Card helper
        # ================================================================
        def _make_card(self, parent, expand=False, padx=20, pady_bottom=10):
            T = Theme
            outer = tk.Frame(parent, bg=T.get("border"))
            outer.pack(fill=tk.X, padx=padx, pady=(0, pady_bottom))
            if expand:
                outer.pack(fill=tk.BOTH, expand=True)
            inner = tk.Frame(outer, bg=T.get("card"))
            inner.pack(fill=tk.BOTH, expand=True, padx=1, pady=1)
            inner_o = tk.Frame(inner, bg=T.get("card"))
            inner_o.pack(fill=tk.BOTH, expand=True, padx=15, pady=12)
            self._card_widgets.extend([outer, inner, inner_o])
            return inner_o

        def _make_btn(self, parent, text, cmd):
            T = Theme
            btn = tk.Label(parent, text=text, font=("Segoe UI", 8, "bold"),
                           bg=T.get("surface"), fg=T.get("text"), cursor="hand2",
                           padx=14, pady=5)
            btn.bind("<Button-1>", lambda e: cmd())
            btn.bind("<Enter>", lambda e: btn.configure(bg=T.get("border")))
            btn.bind("<Leave>", lambda e: btn.configure(bg=T.get("surface")))
            self._card_widgets.append(btn)
            return btn

        # ================================================================
        #  Toggle / Start / Stop
        # ================================================================
        def _on_toggle(self, on: bool):
            if self._busy: return
            self._start() if on else self._stop()

        def _start(self):
            if not is_admin():
                self._log("Requesting administrator privileges...")
                self.root.after(300, ensure_admin); return
            self._busy = True
            self._set_status("Connecting...", Theme.get("blue"))
            threading.Thread(target=self._do_start, daemon=True).start()

        def _do_start(self):
            try:
                src = self._extract(self._src_var.get())
                tgt = self._extract(self._tgt_var.get())
                ok = self.sharer.start(source_name=src, target_name=tgt, configure_phone=True)
            except Exception as e:
                self._log(f"Error: {e}"); ok = False
            self.root.after(0, self._on_start_done, ok)

        def _on_start_done(self, ok):
            self._busy = False
            if ok:
                self.is_connected = True; self._toggle_switch.set(True)
                self._set_status("Connected", Theme.get("green")); self._update_info()
                self._log("NAT active -- starting Gnirehtet...")
                threading.Thread(target=self._auto_start_gnirehtet, daemon=True).start()
            else:
                self.is_connected = False; self._toggle_switch.set(False)
                self._set_status("Connection failed", Theme.get("red"))
            self._refresh_adapters()

        def _stop(self):
            self._busy = True
            self._set_status("Disconnecting...", Theme.get("text_dim"))
            self.gnirehtet.stop()
            threading.Thread(target=self._do_stop, daemon=True).start()

        def _do_stop(self):
            try: self.sharer.stop()
            except Exception as e: self._log(f"Error: {e}")
            self.root.after(0, self._on_stop_done)

        def _on_stop_done(self):
            self._busy = False; self.is_connected = False
            self._toggle_switch.set(False)
            self._set_status("Disconnected", Theme.get("text_dim"))
            self._update_info(); self._refresh_adapters()

        # ================================================================
        #  Helpers
        # ================================================================
        def _set_status(self, text, color):
            self._last_status_text = text; self._last_status_color = color
            self._status_lbl.configure(text=text, fg=color)
            self._status_ring_cv.itemconfig(self._ring, outline=color)
            self._status_ring_cv.itemconfig(self._ring_glow, outline=color)
            self._status_ring_cv.itemconfig(self._dot, fill=color)

        def _update_info(self):
            st = self.sharer.status()
            for lbl, v in zip(self._info_vals,
                [st.source_adapter or "---", st.target_adapter or "---",
                 TARGET_IP, PHONE_IP, TARGET_SUBNET]):
                lbl.configure(text=v)

        @staticmethod
        def _extract(display):
            if not display: return None
            return display.split(" [")[0].split(" --")[0].strip()

        def _refresh_adapters(self):
            self.adapters = get_network_adapters()
            if not self.adapters:
                self._log("No network adapters found."); self._check_pnp_devices(); return
            entries = []
            for a in self.adapters:
                tags = []
                if a.is_usb: tags.append("USB")
                if a.has_internet: tags.append("Internet")
                if a.is_virtual: tags.append("Virtual")
                tag = f" [{' / '.join(tags)}]" if tags else ""
                entries.append(f"{a.name}{tag} -- {a.ip_address or 'N/A'}")
            self._src_cb["values"] = entries; self._tgt_cb["values"] = entries
            internet = detect_internet_adapter(self.adapters)
            usb = detect_usb_adapter(self.adapters)
            if internet:
                for i, a in enumerate(self.adapters):
                    if a == internet: self._src_cb.current(i); break
            if usb:
                for i, a in enumerate(self.adapters):
                    if a == usb: self._tgt_cb.current(i); break
            self._log(f"Found {len(self.adapters)} adapter(s). "
                      f"Source: {internet.name if internet else '?'}, "
                      f"USB: {usb.name if usb else 'none'}")
            if not usb: self._check_pnp_devices()

        def _check_pnp_devices(self):
            devices = detect_android_pnp_devices()
            if devices:
                self._phone_lbl.configure(text=f"Phone: {devices[0][:25]}",
                                          fg=Theme.get("accent"))
                self._log("Phone hardware found -- enable USB tethering, then Refresh.")
            else:
                self._phone_lbl.configure(text="No phone", fg=Theme.get("red"))
                self._log("No phone detected. Connect USB and enable USB tethering.")
                self._log(get_tethering_guide())

        def _rescan_hardware(self):
            self._log("Scanning for new hardware...")
            ok = rescan_hardware()
            self._log("Rescan complete." if ok else "Rescan finished.")
            self.root.after(1500, self._refresh_adapters)

        # ================================================================
        #  Gnirehtet
        # ================================================================
        def _auto_start_gnirehtet(self):
            if not self.gnirehtet.is_available():
                self._log("Gnirehtet not available (install in bin/)."); return
            if self.gnirehtet.is_running():
                self._log("Gnirehtet already running."); return
            ok = self.gnirehtet.start()
            if ok: self._log("[+] Gnirehtet relay started -- phone online!")
            else: self._log("Gnirehtet failed. Check ADB and phone connection.")

        def _on_close_window(self):
            self._log("Shutting down..."); self.gnirehtet.stop(); self.root.destroy()

        def _log(self, msg):
            self._log_txt.configure(state=tk.NORMAL)
            self._log_txt.insert(tk.END, msg + "\n")
            self._log_txt.see(tk.END)
            self._log_txt.configure(state=tk.DISABLED)

        def _poll_logs(self):
            try:
                while True: self._log(log_queue.get_nowait())
            except queue.Empty: pass
            self.root.after(250, self._poll_logs)

    root = tk.Tk()
    App(root)
    root.mainloop()

if __name__ == "__main__":
    main()
