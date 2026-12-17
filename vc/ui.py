"""On-screen indicator ("pillola") at the bottom-centre of the screen.

Never takes focus, clicks pass through it, not in the taskbar / Alt-Tab.

* Short status ("Ti ascolto...", "Apro Spotify") -> the compact one-line pill.
* Longer text -> a readable panel: word-wrapped (~76 chars/line, max 760 px at
  100 %), growing upward from the same bottom-centre anchor.  Nothing is ever
  truncated: if the text would be taller than ~45 % of the screen the font
  steps down (16 -> 15 -> 14 px) and then the text is split into pages with a
  small "1/3" marker; pages advance by themselves after their reading time
  (or with next_page()).

Timing when hide_ms is None:
  "done" / "info" / "error" (and unknown states) hide after the reading time
  (280 ms per word, min 1.6 s, max 20 s, per page); "listen" / "think" /
  "confirm" stay until replaced or hide().
sticky=True: stays until hide() or a new post(); shows a dim "Esc per chiudere".

All public methods are thread-safe (they only put items on a queue that the
tk thread polls every POLL_MS ms).
"""
import ctypes
import math
import queue
import re
import threading
import tkinter as tk
import tkinter.font as tkfont
from ctypes import wintypes

KEY = "#010203"       # colour made transparent
BG = "#15171C"
FG = "#F2F3F5"
DIM = "#80868F"       # page marker / Esc hint (about 5:1 on BG)
DOT = {"listen": "#FF5A4F", "think": "#F5B642", "done": "#3DDC84", "error": "#FF5A4F",
       "confirm": "#5AA9FF", "info": "#9AA0A6"}

STAY_STATES = ("listen", "think", "confirm")   # no auto-hide when hide_ms is None
MS_PER_WORD = 280
MIN_MS = 1600
MAX_MS = 20000
POLL_MS = 20

FONT_FAMILY = "Segoe UI"
PANEL_MAX_W = 760          # px at 100 %
PANEL_CHARS = 76           # target characters per line
PANEL_SIZES = (16, 15, 14)  # px at 100 %, tried in order before paginating
SMALL_PX = 12              # marker / hint
MAX_H_FRAC = 0.45          # panel never taller than this fraction of the monitor
HINT = "Esc per chiudere"
_SAMPLE = "La risposta di Skyglow arriva qui: scritta in italiano, con accenti e parole normali."

# Win32
_GWL_EXSTYLE = -20
_EX_BITS = 0x08000000 | 0x80 | 0x20 | 0x80000   # NOACTIVATE | TOOLWINDOW | TRANSPARENT | LAYERED
_SWP_FLAGS = 0x0001 | 0x0002 | 0x0004 | 0x0010 | 0x0020  # NOSIZE|NOMOVE|NOZORDER|NOACTIVATE|FRAMECHANGED

_CTRL = re.compile(r"[\x00-\x09\x0b-\x1f\x7f]")
_SPACES = re.compile(r"[    ]+")


def clean_text(text):
    """What is shown: ** and backticks removed, newlines kept, runs of spaces
    collapsed, at most one blank line in a row, no leading/trailing blanks."""
    s = "" if text is None else str(text)
    s = s.replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ")
    s = s.replace("**", "").replace("`", "")
    s = _CTRL.sub("", s)
    out = []
    for ln in s.split("\n"):
        ln = _SPACES.sub(" ", ln).strip()
        if not ln and (not out or not out[-1]):
            continue
        out.append(ln)
    while out and not out[-1]:
        out.pop()
    return "\n".join(out)


def _clamp_ms(words, ms_per_word=MS_PER_WORD, min_ms=MIN_MS, max_ms=MAX_MS):
    return int(min(max(words * ms_per_word, min_ms), max_ms))


def reading_ms(text, state="done", ms_per_word=MS_PER_WORD, min_ms=MIN_MS, max_ms=MAX_MS):
    """Auto-hide delay for a whole text when hide_ms is None (None = stays)."""
    if state in STAY_STATES:
        return None
    return _clamp_ms(len(clean_text(text).split()), ms_per_word, min_ms, max_ms)


def wrap_lines(text, font, width):
    """Greedy word wrap with font metrics.

    Returns [(line, sep)], sep being what followed the line in the text:
    "\\n" (hard break), " " (soft wrap), "" (a too-long word split) or None
    for the very last line, so "".join(l + (s or "") for l, s in lines) == text.
    """
    out = []
    width = max(1, int(width))
    for para in text.split("\n"):
        cur = ""
        for w in para.split(" "):
            if not w:
                continue
            cand = w if not cur else cur + " " + w
            if font.measure(cand) <= width:
                cur = cand
                continue
            if cur:
                out.append((cur, " "))
                cur = ""
            while len(w) > 1 and font.measure(w) > width:   # e.g. a long URL
                lo, hi = 1, len(w) - 1
                while lo < hi:
                    mid = (lo + hi + 1) // 2
                    if font.measure(w[:mid]) <= width:
                        lo = mid
                    else:
                        hi = mid - 1
                out.append((w[:lo], ""))
                w = w[lo:]
            cur = w
        out.append((cur, "\n"))
    if out:
        out[-1] = (out[-1][0], None)
    return out or [("", None)]


class _W32:
    """Own user32/shcore handles (argtypes do not leak into ctypes.windll)."""

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

    def __init__(self):
        u = ctypes.WinDLL("user32", use_last_error=True)
        self.u = u
        u.GetParent.argtypes = [wintypes.HWND]
        u.GetParent.restype = wintypes.HWND
        if hasattr(u, "GetWindowLongPtrW"):
            self._get, self._set = u.GetWindowLongPtrW, u.SetWindowLongPtrW
        else:
            self._get, self._set = u.GetWindowLongW, u.SetWindowLongW
        self._get.argtypes = [wintypes.HWND, ctypes.c_int]
        self._get.restype = ctypes.c_ssize_t
        self._set.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
        self._set.restype = ctypes.c_ssize_t
        u.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, wintypes.UINT]
        u.SetWindowPos.restype = wintypes.BOOL
        u.GetForegroundWindow.argtypes = []
        u.GetForegroundWindow.restype = wintypes.HWND
        u.SetForegroundWindow.argtypes = [wintypes.HWND]
        u.SetForegroundWindow.restype = wintypes.BOOL
        u.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
        u.MonitorFromPoint.restype = wintypes.HMONITOR
        u.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(self.MONITORINFO)]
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

    def primary(self):
        """(monitor rect, work rect, scale) of the primary monitor."""
        hmon = self.u.MonitorFromPoint(wintypes.POINT(0, 0), 1)   # MONITOR_DEFAULTTOPRIMARY
        mi = self.MONITORINFO()
        mi.cbSize = ctypes.sizeof(mi)
        if not hmon or not self.u.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            raise OSError("GetMonitorInfo failed")
        scale = 1.0
        if self._dpi is not None:
            dx, dy = wintypes.UINT(0), wintypes.UINT(0)
            if self._dpi(hmon, 0, ctypes.byref(dx), ctypes.byref(dy)) == 0 and dx.value:
                scale = dx.value / 96.0
        m, w = mi.rcMonitor, mi.rcWork
        return ((m.left, m.top, m.right, m.bottom), (w.left, w.top, w.right, w.bottom),
                min(max(scale, 1.0), 5.0))

    def add_exstyle(self, hwnd, bits):
        cur = self._get(hwnd, _GWL_EXSTYLE) & 0xFFFFFFFF
        if cur & bits != bits:
            self._set(hwnd, _GWL_EXSTYLE, cur | bits)
            self.u.SetWindowPos(hwnd, None, 0, 0, 0, 0, _SWP_FLAGS)


class Indicator:
    def __init__(self):
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            pass
        try:
            self._w32 = _W32()
        except Exception:
            self._w32 = None
        prev_fg = None
        try:
            prev_fg = self._w32.u.GetForegroundWindow() if self._w32 else None
        except Exception:
            pass
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.config(bg=KEY)
        self.root.attributes("-transparentcolor", KEY)
        self.font = tkfont.Font(family=FONT_FAMILY, size=11)          # the compact pill (unchanged)
        self.canvas = tk.Canvas(self.root, bg=KEY, highlightthickness=0, bd=0, takefocus=0)
        self.canvas.pack(fill="both", expand=True)
        self.q = queue.Queue()
        self.overlay = None
        # tunables (instance attributes so tests / config can change them)
        self.ms_per_word, self.min_ms, self.max_ms = MS_PER_WORD, MIN_MS, MAX_MS
        self._fonts = {}
        self._hide_job = None
        self._page_job = None
        self._styled = False
        # what is on screen (written on the tk thread only)
        self._showing = False
        self._text = ""
        self._state = None
        self._sticky = False
        self._hide_ms = None
        self._mode = None          # "pill" | "panel"
        self._lines = []           # pages: list of [(line, sep)]
        self._page = 0
        self._layout = None
        try:
            self.root.update_idletasks()
            self._style()
            # Creating Tk makes its hidden root window the foreground window: give the focus
            # back to whatever had it, so the indicator never holds the keyboard.
            if self._w32 and prev_fg and self._w32.u.GetForegroundWindow() == self._hwnd():
                self._w32.u.SetForegroundWindow(prev_fg)
        except Exception:
            pass
        self.root.after(POLL_MS, self._poll)

    # ------------------------------------------------------------ thread-safe API --
    def post(self, state, text, hide_ms=None, sticky=False):
        self.q.put(("show", state, text, hide_ms, bool(sticky)))

    def hide(self):
        self.q.put(("hide",))

    def next_page(self):
        """Next page; past the last page: back to 1 if it must stay, else hide."""
        self.q.put(("next",))

    def draw(self, shapes, seconds=None):
        """Draw circles/arrows/labels over the screen (absolute screen pixels)."""
        self.q.put(("draw", shapes, seconds))

    def clear_draw(self):
        self.q.put(("clear_draw",))

    def quit(self):
        self.q.put(("quit",))

    def run(self):
        self.root.mainloop()

    # read-only state (plain attribute reads: safe from any thread)
    @property
    def text(self):
        """Cleaned text currently shown ("" when hidden)."""
        return self._text

    @property
    def showing(self):
        return self._showing

    @property
    def sticky(self):
        return self._sticky

    @property
    def page(self):
        """1-based current page (0 when hidden)."""
        return self._page

    @property
    def pages(self):
        """Number of pages (0 when hidden)."""
        return len(self._lines) if self._showing else 0

    # ------------------------------------------------------------ tk thread --
    def _poll(self):
        try:
            while True:
                item = self.q.get_nowait()
                kind = item[0]
                try:
                    if kind == "show":
                        self._show(*item[1:])
                    elif kind == "hide":
                        self._do_hide()
                    elif kind == "next":
                        self._next()
                    elif kind in ("draw", "clear_draw"):
                        try:
                            if self.overlay is None:
                                from .overlay import Overlay
                                self.overlay = Overlay(self.root)
                            if kind == "draw":
                                self.overlay.draw(item[1], item[2])
                            else:
                                self.overlay.clear()
                        except Exception as e:
                            print("overlay error:", e)
                    elif kind == "call":                 # tests: run fn on the tk thread
                        _, fn, box, evt = item
                        try:
                            box["value"] = fn()
                        except Exception as e:
                            box["error"] = e
                        evt.set()
                    elif kind == "quit":
                        self._cancel_timers()
                        self.root.destroy()
                        return
                except tk.TclError as e:
                    print("ui error:", e)
        except queue.Empty:
            pass
        self.root.after(POLL_MS, self._poll)

    def _call(self, fn, timeout=5.0):
        """Run fn() on the tk thread and return its result (for tests/diagnostics)."""
        box, evt = {}, threading.Event()
        self.q.put(("call", fn, box, evt))
        if not evt.wait(timeout):
            raise TimeoutError("tk thread did not answer")
        if "error" in box:
            raise box["error"]
        return box.get("value")

    # -- window --
    def _hwnd(self):
        try:
            return int(self._w32.u.GetParent(self.root.winfo_id()) or 0) if self._w32 else 0
        except Exception:
            return 0

    def _style(self):
        """Click-through / no-activate / no-taskbar bits on the real HWND (re-checked on
        every show: Tk may rebuild its wrapper window)."""
        hwnd = self._hwnd()
        if hwnd:
            try:
                self._w32.add_exstyle(hwnd, _EX_BITS)
                self._styled = True
            except Exception:
                pass

    def _monitor(self):
        try:
            return self._w32.primary()
        except Exception:
            sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
            return (0, 0, sw, sh), (0, 0, sw, sh), 1.0

    def _font(self, px):
        f = self._fonts.get(px)
        if f is None:
            f = tkfont.Font(root=self.root, family=FONT_FAMILY, size=-px)
            self._fonts[px] = f
        return f

    def _cancel_timers(self):
        for name in ("_hide_job", "_page_job"):
            job = getattr(self, name)
            setattr(self, name, None)
            if job is not None:
                try:
                    self.root.after_cancel(job)
                except Exception:
                    pass

    def _do_hide(self):
        self._cancel_timers()
        try:
            if self._showing:              # leave a blank (transparent) surface, never stale text
                self.canvas.delete("all")
                self.canvas.update_idletasks()
            self.root.withdraw()
        except Exception:
            pass
        self._showing = False
        self._text = ""
        self._sticky = False
        self._page = 0
        self._lines = []
        self._mode = None

    # -- show --
    def _show(self, state, text, hide_ms=None, sticky=False):
        self._cancel_timers()
        text = clean_text(text)
        (ml, mt, mr, mb), (wl, wt, wr, wb), s = self._monitor()
        mw, mh = mr - ml, mb - mt
        # bottom anchor: same as the old pill (8.5 % above the screen bottom), above the taskbar
        bottom = min(mb - int(mh * 0.085), wb - int(round(12 * s)))
        max_w = min(int(round(PANEL_MAX_W * s)), mw - int(round(80 * s)))
        small = self._font(max(9, int(round(SMALL_PX * s))))
        hint_w = small.measure(HINT) if sticky else 0
        L = {"mon": (ml, mt, mr, mb), "bottom": bottom, "s": s, "small": small, "hint_w": hint_w}

        tw = self.font.measure(text)
        pill_extra = (hint_w + int(round(20 * s))) if sticky else 0
        if "\n" not in text and tw + 64 + pill_extra <= max_w:
            self._mode = "pill"
            self._lines = [[(text, None)]]
        else:
            self._mode = "panel"
            self._layout_panel(text, L, max_w, max(1, bottom - wt - int(round(12 * s))), sticky)
        self._layout = L
        self._state, self._text, self._sticky, self._hide_ms = state, text, bool(sticky), hide_ms
        self._page = 1
        self._render()
        self._appear()
        self._schedule()

    def _layout_panel(self, text, L, max_w, room_h, sticky):
        s = L["s"]
        pad_x = int(round(22 * s))
        pad_t = int(round(15 * s))
        pad_b = int(round(15 * s))
        dot_r = max(3, int(round(5 * s)))
        text_x = pad_x + 2 * dot_r + int(round(12 * s))
        foot_h = L["small"].metrics("linespace") + int(round(8 * s))
        avail_h = min(int((L["mon"][3] - L["mon"][1]) * MAX_H_FRAC), room_h)
        chosen = None
        for px in PANEL_SIZES:
            f = self._font(max(9, int(round(px * s))))
            line_h = max(f.metrics("linespace"), int(round(px * s * 1.5)))
            avg = f.measure(_SAMPLE) / float(len(_SAMPLE))
            wrap = int(min(max_w - text_x - pad_x, round(avg * PANEL_CHARS)))
            lines = wrap_lines(text, f, wrap)
            body = avail_h - pad_t - pad_b - (foot_h if sticky else 0)
            chosen = (f, line_h, wrap, lines)
            if len(lines) * line_h <= body:
                pages = [lines]
                break
        else:   # smallest size still too tall: paginate (footer always present)
            f, line_h, wrap, lines = chosen
            cap = max(1, (avail_h - pad_t - pad_b - foot_h) // line_h)
            n = -(-len(lines) // cap)
            per = -(-len(lines) // n)          # balanced pages: the last one is not a stub
            pages = [lines[i:i + per] for i in range(0, len(lines), per)]
            for k in range(1, len(pages)):     # avoid a page starting with a blank line
                while len(pages[k]) > 1 and not pages[k][0][0] and len(pages[k - 1]) < cap:
                    pages[k - 1].append(pages[k].pop(0))
        f, line_h, wrap, _ = chosen
        footer = sticky or len(pages) > 1
        widest = max(f.measure(l) for p in pages for l, _ in p)
        marker_w = L["small"].measure("%d/%d" % (len(pages), len(pages))) if len(pages) > 1 else 0
        foot_need = marker_w + L["hint_w"] + (int(round(24 * s)) if marker_w and L["hint_w"] else 0)
        inner = max(widest, foot_need, int(round(120 * s)))
        w = min(text_x + inner + pad_x, max_w)
        rows = max(len(p) for p in pages)
        h = pad_t + rows * line_h + (foot_h if footer else 0) + pad_b
        L.update(font=f, line_h=line_h, wrap=wrap, pad_x=pad_x, pad_t=pad_t, dot_r=dot_r,
                 text_x=text_x, foot_h=foot_h, footer=footer, w=w, h=h, pad_b=pad_b)
        self._lines = pages

    def _render(self):
        L = self._layout
        c = self.canvas
        c.delete("all")
        ml, mt, mr, mb = L["mon"]
        s = L["s"]
        color = DOT.get(self._state, DOT["info"])
        if self._mode == "pill":
            text = self._lines[0][0][0]
            tw = self.font.measure(text)
            h = self.font.metrics("linespace") + 26
            extra = (L["hint_w"] + int(round(20 * s))) if self._sticky else 0
            w = min(max(200, tw + 64 + extra), (mr - ml) - 80)
            x, y = ml + ((mr - ml) - w) // 2, L["bottom"] - h
            self.root.geometry("%dx%d+%d+%d" % (w, h, x, y))
            r = h // 2
            c.create_oval(0, 0, h, h, fill=BG, outline=BG)
            c.create_oval(w - h, 0, w, h, fill=BG, outline=BG)
            c.create_rectangle(r, 0, w - r, h, fill=BG, outline=BG)
            d = 5
            c.create_oval(r - d, r - d, r + d, r + d, fill=color, outline="")
            c.create_text(r + 16, r, text=text, fill=FG, font=self.font, anchor="w",
                          tags=("body", "sep_end"))
            if self._sticky:
                c.create_text(w - r + 6, r, text=HINT, fill=DIM, font=L["small"], anchor="e", tags=("hint",))
            return
        w, h = L["w"], L["h"]
        x, y = ml + ((mr - ml) - w) // 2, L["bottom"] - h
        self.root.geometry("%dx%d+%d+%d" % (w, h, x, y))
        _round_rect(c, 0, 0, w, h, int(round(18 * s)), BG)
        f, line_h, pad_t = L["font"], L["line_h"], L["pad_t"]
        dr = L["dot_r"]
        dot_cx = L["pad_x"] + dr
        dot_cy = pad_t + line_h // 2
        c.create_oval(dot_cx - dr, dot_cy - dr, dot_cx + dr, dot_cy + dr, fill=color, outline="")
        off = (line_h - f.metrics("linespace")) // 2
        ty = pad_t
        for line, sep in self._lines[self._page - 1]:
            tag = {"\n": "sep_nl", " ": "sep_sp", "": "sep_none"}.get(sep, "sep_end")
            if line:
                c.create_text(L["text_x"], ty + off, text=line, fill=FG, font=f, anchor="nw",
                              tags=("body", tag))
            else:   # blank line: keep its place in the text without drawing anything
                c.create_text(L["text_x"], ty + off, text="", font=f, anchor="nw", tags=("body", tag))
            ty += line_h
        if L["footer"]:
            fy = h - L["pad_b"] - L["foot_h"] + int(round(8 * s)) + L["small"].metrics("linespace") // 2
            n = len(self._lines)
            if n > 1:
                c.create_text(L["text_x"], fy, text="%d/%d" % (self._page, n), fill=DIM,
                              font=L["small"], anchor="w", tags=("marker",))
            if self._sticky:
                c.create_text(w - L["pad_x"], fy, text=HINT, fill=DIM, font=L["small"], anchor="e",
                              tags=("hint",))

    def _appear(self):
        self._style()
        if not self._showing or self.root.state() == "withdrawn":
            self.root.deiconify()
        self._showing = True
        self.root.lift()
        # update(), not update_idletasks(): the resize / WM_PAINT of the new geometry are window
        # events, and without processing them now the old content (and black for any new area)
        # stays on screen until the next poll.  No poll timer is pending while _poll runs, and the
        # hide/page timers are only set after this, so nothing of ours can re-enter here.
        self.root.update()
        self._style()

    # -- timing --
    def _page_ms(self, idx):
        words = sum(len(l.split()) for l, _ in self._lines[idx])
        return _clamp_ms(words, self.ms_per_word, self.min_ms, self.max_ms)

    def _schedule(self):
        self._cancel_timers()
        if not self._showing:
            return
        n = len(self._lines)
        if self._page < n:                         # more pages: always advance by itself
            self._page_job = self.root.after(self._page_ms(self._page - 1), self._auto_next)
            return
        if self._sticky:
            return
        ms = None
        if self._hide_ms:
            ms = int(self._hide_ms)
            if self._mode == "panel":              # never hide a long text before it can be read
                ms = max(ms, self._page_ms(self._page - 1))
        elif self._state not in STAY_STATES:
            ms = self._page_ms(self._page - 1)
        if ms:
            self._hide_job = self.root.after(ms, self._on_hide_timer)

    def _on_hide_timer(self):
        self._hide_job = None
        self._do_hide()

    def _auto_next(self):
        self._page_job = None
        if self._showing and self._page < len(self._lines):
            self._page += 1
            self._render()
            self.root.update_idletasks()
            self._schedule()

    def _next(self):
        if not self._showing:
            return
        n = len(self._lines)
        if self._page < n:
            self._page += 1
        elif self._sticky or (self._state in STAY_STATES and not self._hide_ms):
            if n == 1:
                return
            self._page = 1
        else:
            self._do_hide()
            return
        self._render()
        self.root.update_idletasks()
        self._schedule()


def _round_rect(c, x0, y0, x1, y1, r, fill):
    """Filled rounded rectangle as one polygon (crisp edges, no seams)."""
    r = max(0.0, min(float(r), (x1 - x0) / 2.0, (y1 - y0) / 2.0))
    if r < 1:
        c.create_rectangle(x0, y0, x1, y1, fill=fill, outline="")
        return
    steps = max(4, int(r))
    pts = []
    for cx, cy, a0 in ((x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        for i in range(steps + 1):
            a = math.radians(a0 + 90.0 * i / steps)
            pts.append(cx + r * math.cos(a))
            pts.append(cy + r * math.sin(a))
    c.create_polygon(pts, fill=fill, outline="")
