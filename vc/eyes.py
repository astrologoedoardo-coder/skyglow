"""Eyes of Skyglow: capture what the user sees and hand it to the AI as a small JPEG.

    shot = grab()                    # the foreground window
    shot = grab(hwnd)                # a specific window
    shot = screen_shot()             # the whole primary monitor
    sx, sy = shot.to_screen(x, y)    # image pixel -> absolute screen pixel (for vc.mouse)

All coordinates are physical screen pixels: the module makes the process
per-monitor DPI aware at import (if it is not already) so that window
rectangles, captured pixels and mouse positions all use the same units.
"""
from __future__ import annotations

import base64
import ctypes
import io
import time
from ctypes import wintypes
from dataclasses import dataclass

# --- DPI awareness: must happen before any window rectangle is read ---------
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)      # per-monitor; fails harmlessly if already set
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

from PIL import Image, ImageGrab  # noqa: E402  (after the DPI call on purpose)

# Private DLL handles so our argtypes never clash with other modules using ctypes.windll.
_user32 = ctypes.WinDLL("user32", use_last_error=True)
try:
    _dwmapi = ctypes.WinDLL("dwmapi")
except Exception:                                        # pragma: no cover
    _dwmapi = None

DWMWA_EXTENDED_FRAME_BOUNDS = 9
MONITOR_DEFAULTTOPRIMARY = 1
SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN, SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 76, 77, 78, 79
SHELL_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd"}


class _MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


_user32.GetForegroundWindow.restype = wintypes.HWND
_user32.IsWindow.argtypes = [wintypes.HWND]
_user32.IsIconic.argtypes = [wintypes.HWND]
_user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
_user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
_user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
_user32.MonitorFromWindow.restype = wintypes.HMONITOR
_user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
_user32.MonitorFromPoint.restype = wintypes.HMONITOR
_user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(_MONITORINFO)]
_user32.GetSystemMetrics.argtypes = [ctypes.c_int]
if _dwmapi is not None:
    _dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD,
                                              ctypes.c_void_p, wintypes.DWORD]
    _dwmapi.DwmGetWindowAttribute.restype = ctypes.c_long


@dataclass
class Shot:
    """One capture: the JPEG for the AI plus what is needed to map it back to the screen."""
    jpeg_b64: str        # base64 of the JPEG sent to the AI
    width: int           # image size in pixels
    height: int
    left: int            # absolute screen pixel of the image's top-left corner
    top: int
    scale: float         # screen pixels per image pixel (>= 1.0 when the capture was shrunk)
    ms: int              # how long the capture took (grab + shrink + encode)
    src_width: int = 0   # captured area in screen pixels (0 -> derived from width * scale)
    src_height: int = 0

    def __post_init__(self):
        if self.src_width <= 0:
            self.src_width = max(1, int(round(self.width * self.scale)))
        if self.src_height <= 0:
            self.src_height = max(1, int(round(self.height * self.scale)))

    @property
    def right(self) -> int:          # exclusive
        return self.left + self.src_width

    @property
    def bottom(self) -> int:         # exclusive
        return self.top + self.src_height

    @property
    def jpeg(self) -> bytes:
        return base64.b64decode(self.jpeg_b64)

    def to_screen(self, x, y) -> tuple[int, int]:
        """Image pixel -> absolute screen pixel (centre of that image pixel), clamped inside the capture."""
        sx = int((float(x) + 0.5) * self.src_width / self.width)
        sy = int((float(y) + 0.5) * self.src_height / self.height)
        sx = min(max(sx, 0), self.src_width - 1)
        sy = min(max(sy, 0), self.src_height - 1)
        return self.left + sx, self.top + sy

    def from_screen(self, sx, sy) -> tuple[int, int]:
        """Absolute screen pixel -> image pixel, clamped inside the image."""
        x = int((float(sx) - self.left + 0.5) * self.width / self.src_width)
        y = int((float(sy) - self.top + 0.5) * self.height / self.src_height)
        return min(max(x, 0), self.width - 1), min(max(y, 0), self.height - 1)


def _virtual_screen() -> tuple[int, int, int, int]:
    gm = _user32.GetSystemMetrics
    l, t = gm(SM_XVIRTUALSCREEN), gm(SM_YVIRTUALSCREEN)
    return l, t, l + gm(SM_CXVIRTUALSCREEN), t + gm(SM_CYVIRTUALSCREEN)


def _monitor_rect(hmon) -> tuple[int, int, int, int] | None:
    if not hmon:
        return None
    mi = _MONITORINFO()
    mi.cbSize = ctypes.sizeof(_MONITORINFO)
    if not _user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
        return None
    r = mi.rcMonitor
    return r.left, r.top, r.right, r.bottom


def _primary_rect() -> tuple[int, int, int, int]:
    rect = _monitor_rect(_user32.MonitorFromPoint(wintypes.POINT(0, 0), MONITOR_DEFAULTTOPRIMARY))
    if rect:
        return rect
    return 0, 0, _user32.GetSystemMetrics(0), _user32.GetSystemMetrics(1)


def _class_name(hwnd) -> str:
    buf = ctypes.create_unicode_buffer(256)
    _user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def _window_rect(hwnd) -> tuple[int, int, int, int] | None:
    """Visible bounds of a window in screen pixels (no invisible resize border / shadow)."""
    rc = wintypes.RECT()
    if _dwmapi is not None:
        try:
            hr = _dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_EXTENDED_FRAME_BOUNDS,
                                               ctypes.byref(rc), ctypes.sizeof(rc))
            if hr == 0 and rc.right > rc.left and rc.bottom > rc.top:
                return rc.left, rc.top, rc.right, rc.bottom
        except Exception:
            pass
    if _user32.GetWindowRect(hwnd, ctypes.byref(rc)):
        return rc.left, rc.top, rc.right, rc.bottom
    return None


def _target_rect(hwnd) -> tuple[int, int, int, int]:
    """Screen rectangle to capture for `hwnd` (None = foreground window)."""
    if hwnd is None:
        hwnd = _user32.GetForegroundWindow()
    hwnd = int(hwnd) if hwnd else 0
    if not hwnd or not _user32.IsWindow(hwnd):
        return _primary_rect()                       # nothing in front (or stale handle)

    vl, vt, vr, vb = _virtual_screen()
    rect = None
    if not _user32.IsIconic(hwnd) and _class_name(hwnd) not in SHELL_CLASSES:
        rect = _window_rect(hwnd)
        if rect:
            l, t, r, b = rect
            l, t, r, b = max(l, vl), max(t, vt), min(r, vr), min(b, vb)
            rect = (l, t, r, b) if (r - l >= 2 and b - t >= 2) else None
    if rect is None:                                 # minimized / empty / desktop / off-screen
        rect = _monitor_rect(_user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTOPRIMARY)) or _primary_rect()
    return rect


def _capture(rect, max_side, quality) -> Shot:
    t0 = time.perf_counter()
    l, t, r, b = (int(v) for v in rect)
    # include_layered_windows: menus, tooltips and overlays are part of what the user sees.
    im = ImageGrab.grab(bbox=(l, t, r, b), all_screens=True, include_layered_windows=True)
    if im.mode != "RGB":
        im = im.convert("RGB")
    src_w, src_h = im.size
    scale = 1.0
    try:
        limit = int(max_side) if max_side else 0
    except (TypeError, ValueError):
        limit = 0
    longer = max(src_w, src_h)
    if limit > 0 and longer > limit:                 # shrink only, never enlarge
        scale = longer / float(limit)
        new = (max(1, int(round(src_w / scale))), max(1, int(round(src_h / scale))))
        im = im.resize(new, Image.Resampling.LANCZOS, reducing_gap=3.0)
    try:
        q = min(95, max(1, int(quality)))
    except (TypeError, ValueError):
        q = 70
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=q)
    return Shot(jpeg_b64=base64.b64encode(buf.getvalue()).decode("ascii"),
                width=im.width, height=im.height, left=l, top=t, scale=scale,
                ms=int(round((time.perf_counter() - t0) * 1000)),
                src_width=src_w, src_height=src_h)


def grab(hwnd=None, max_side=1400, quality=70) -> Shot | None:
    """Capture a window as the user sees it (None = foreground window). None on any failure.

    Minimized / zero-area / desktop-shell windows give the monitor that contains them;
    no foreground window (or a dead handle) gives the primary monitor.
    """
    try:
        return _capture(_target_rect(hwnd), max_side, quality)
    except Exception:
        return None


def screen_shot(max_side=1400, quality=70) -> Shot | None:
    """Capture the whole primary monitor. None on any failure."""
    try:
        return _capture(_primary_rect(), max_side, quality)
    except Exception:
        return None
