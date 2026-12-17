"""Skyglow - on-screen drawing overlay.

A transparent, click-through, always-on-top layer over the whole virtual
desktop, drawn with a tkinter Canvas.  It lives inside the app's existing
tk.Tk() root and mainloop: no threads, no polling, standard library only.

    ov = Overlay(root)
    ov.draw([{"t": "circle", "x": 800, "y": 400},
             {"t": "text", "x": 850, "y": 380, "text": "Clicca qui"}], seconds=4)
    ov.clear()

Shape coordinates are absolute screen pixels (physical pixels: the process is
expected to be per-monitor DPI aware).  All methods must be called on the tk
thread.  draw() and clear() never raise.
"""
from __future__ import annotations

import ctypes
import math
import re
import tkinter as tk
import tkinter.font as tkfont
from ctypes import wintypes

__all__ = ["Overlay", "COLORS", "KEY_COLOR"]

# Colour names accepted in shapes (plus "#RRGGBB" / "#RGB" strings).
COLORS = {
    "red": "#FF3B30",
    "orange": "#FF9500",
    "yellow": "#FFCC00",
    "green": "#34C759",
    "blue": "#0A84FF",
    "purple": "#AF52DE",
    "pink": "#FF2D55",
    "white": "#FFFFFF",
    "black": "#1C1C1E",
}
_ALIASES = {  # Italian names, same palette
    "rosso": "red", "arancione": "orange", "giallo": "yellow", "verde": "green",
    "blu": "blue", "viola": "purple", "rosa": "pink", "bianco": "white", "nero": "black",
}

# Colour key made fully transparent by the window manager.  Nothing we draw
# may use exactly this value (user colours equal to it are nudged).  It is a
# near-black so that, should anything ever blend against it, it reads as a
# dark edge instead of a coloured fringe.
KEY_COLOR = "#010203"
_KEY_SUBSTITUTE = "#020304"

_HALO_DARK = "#111113"       # outline under normal colours
_HALO_LIGHT = "#F5F5F7"      # outline under very dark colours ("black")
_LABEL_BG = "#1C1C1E"        # label background for light text
_LABEL_BORDER = "#6C6C70"
_LABEL_BG_LIGHT = "#F5F5F7"  # label background for dark text
_LABEL_BORDER_LIGHT = "#8E8E93"
_DARK_TEXT = "#1C1C1E"
_LIGHT_TEXT = "#FFFFFF"

_LABEL_FONT = "Segoe UI Semibold"
_BADGE_FONT = "Segoe UI"

_MAX_SHAPES = 500
_MAX_COORD = 100000.0
_MAX_TEXT = 300

_HEX6 = re.compile(r"^#[0-9a-fA-F]{6}$")
_HEX3 = re.compile(r"^#[0-9a-fA-F]{3}$")

# Win32 constants
_GWL_EXSTYLE = -20
_WS_EX_TRANSPARENT = 0x00000020
_WS_EX_TOOLWINDOW = 0x00000080
_WS_EX_LAYERED = 0x00080000
_WS_EX_NOACTIVATE = 0x08000000
_EX_BITS = _WS_EX_LAYERED | _WS_EX_TRANSPARENT | _WS_EX_NOACTIVATE | _WS_EX_TOOLWINDOW
_SWP_FLAGS = 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020  # NOSIZE|NOMOVE|NOZORDER|NOACTIVATE|FRAMECHANGED
_MONITOR_DEFAULTTONEAREST = 2


class _MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


class _Win32:
    """Private user32/shcore handles (own WinDLL objects, so the argtypes set
    here do not leak into ctypes.windll used by the rest of the app)."""

    def __init__(self):
        u = ctypes.WinDLL("user32", use_last_error=True)
        self.user32 = u
        u.GetSystemMetrics.argtypes = [ctypes.c_int]
        u.GetSystemMetrics.restype = ctypes.c_int
        u.GetParent.argtypes = [wintypes.HWND]
        u.GetParent.restype = wintypes.HWND
        if hasattr(u, "GetWindowLongPtrW"):
            self._get, self._set = u.GetWindowLongPtrW, u.SetWindowLongPtrW
        else:  # 32-bit Python
            self._get, self._set = u.GetWindowLongW, u.SetWindowLongW
        self._get.argtypes = [wintypes.HWND, ctypes.c_int]
        self._get.restype = ctypes.c_ssize_t
        self._set.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
        self._set.restype = ctypes.c_ssize_t
        u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, wintypes.UINT]
        u.SetWindowPos.restype = wintypes.BOOL
        u.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
        u.MonitorFromPoint.restype = wintypes.HMONITOR
        u.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(_MONITORINFO)]
        u.GetMonitorInfoW.restype = wintypes.BOOL
        self._dpi = None
        try:
            s = ctypes.WinDLL("shcore")
            s.GetDpiForMonitor.argtypes = [wintypes.HMONITOR, ctypes.c_int,
                                           ctypes.POINTER(wintypes.UINT), ctypes.POINTER(wintypes.UINT)]
            s.GetDpiForMonitor.restype = ctypes.c_long
            self._dpi = s.GetDpiForMonitor
        except (OSError, AttributeError):
            pass

    def virtual_screen(self):
        """(x, y, w, h) of the bounding box of all monitors."""
        g = self.user32.GetSystemMetrics
        x, y, w, h = g(76), g(77), g(78), g(79)
        if w <= 0 or h <= 0:
            x, y, w, h = 0, 0, g(0), g(1)
        return x, y, w, h

    def monitor_at(self, x, y):
        """(left, top, right, bottom, scale) of the monitor nearest to a screen point."""
        try:
            hmon = self.user32.MonitorFromPoint(wintypes.POINT(int(x), int(y)), _MONITOR_DEFAULTTONEAREST)
            mi = _MONITORINFO()
            mi.cbSize = ctypes.sizeof(_MONITORINFO)
            if hmon and self.user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                scale = 1.0
                if self._dpi is not None:
                    dx, dy = wintypes.UINT(0), wintypes.UINT(0)
                    if self._dpi(hmon, 0, ctypes.byref(dx), ctypes.byref(dy)) == 0 and dx.value:
                        scale = dx.value / 96.0
                r = mi.rcMonitor
                return r.left, r.top, r.right, r.bottom, min(max(scale, 1.0), 5.0)
        except Exception:
            pass
        vx, vy, vw, vh = self.virtual_screen()
        return vx, vy, vx + vw, vy + vh, 1.0

    def add_exstyle(self, hwnd, bits):
        cur = self._get(hwnd, _GWL_EXSTYLE) & 0xFFFFFFFF
        if cur & bits != bits:
            self._set(hwnd, _GWL_EXSTYLE, cur | bits)
            self.user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, _SWP_FLAGS)


_W32 = None


def _win32():
    global _W32
    if _W32 is None:
        _W32 = _Win32()
    return _W32


# ---------------------------------------------------------------- helpers --

def _num(v):
    """A finite real number, or raise (bools are rejected)."""
    if v is None or isinstance(v, bool):
        raise ValueError("not a number")
    f = float(v)
    if not math.isfinite(f) or abs(f) > _MAX_COORD:
        raise ValueError("out of range")
    return f


def _opt(d, key, default, lo, hi):
    """Optional numeric key: default when missing or invalid, clamped to [lo, hi]."""
    try:
        f = _num(d[key])
    except Exception:
        return default
    return min(max(f, lo), hi)


def _color(value, default):
    """Colour name / #RRGGBB / #RGB -> '#RRGGBB'; anything else -> default colour."""
    out = None
    if isinstance(value, str):
        v = value.strip()
        low = v.lower()
        low = _ALIASES.get(low, low)
        if low in COLORS:
            out = COLORS[low]
        elif _HEX6.match(v):
            out = v.upper()
        elif _HEX3.match(v):
            out = ("#" + "".join(ch * 2 for ch in v[1:])).upper()
    if out is None:
        out = COLORS.get(default, default)
    if out == KEY_COLOR:
        out = _KEY_SUBSTITUTE
    return out


def _lum(hex_color):
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255.0


def _halo_for(hex_color):
    return _HALO_LIGHT if _lum(hex_color) < 0.25 else _HALO_DARK


# ---------------------------------------------------------------- overlay --

class Overlay:
    """Transparent click-through drawing layer over the whole virtual screen.

    root: the application's tk.Tk().  Nothing is visible until draw() is
    called with at least one valid shape.
    """

    def __init__(self, root):
        self._root = root
        self._w32 = _win32()
        self._after_id = None
        self._visible = False
        self._fonts = {}
        self._geom = None
        self._ox = 0
        self._oy = 0
        self._seq = 0

        win = tk.Toplevel(root, bg=KEY_COLOR, bd=0, highlightthickness=0, takefocus=0)
        win.withdraw()                      # before the first idle map: never flashes
        win.overrideredirect(True)
        win.title("Skyglow overlay")
        win.attributes("-topmost", True)
        win.attributes("-transparentcolor", KEY_COLOR)   # also makes the window WS_EX_LAYERED
        self._win = win
        self._canvas = tk.Canvas(win, bg=KEY_COLOR, bd=0, highlightthickness=0, takefocus=0)
        self._canvas.pack(fill="both", expand=True)
        self._fit()
        try:
            win.update_idletasks()          # lets Tk create the (hidden) wrapper HWND
        except tk.TclError:
            pass
        self._apply_exstyle()

    # ------------------------------------------------------------ public --

    @property
    def visible(self) -> bool:
        """True while the layer is shown (something is drawn on screen)."""
        return self._visible

    @property
    def hwnd(self) -> int:
        """Real top-level HWND of the layer (0 if Tk has not created it yet)."""
        try:
            return int(self._w32.user32.GetParent(self._win.winfo_id()) or 0)
        except Exception:
            return 0

    def draw(self, shapes, seconds=None, clear_first=True):
        """Draw a list of shape dicts (absolute screen pixels).

        seconds: None = stay until clear(); a number = hide after that many
        seconds.  clear_first=False adds to what is already drawn.  A pending
        auto-hide timer is always cancelled.  Never raises; invalid shapes
        are skipped.
        """
        try:
            self._cancel_timer()
            if clear_first:
                self._canvas.delete("all")
            self._fit()
            if isinstance(shapes, dict):
                shapes = [shapes]
            if not isinstance(shapes, (list, tuple)):
                shapes = []
            for s in shapes[:_MAX_SHAPES]:
                if not isinstance(s, dict):
                    continue
                self._seq += 1
                tag = "s%d" % self._seq
                try:
                    self._draw_one(s, tag)
                except Exception:
                    try:
                        self._canvas.delete(tag)   # drop a half-drawn shape
                    except Exception:
                        pass
            if not self._canvas.find_all():
                self._hide()
                return
            self._show()
            ms = None
            try:
                if seconds is not None:
                    ms = int(_num(seconds) * 1000)
            except Exception:
                ms = None
            if ms is not None:
                if ms <= 0:
                    self.clear()
                else:
                    self._after_id = self._root.after(ms, self._on_timeout)
        except Exception:
            pass

    def clear(self):
        """Remove everything and hide the layer.  Never raises."""
        try:
            self._cancel_timer()
            self._canvas.delete("all")
        except Exception:
            pass
        self._hide()

    def destroy(self):
        """Optional: dispose of the layer (the root destroying itself is enough)."""
        self.clear()
        try:
            self._win.destroy()
        except Exception:
            pass

    # ----------------------------------------------------------- window --

    def _on_timeout(self):
        self._after_id = None
        self.clear()

    def _cancel_timer(self):
        aid, self._after_id = self._after_id, None
        if aid is not None:
            try:
                self._root.after_cancel(aid)
            except Exception:
                pass

    def _fit(self):
        """Size the layer to the virtual screen (re-read: monitors can change)."""
        vx, vy, vw, vh = self._w32.virtual_screen()
        self._ox, self._oy = vx, vy
        geom = "%dx%d+%d+%d" % (vw, vh, vx, vy)     # "+-1920+0" = negative origin
        if geom != self._geom:
            self._win.maxsize(vw, vh)
            self._win.geometry(geom)
            self._geom = geom

    def _apply_exstyle(self):
        """Click-through / no-activate / no-taskbar bits on the real HWND.
        Re-checked on every show because Tk may rebuild its wrapper window."""
        hwnd = self.hwnd
        if hwnd:
            try:
                self._w32.add_exstyle(hwnd, _EX_BITS)
            except Exception:
                pass

    def _show(self):
        self._apply_exstyle()
        if not self._visible:
            self._win.deiconify()           # Tk maps with SW_SHOWNOACTIVATE
            self._visible = True
        self._win.update_idletasks()        # map + paint now, idle tasks only
        self._apply_exstyle()
        self._win.lift()                    # top of the topmost band, SWP_NOACTIVATE

    def _hide(self):
        self._visible = False
        try:
            self._win.withdraw()
        except Exception:
            pass

    # ---------------------------------------------------------- drawing --

    def _font(self, family, px, weight="normal"):
        key = (family, px, weight)
        f = self._fonts.get(key)
        if f is None:
            f = tkfont.Font(root=self._root, family=family, size=-px, weight=weight)
            self._fonts[key] = f
        return f

    def _disc(self, x, y, r, fill, tag):
        self._canvas.create_oval(x - r, y - r, x + r, y + r, fill=fill, outline="", tags=(tag,))

    def _round_rect(self, x0, y0, x1, y1, r, fill, tag):
        """Filled rounded rectangle as ONE plain polygon (hard edges, no smoothing,
        and no seams between corner and side pieces)."""
        c = self._canvas
        r = max(0.0, min(float(r), (x1 - x0) / 2.0, (y1 - y0) / 2.0))
        if r < 1:
            c.create_rectangle(x0, y0, x1, y1, fill=fill, outline="", tags=(tag,))
            return
        steps = max(4, int(r))
        pts = []
        # clockwise from the top-right corner; screen y grows downwards
        for ccx, ccy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0),
                             (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
            for i in range(steps + 1):
                a = math.radians(a0 + 90.0 * i / steps)
                pts.append(ccx + r * math.cos(a))
                pts.append(ccy + r * math.sin(a))
        c.create_polygon(pts, fill=fill, outline="", tags=(tag,))

    def _draw_one(self, s, tag):
        t = s.get("t")
        fn = self._SHAPES.get(t.strip().lower()) if isinstance(t, str) else None
        if fn is not None:
            fn(self, s, tag)

    def _pt(self, s, kx, ky):
        """Required screen point -> (screen x, screen y, canvas x, canvas y)."""
        sx, sy = _num(s[kx]), _num(s[ky])
        return sx, sy, int(round(sx - self._ox)), int(round(sy - self._oy))

    def _halo_px(self, sx, sy):
        return max(2, int(round(1.5 * self._w32.monitor_at(sx, sy)[4])))

    def _s_dot(self, s, tag):
        sx, sy, x, y = self._pt(s, "x", "y")
        r = int(round(_opt(s, "r", 10, 1, 2000)))
        col = _color(s.get("color"), "red")
        h = self._halo_px(sx, sy)
        self._disc(x, y, r + h, _halo_for(col), tag)
        self._disc(x, y, r, col, tag)

    def _s_circle(self, s, tag):
        sx, sy, x, y = self._pt(s, "x", "y")
        r = int(round(_opt(s, "r", 40, 2, 5000)))
        w = int(round(_opt(s, "width", 4, 1, 60)))
        col = _color(s.get("color"), "red")
        h = self._halo_px(sx, sy)
        box = (x - r, y - r, x + r, y + r)
        self._canvas.create_oval(*box, outline=_halo_for(col), width=w + 2 * h, tags=(tag,))
        self._canvas.create_oval(*box, outline=col, width=w, tags=(tag,))

    def _s_box(self, s, tag):
        sx, sy, x, y = self._pt(s, "x", "y")
        bw, bh = _num(s["w"]), _num(s["h"])
        if bw == 0 or bh == 0:
            raise ValueError("empty box")
        x1, y1 = int(round(x + bw)), int(round(y + bh))
        x0, x1 = min(x, x1), max(x, x1)
        y0, y1 = min(y, y1), max(y, y1)
        w = int(round(_opt(s, "width", 4, 1, 60)))
        col = _color(s.get("color"), "red")
        h = self._halo_px(sx, sy)
        self._canvas.create_rectangle(x0, y0, x1, y1, outline=_halo_for(col), width=w + 2 * h, tags=(tag,))
        self._canvas.create_rectangle(x0, y0, x1, y1, outline=col, width=w, tags=(tag,))

    def _s_line(self, s, tag):
        sx, sy, x1, y1 = self._pt(s, "x1", "y1")
        _, _, x2, y2 = self._pt(s, "x2", "y2")
        w = int(round(_opt(s, "width", 4, 1, 60)))
        col = _color(s.get("color"), "red")
        h = self._halo_px(sx, sy)
        if x1 == x2 and y1 == y2:
            raise ValueError("zero-length line")
        self._canvas.create_line(x1, y1, x2, y2, fill=_halo_for(col), width=w + 2 * h,
                                 capstyle="round", tags=(tag,))
        self._canvas.create_line(x1, y1, x2, y2, fill=col, width=w, capstyle="round", tags=(tag,))

    def _s_arrow(self, s, tag):
        _, _, x1, y1 = self._pt(s, "x1", "y1")
        sx, sy, x2, y2 = self._pt(s, "x2", "y2")
        w = int(round(_opt(s, "width", 5, 1, 60)))
        col = _color(s.get("color"), "red")
        halo = _halo_for(col)
        h = self._halo_px(sx, sy)
        length = math.hypot(x2 - x1, y2 - y1)
        if length < 2:
            raise ValueError("zero-length arrow")
        ux, uy = (x2 - x1) / length, (y2 - y1) / length
        head_len = max(4.0 * w + 6.0, 16.0)          # tip sits exactly on (x2, y2)
        head_half = max(2.2 * w + 3.0, 9.0)
        if head_len > length:                        # very short arrow: head only
            head_half *= length / head_len
            head_len = length
        bx, by = x2 - ux * head_len, y2 - uy * head_len
        head = (x2, y2,
                bx - uy * head_half, by + ux * head_half,
                bx + uy * head_half, by - ux * head_half)
        # the shaft ends inside the head so its round cap never pokes out
        ex, ey = x2 - ux * head_len * 0.6, y2 - uy * head_len * 0.6
        shaft = length > head_len + 1
        c = self._canvas
        if shaft:
            c.create_line(x1, y1, ex, ey, fill=halo, width=w + 2 * h, capstyle="round", tags=(tag,))
        c.create_polygon(*head, fill=halo, outline=halo, width=2 * h, joinstyle="round", tags=(tag,))
        if shaft:
            c.create_line(x1, y1, ex, ey, fill=col, width=w, capstyle="round", tags=(tag,))
        c.create_polygon(*head, fill=col, outline="", tags=(tag,))

    def _s_text(self, s, tag):
        sx, sy, _, _ = self._pt(s, "x", "y")
        text = s.get("text")
        if text is None or isinstance(text, (dict, list, tuple, set, bytes)):
            raise ValueError("no text")
        text = str(text).strip()[:_MAX_TEXT]
        if not text:
            raise ValueError("empty text")
        left, top, right, bottom, scale = self._w32.monitor_at(sx, sy)
        col = _color(s.get("color"), "white")
        dark_text = _lum(col) < 0.35                  # dark text gets a light label
        bg = _LABEL_BG_LIGHT if dark_text else _LABEL_BG
        border = _LABEL_BORDER_LIGHT if dark_text else _LABEL_BORDER
        px = max(8, int(round(_opt(s, "size", 16, 6, 200) * scale)))
        font = self._font(_LABEL_FONT, px)
        pad_x = max(6, int(round(px * 0.60)))
        pad_y = max(3, int(round(px * 0.32)))
        b = max(1, int(round(scale)))                 # border thickness
        margin = max(2, int(round(4 * scale)))
        wrap = max(60, min(int(round(560 * scale)), (right - left) - 2 * (margin + pad_x + b)))
        c = self._canvas
        item = c.create_text(0, 0, text=text, font=font, fill=col, anchor="nw",
                             width=wrap, justify="left", tags=(tag,))
        bx0, by0, bx1, by1 = c.bbox(item)
        tw, th = bx1 - bx0, by1 - by0
        lw, lh = tw + 2 * (pad_x + b), th + 2 * (pad_y + b)
        # keep the whole label on the monitor that contains (x, y)
        lx = int(round(min(max(sx, left + margin), max(left + margin, right - margin - lw))))
        ly = int(round(min(max(sy, top + margin), max(top + margin, bottom - margin - lh))))
        x0, y0 = lx - self._ox, ly - self._oy
        rad = max(4, int(round(px * 0.45)))
        self._round_rect(x0, y0, x0 + lw, y0 + lh, rad + b, border, tag)
        self._round_rect(x0 + b, y0 + b, x0 + lw - b, y0 + lh - b, rad, bg, tag)
        c.move(item, x0 + b + pad_x - bx0, y0 + b + pad_y - by0)
        c.tag_raise(item)

    def _s_number(self, s, tag):
        sx, sy, x, y = self._pt(s, "x", "y")
        n = s.get("n", 1)
        if isinstance(n, bool) or isinstance(n, (dict, list, tuple, set, bytes)) or n is None:
            raise ValueError("bad number")
        if isinstance(n, float) and n.is_integer():
            n = int(n)
        label = str(n).strip()[:4]
        if not label:
            raise ValueError("empty number")
        scale = self._w32.monitor_at(sx, sy)[4]
        col = _color(s.get("color"), "red")
        fg = _DARK_TEXT if _lum(col) > 0.7 else _LIGHT_TEXT
        px = max(8, int(round(_opt(s, "size", 16, 6, 200) * scale)))
        font = self._font(_BADGE_FONT, px, "bold")
        # the disc always contains the whole text (never text over the colour key)
        need = int(math.ceil(font.measure(label) / 2.0 + px * 0.35))
        r = max(int(round(_opt(s, "r", 14, 4, 500) * scale)), need)
        h = max(2, int(round(1.5 * scale)))
        self._disc(x, y, r + h, _halo_for(col), tag)
        self._disc(x, y, r, col, tag)
        self._canvas.create_text(x, y, text=label, font=font, fill=fg, anchor="center", tags=(tag,))

    _SHAPES = {
        "dot": _s_dot,
        "circle": _s_circle,
        "box": _s_box,
        "arrow": _s_arrow,
        "line": _s_line,
        "text": _s_text,
        "number": _s_number,
    }
