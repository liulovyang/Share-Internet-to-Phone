#!/usr/bin/env python3
"""
Internet Sharing Tool - GUI
Dual-theme (dark / light), polished Cloudflare WARP inspired interface.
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
from src.i18n import L, toggle_lang, _current, EN
from src.traffic import TrafficMonitor, HAS_PSUTIL

log_queue = queue.Queue()


class QueueHandler(logging.Handler):
    def emit(self, record): log_queue.put(self.format(record))


def setup_gui_logging():
    fmt = logging.Formatter('%(asctime)s  %(message)s', datefmt='%H:%M:%S')
    qh = QueueHandler(); qh.setFormatter(fmt)
    sh = logging.StreamHandler(); sh.setFormatter(fmt)
    root = logging.getLogger(); root.handlers.clear()
    root.addHandler(qh); root.addHandler(sh); root.setLevel(logging.DEBUG)


# =========================================================================
#  Theme  (dark / light palettes)
# =========================================================================
DARK = {
    "bg": "#1a1b1e", "card": "#252629", "surface": "#2e3034",
    "border": "#383a3e", "text": "#e4e4e4", "text_dim": "#8b8d91",
    "accent": "#f6821f", "green": "#3ba55c", "red": "#ed4245",
    "blue": "#5865f2", "white": "#ffffff",
    "slider_track": "#3e4044", "slider_knob": "#ffffff",
    "log_bg": "#1e1f22", "log_fg": "#9a9b9e",
}
LIGHT = {
    "bg": "#f2f2f2", "card": "#ffffff", "surface": "#e6e6e6",
    "border": "#cccccc", "text": "#1a1a1a", "text_dim": "#777777",
    "accent": "#e06910", "green": "#2d8a4e", "red": "#d93025",
    "blue": "#3b5cf6", "white": "#ffffff",
    "slider_track": "#cccccc", "slider_knob": "#ffffff",
    "log_bg": "#f8f8f8", "log_fg": "#555555",
}
THEME = DARK.copy()


def toggle_theme() -> str:
    global THEME
    THEME = LIGHT if THEME is DARK else DARK
    return "light" if THEME is LIGHT else "dark"


def t(key: str) -> str:
    return THEME[key]


# =========================================================================
#  Classic toggle switch  (rounded rectangle, symmetric)
# =========================================================================
class ToggleSwitch(tk.Canvas):
    W = 52; H = 28; PAD = 3          # track size & knob padding
    KNOB_D = H - 2 * PAD             # knob diameter

    def __init__(self, parent, command=None, **kw):
        super().__init__(parent, width=self.W, height=self.H,
                         highlightthickness=0, **kw)
        self._on = False
        self._cmd = command
        self._draw()
        self.bind("<Button-1>", self._flip)

    def _draw(self):
        self.delete("all")
        track = t("green") if self._on else t("slider_track")
        # rounded track
        r = self.H // 2
        self._track = _round_poly(self, 0, 0, self.W, self.H, r,
                                  fill=track, outline="")
        # knob
        kx = self.W - self.KNOB_D - self.PAD if self._on else self.PAD
        ky = self.PAD
        self._knob = self.create_oval(
            kx, ky, kx + self.KNOB_D, ky + self.KNOB_D,
            fill=t("slider_knob"), outline="")

    def _flip(self, event=None):
        self._on = not self._on; self._draw()
        if self._cmd: self._cmd(self._on)

    def set(self, on: bool):
        self._on = on; self._draw()


def _round_poly(cv, x1, y1, x2, y2, r, **kw):
    """Draw a rounded rectangle polygon on canvas."""
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
           x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
           x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return cv.create_polygon(pts, smooth=True, **kw)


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
            self._traffic_win: "TrafficMonitor" = None
            self.adapters = []; self.is_connected = False; self._busy = False
            self._theme_widgets = []   # (widget, type, extra)
            self._last_status = (L("disconnected"), t("text_dim"))

            self.root.protocol("WM_DELETE_WINDOW", self._on_close_window)
            self._build()
            self._apply_theme()
            self._refresh_adapters()
            self._poll_logs()

        # ================================================================
        #  Theme system
        # ================================================================
        def _reg(self, w, kind, **extra):
            """Register a widget for theme updates.  kind: bg|card|surface|dim|text."""
            self._theme_widgets.append((w, kind, extra))

        def _apply_theme(self):
            self.root.configure(bg=t("bg"))
            for w, kind, extra in self._theme_widgets:
                try:
                    if kind == "bg":
                        w.configure(bg=t("bg"))
                        if isinstance(w, tk.Label): w.configure(fg=t("text_dim"))
                    elif kind == "card":
                        w.configure(bg=t("card"))
                    elif kind == "surface":
                        w.configure(bg=t("surface"), fg=t("text"))
                    elif kind == "dim":
                        w.configure(fg=t("text_dim"), bg=t("bg"))
                    elif kind == "text":
                        w.configure(fg=t("text"), bg=t("card"))
                    elif kind == "btn":
                        w.configure(bg=t("surface"), fg=t("text"))
                        extra["orig_bg"] = t("surface")
                    elif kind == "border":
                        w.configure(bg=t("border"))
                    elif kind == "log":
                        w.configure(bg=t("log_bg"), fg=t("log_fg"),
                                    insertbackground=t("text"))
                    elif kind == "canvas":
                        w.configure(bg=t("bg"))
                    elif kind == "title":
                        w.configure(fg=t("text"), bg=t("bg"))
                    elif kind == "status":
                        w.configure(bg=t("bg"))
                except Exception:
                    pass

            # Combobox restyling
            style = ttk.Style(); style.theme_use("clam")
            style.configure("TCombobox", fieldbackground=t("card"),
                            background=t("surface"), foreground=t("text"))
            style.map("TCombobox", fieldbackground=[("readonly", t("card"))])
            # Card-like frames via ttk
            style.configure("Card.TFrame", background=t("card"))
            style.configure("CardDim.TLabel", foreground=t("text_dim"), background=t("card"))

            # Windows title bar
            try:
                import ctypes
                hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id())
                val = 1 if THEME is DARK else 0
                ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    hwnd, 20, ctypes.byref(ctypes.c_int(val)), 4)
            except Exception:
                pass

            # Re-draw toggle switch if it exists
            if hasattr(self, "_toggle"):
                self._toggle._draw()
            # Re-set status ring
            if hasattr(self, "_status_ring"):
                self._set_status(*self._last_status)
            # Update theme button icon
            if hasattr(self, "_theme_btn"):
                self._theme_btn.configure(
                    text="\u2600" if THEME is DARK else "\u263E")

        def _toggle_theme(self):
            toggle_theme()
            self._apply_theme()
            # Update traffic window theme if open
            if self._traffic_win:
                self._traffic_win.apply_theme(THEME)

        def _toggle_lang(self):
            new_lang = toggle_lang()
            self._lang_btn.configure(text="EN" if new_lang == "zh" else "\u4e2d")
            self._log(f"Language: {new_lang}")
            # Rebuild UI text would be complex; just update the status label
            self._set_status(*self._last_status)

        # ================================================================
        #  Build UI
        # ================================================================
        def _build(self):
            # -- Title bar --
            bar = tk.Frame(self.root, bg=t("bg"))
            bar.pack(fill=tk.X, padx=22, pady=(18, 4))
            self._reg(bar, "bg")
            title = tk.Label(bar, text=L("app_title"),
                             font=("Segoe UI", 13, "bold"), bg=t("bg"), fg=t("text"))
            title.pack(side=tk.LEFT)
            self._reg(title, "title")
            self._theme_btn = tk.Label(
                bar, text="\u2600" if THEME is DARK else "\u263E",
                font=("Segoe UI", 14), bg=t("bg"), fg=t("text_dim"), cursor="hand2")
            self._theme_btn.pack(side=tk.RIGHT)
            self._theme_btn.bind("<Button-1>", lambda e: self._toggle_theme())
            self._reg(self._theme_btn, "dim")

            # Language toggle (ZH / EN)
            self._lang_btn = tk.Label(bar, text="中" if _current is EN else "EN",
                font=("Segoe UI", 10, "bold"), bg=t("bg"), fg=t("text_dim"), cursor="hand2")
            self._lang_btn.pack(side=tk.RIGHT, padx=(0, 10))
            self._lang_btn.bind("<Button-1>", lambda e: self._toggle_lang())
            self._reg(self._lang_btn, "dim")

            # -- Status ring --
            self._status_cv = tk.Canvas(self.root, width=108, height=108,
                                        highlightthickness=0, bg=t("bg"))
            self._status_cv.pack(pady=(10, 0))
            self._reg(self._status_cv, "canvas")
            self._status_glow = self._status_cv.create_oval(4, 4, 104, 104,
                outline=t("text_dim"), width=1)
            self._status_ring = self._status_cv.create_oval(8, 8, 100, 100,
                outline=t("text_dim"), width=3)
            self._status_dot = self._status_cv.create_oval(40, 40, 68, 68,
                fill=t("text_dim"), outline="")

            # -- Status label --
            self._status_lbl = tk.Label(self.root, text=L("disconnected"),
                font=("Segoe UI", 23, "bold"), fg=t("text_dim"), bg=t("bg"))
            self._status_lbl.pack(pady=(10, 18))
            self._reg(self._status_lbl, "status")

            # -- Connect toggle --
            self._toggle = ToggleSwitch(self.root, command=self._on_toggle, bg=t("bg"))
            self._toggle.pack(pady=(0, 20))

            # -- Info card --
            card1 = self._card(self.root, padx=20)
            self._info_vals = []
            for label, value in [
                (L("source"), "---"), (L("usb_adapter"), "---"),
                (L("gateway_ip"), TARGET_IP), (L("phone_ip"), PHONE_IP),
                (L("subnet"), TARGET_SUBNET),
            ]:
                row = tk.Frame(card1, bg=t("card"))
                row.pack(fill=tk.X, pady=2)
                self._reg(row, "card")
                l = tk.Label(row, text=label, font=("Segoe UI", 9),
                             fg=t("text_dim"), bg=t("card"), anchor=tk.W, width=13)
                l.pack(side=tk.LEFT); self._reg(l, "card")
                v = tk.Label(row, text=value, font=("Segoe UI", 9, "bold"),
                             fg=t("text"), bg=t("card"), anchor=tk.W)
                v.pack(side=tk.LEFT)
                self._reg(v, "text"); self._info_vals.append(v)

            # DNS row (custom DNS servers)
            dns_lbl = tk.Label(card1, text="DNS Servers", font=("Segoe UI", 9),
                               fg=t("text_dim"), bg=t("card"), anchor=tk.W)
            dns_lbl.pack(fill=tk.X, pady=(4, 2))
            self._reg(dns_lbl, "card")

            # Preset selector
            presets = [
                (L("preset_custom"), "", ""),
                (L("preset_google"), "8.8.8.8", "8.8.4.4"),
                (L("preset_cloudflare"), "1.1.1.1", "1.0.0.1"),
                (L("preset_ali"), "223.5.5.5", "223.6.6.6"),
                (L("preset_baidu"), "180.76.76.76", ""),
                (L("preset_114"), "114.114.114.114", "114.114.115.115"),
                (L("preset_huawei"), "122.112.208.1", "122.112.209.1"),
                (L("preset_isp"), "", ""),
            ]
            preset_names = [p[0] for p in presets]
            preset_row = tk.Frame(card1, bg=t("card"))
            preset_row.pack(fill=tk.X, pady=(0, 4))
            self._reg(preset_row, "card")
            self._preset_var = tk.StringVar(value=preset_names[0])
            self._preset_cb = ttk.Combobox(preset_row, textvariable=self._preset_var,
                values=preset_names, state="readonly", font=("Segoe UI", 8), width=22)
            self._preset_cb.pack(side=tk.LEFT)
            self._preset_cb.bind("<<ComboboxSelected>>", lambda e: self._on_preset())
            self._preset_data = {p[0]: (p[1], p[2]) for p in presets}

            # DNS 1
            dns1_row = tk.Frame(card1, bg=t("card"))
            dns1_row.pack(fill=tk.X, pady=1)
            self._reg(dns1_row, "card")
            tk.Label(dns1_row, text=L("primary"), font=("Segoe UI", 8),
                     fg=t("text_dim"), bg=t("card"), anchor=tk.W, width=9).pack(side=tk.LEFT)
            self._dns1_var = tk.StringVar(value="8.8.8.8")
            self._dns1_entry = tk.Entry(dns1_row, textvariable=self._dns1_var,
                font=("Segoe UI", 9), bg=t("surface"), fg=t("text"),
                insertbackground=t("text"), relief=tk.FLAT, borderwidth=0)
            self._dns1_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
            self._reg(self._dns1_entry, "surface")

            # DNS 2
            dns2_row = tk.Frame(card1, bg=t("card"))
            dns2_row.pack(fill=tk.X, pady=(1, 2))
            self._reg(dns2_row, "card")
            tk.Label(dns2_row, text=L("secondary"), font=("Segoe UI", 8),
                     fg=t("text_dim"), bg=t("card"), anchor=tk.W, width=9).pack(side=tk.LEFT)
            self._dns2_var = tk.StringVar(value="8.8.4.4")
            self._dns2_entry = tk.Entry(dns2_row, textvariable=self._dns2_var,
                font=("Segoe UI", 9), bg=t("surface"), fg=t("text"),
                insertbackground=t("text"), relief=tk.FLAT, borderwidth=0)
            self._dns2_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
            self._reg(self._dns2_entry, "surface")

            # Test button + result
            test_row = tk.Frame(card1, bg=t("card"))
            test_row.pack(fill=tk.X, pady=(2, 0))
            self._reg(test_row, "card")
            self._dns_test_btn = self._btn(test_row, L("test_dns"), self._test_dns)
            self._dns_test_btn.pack(side=tk.LEFT)
            self._dns_result_lbl = tk.Label(test_row, text="", font=("Segoe UI", 8),
                fg=t("text_dim"), bg=t("card"), anchor=tk.W)
            self._dns_result_lbl.pack(side=tk.LEFT, padx=(8, 0))
            self._reg(self._dns_result_lbl, "card")

            # -- Selector card --
            card2 = self._card(self.root, padx=20)
            ttk.Label(card2, text=L("internet_source"), style="CardDim.TLabel",
                      font=("Segoe UI", 8)).pack(anchor=tk.W, pady=(0, 2))
            self._src_var = tk.StringVar()
            self._src_cb = ttk.Combobox(card2, textvariable=self._src_var,
                                        state="readonly", font=("Segoe UI", 9))
            self._src_cb.pack(fill=tk.X, pady=(0, 8))

            ttk.Label(card2, text=L("usb_adapter_label"), style="CardDim.TLabel",
                      font=("Segoe UI", 8)).pack(anchor=tk.W, pady=(0, 2))
            self._tgt_var = tk.StringVar()
            self._tgt_cb = ttk.Combobox(card2, textvariable=self._tgt_var,
                                        state="readonly", font=("Segoe UI", 9))
            self._tgt_cb.pack(fill=tk.X, pady=(0, 10))

            btn_row = tk.Frame(card2, bg=t("card"))
            btn_row.pack(fill=tk.X); self._reg(btn_row, "card")
            self._btn(btn_row, L("refresh"), self._refresh_adapters).pack(side=tk.LEFT)
            self._btn(btn_row, L("rescan"), self._rescan_hardware).pack(side=tk.LEFT, padx=(6, 0))
            self._phone_lbl = tk.Label(btn_row, text="", font=("Segoe UI", 8),
                                       fg=t("text_dim"), bg=t("card"), anchor=tk.E)
            self._phone_lbl.pack(side=tk.RIGHT); self._reg(self._phone_lbl, "card")

            # -- Log card --
            log_card = self._card(self.root, expand=True, padx=20, pady_bottom=16)
            self._log_txt = tk.Text(log_card, height=8, font=("Consolas", 8),
                bg=t("log_bg"), fg=t("log_fg"), insertbackground=t("text"),
                borderwidth=0, padx=12, pady=10, state=tk.DISABLED, wrap=tk.WORD)
            self._log_txt.pack(fill=tk.BOTH, expand=True)
            self._reg(self._log_txt, "log")

        # ================================================================
        #  Card helper  (1px border + padding)
        # ================================================================
        def _card(self, parent, expand=False, padx=20, pady_bottom=10):
            outer = tk.Frame(parent, bg=t("border"))
            outer.pack(fill=tk.X, padx=padx, pady=(0, pady_bottom))
            if expand: outer.pack(fill=tk.BOTH, expand=True)
            self._reg(outer, "border")
            inner = tk.Frame(outer, bg=t("card"))
            inner.pack(fill=tk.BOTH, expand=True, padx=1, pady=1)
            self._reg(inner, "card")
            body = tk.Frame(inner, bg=t("card"))
            body.pack(fill=tk.BOTH, expand=True, padx=16, pady=12)
            self._reg(body, "card")
            return body

        # ================================================================
        #  Button helper  (Label-based pill button)
        # ================================================================
        def _btn(self, parent, text, cmd):
            btn = tk.Label(parent, text=text, font=("Segoe UI", 8, "bold"),
                           bg=t("surface"), fg=t("text"), cursor="hand2",
                           padx=14, pady=5, borderwidth=0)
            self._reg(btn, "btn", orig_bg=t("surface"))
            btn.bind("<Button-1>", lambda e: cmd())
            btn.bind("<Enter>",
                lambda e, b=btn: b.configure(bg=t("border")))
            btn.bind("<Leave>",
                lambda e, b=btn: b.configure(bg=t("surface")))
            return btn

        # ================================================================
        #  Toggle / Start / Stop
        # ================================================================
        def _on_toggle(self, on):
            if self._busy: return
            self._start() if on else self._stop()

        def _start(self):
            if not is_admin():
                self._log("Requesting administrator privileges...")
                self.root.after(300, ensure_admin); return
            self._busy = True
            self._dns1_entry.configure(state=tk.DISABLED)
            self._dns2_entry.configure(state=tk.DISABLED)
            self._preset_cb.configure(state=tk.DISABLED)
            self._dns_test_btn.configure(state=tk.DISABLED)
            self._set_status(L("connecting"), t("blue"))
            threading.Thread(target=self._do_start, daemon=True).start()

        def _do_start(self):
            try:
                src = self._extract(self._src_var.get())
                tgt = self._extract(self._tgt_var.get())
                dns = [d for d in [self._dns1_var.get().strip(),
                                   self._dns2_var.get().strip()] if d]
                if not dns:
                    dns = ["8.8.8.8", "8.8.4.4"]
                ok = self.sharer.start(source_name=src, target_name=tgt,
                                       configure_phone=True, dns_servers=dns)
            except Exception as e:
                self._log(f"Error: {e}"); ok = False
            self.root.after(0, self._on_start_done, ok)

        def _on_start_done(self, ok):
            self._busy = False
            if ok:
                self.is_connected = True; self._toggle.set(True)
                self._set_status(L("connected"), t("green")); self._update_info()
                self._log(L("nat_active"))
                self._open_traffic_monitor()
                threading.Thread(target=self._auto_start_gnirehtet, daemon=True).start()
            else:
                self.is_connected = False; self._toggle.set(False)
                self._dns1_entry.configure(state=tk.NORMAL)
                self._dns2_entry.configure(state=tk.NORMAL)
                self._preset_cb.configure(state="readonly")
                self._dns_test_btn.configure(state=tk.NORMAL)
                self._set_status(L("connection_failed"), t("red"))
            self._refresh_adapters()

        def _stop(self):
            self._busy = True
            self._set_status(L("disconnecting"), t("text_dim"))
            self.gnirehtet.stop()
            threading.Thread(target=self._do_stop, daemon=True).start()

        def _do_stop(self):
            try: self.sharer.stop()
            except Exception as e: self._log(f"Error: {e}")
            self.root.after(0, self._on_stop_done)

        def _on_stop_done(self):
            self._busy = False; self.is_connected = False
            self._toggle.set(False)
            self._dns1_entry.configure(state=tk.NORMAL)
            self._dns2_entry.configure(state=tk.NORMAL)
            self._preset_cb.configure(state="readonly")
            self._dns_test_btn.configure(state=tk.NORMAL)
            self._close_traffic_monitor()
            self._set_status(L("disconnected"), t("text_dim"))
            self._update_info(); self._refresh_adapters()

        # ================================================================
        #  Helpers
        # ================================================================
        def _set_status(self, text, color):
            self._last_status = (text, color)
            self._status_lbl.configure(text=text, fg=color)
            self._status_cv.itemconfig(self._status_ring, outline=color)
            self._status_cv.itemconfig(self._status_glow, outline=color)
            self._status_cv.itemconfig(self._status_dot, fill=color)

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
                                          fg=t("accent"))
                self._log("Phone hardware found -- enable USB tethering, then Refresh.")
            else:
                self._phone_lbl.configure(text="No phone", fg=t("red"))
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
                self._log("Gnirehtet not available (install in src/gnirehtet/)."); return
            if self.gnirehtet.is_running():
                self._log("Gnirehtet already running."); return
            ok = self.gnirehtet.start()
            if ok: self._log("[+] Gnirehtet relay started -- phone online!")
            else: self._log("Gnirehtet failed. Check ADB and phone connection.")

        def _on_close_window(self):
            self._log(L("shutting_down"))
            self._close_traffic_monitor()
            self.gnirehtet.stop(); self.root.destroy()

        # ================================================================
        #  Traffic monitor
        # ================================================================
        def _open_traffic_monitor(self):
            if not HAS_PSUTIL:
                self._log("psutil not installed -- traffic monitor disabled.")
                return
            usb = detect_usb_adapter(self.adapters) if self.adapters else None
            if not usb:
                self._log("No USB adapter found for traffic monitor.")
                return
            if self._traffic_win:
                return
            self._traffic_win = TrafficMonitor(self.root, usb.name, THEME)
            self._log("Traffic monitor opened.")

        def _close_traffic_monitor(self):
            if self._traffic_win:
                self._traffic_win.stop()
                self._traffic_win = None

        # ================================================================
        #  DNS helpers
        # ================================================================
        def _on_preset(self):
            name = self._preset_var.get()
            d1, d2 = self._preset_data.get(name, ("", ""))
            if name == "Custom":
                return
            if name == "Operator (ISP)":
                self._dns1_var.set(""); self._dns2_var.set("")
                self._log("ISP mode: DNS will be auto-detected from your network.")
                return
            self._dns1_var.set(d1)
            self._dns2_var.set(d2)
            self._log(f"DNS preset: {name} ({d1}{', ' + d2 if d2 else ''})")

        def _test_dns(self):
            d1 = self._dns1_var.get().strip()
            d2 = self._dns2_var.get().strip()
            servers = [s for s in [d1, d2] if s]
            if not servers:
                self._dns_result_lbl.configure(text="No DNS entered", fg=t("red"))
                return
            self._dns_result_lbl.configure(text=L("testing"), fg=t("blue"))
            threading.Thread(target=self._do_test_dns, args=(servers,), daemon=True).start()

        def _do_test_dns(self, servers):
            import subprocess, time as _time
            results = []; all_ok = True
            for ip in servers:
                try:
                    start = _time.time()
                    r = subprocess.run(
                        ["ping", "-n", "1", "-w", "2000", ip],
                        capture_output=True, text=True,
                        encoding="utf-8", errors="replace", timeout=5,
                        creationflags=subprocess.CREATE_NO_WINDOW
                    )
                    ms = int((_time.time() - start) * 1000)
                    if r.returncode == 0:
                        results.append(f"{ip}: {ms}ms {L('dns_test_ok')}")
                    else:
                        results.append(f"{ip}: {L('dns_test_unreachable')}"); all_ok = False
                except Exception:
                    results.append(f"{ip}: {L('dns_test_error')}"); all_ok = False
            text = " | ".join(results)
            color = t("green") if all_ok else t("red")
            self.root.after(0, lambda: self._dns_result_lbl.configure(text=text, fg=color))
            self._log("DNS test: " + text)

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
