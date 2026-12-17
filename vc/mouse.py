"""Hand of Skyglow: move and click the real mouse like a fast human.

    position()                         -> (x, y)
    move(x, y, duration=0.07)          short eased glide, ends exactly at (x, y)
    click(x, y, button="left", count=1, duration=0.07)
    drag(x1, y1, x2, y2, duration=0.25, button="left")
    wheel(x, y, direction="down", amount=3)

Coordinates are absolute physical screen pixels (the same units as vc.eyes.Shot.to_screen).
Standard library + ctypes only.
"""
from __future__ import annotations

import ctypes
import threading
import time
from ctypes import wintypes

# Same units as vc.eyes: make the process per-monitor DPI aware if it is not already.
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

_user32 = ctypes.WinDLL("user32", use_last_error=True)

INPUT_MOUSE = 0
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_WHEEL = 0x0800
MOUSEEVENTF_HWHEEL = 0x1000
WHEEL_DELTA = 120
SM_SWAPBUTTON = 23

_BUTTONS = {                      # name -> (down flag, up flag)
    "left": (0x0002, 0x0004),
    "right": (0x0008, 0x0010),
    "middle": (0x0020, 0x0040),
}
_WHEEL = {                        # direction -> (flag, sign)
    "up": (MOUSEEVENTF_WHEEL, +1),
    "down": (MOUSEEVENTF_WHEEL, -1),
    "right": (MOUSEEVENTF_HWHEEL, +1),
    "left": (MOUSEEVENTF_HWHEEL, -1),
}

STEP = 0.008        # seconds between glide steps (~120 Hz)
SETTLE = 0.010      # pause after arriving, so the app sees the hover before the press
HOLD = 0.020        # button down -> up
DOUBLE_GAP = 0.060  # between the clicks of a multi-click
NOTCH_GAP = 0.004   # between wheel notches

_lock = threading.RLock()         # one gesture at a time


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("mi", _MOUSEINPUT)]


_user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
_user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
_user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(_INPUT), ctypes.c_int]
_user32.SendInput.restype = wintypes.UINT
_user32.mouse_event.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
                                wintypes.DWORD, ctypes.c_size_t]
_user32.mouse_event.restype = None
_user32.GetSystemMetrics.argtypes = [ctypes.c_int]


def _send(flags: int, data: int = 0) -> None:
    """Inject one mouse event at the current cursor position."""
    inp = _INPUT(type=INPUT_MOUSE,
                 mi=_MOUSEINPUT(0, 0, data & 0xFFFFFFFF, flags, 0, 0))
    if _user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT)) != 1:
        _user32.mouse_event(flags, 0, 0, data & 0xFFFFFFFF, 0)      # fallback


def _button_flags(button) -> tuple[int, int]:
    if not isinstance(button, str) or button.lower() not in _BUTTONS:
        raise ValueError(f"button must be 'left', 'right' or 'middle', not {button!r}")
    name = button.lower()
    # "left" means the primary button: honour the left-handed mouse setting.
    if name != "middle" and _user32.GetSystemMetrics(SM_SWAPBUTTON):
        name = "right" if name == "left" else "left"
    return _BUTTONS[name]


def _pt(x, y) -> tuple[int, int]:
    return int(round(float(x))), int(round(float(y)))


def _set(x: int, y: int) -> None:
    _user32.SetCursorPos(x, y)


def _ease(t: float) -> float:
    """Ease-in-out (smoothstep): quick start, quick stop, like a flick of the hand."""
    return t * t * (3.0 - 2.0 * t)


def _glide(x: int, y: int, duration: float, nudge: bool = False) -> None:
    """Eased glide from the current position, ending exactly at (x, y)."""
    try:
        duration = max(0.0, float(duration))
    except (TypeError, ValueError):
        duration = 0.0
    x0, y0 = position()
    if duration > 0 and (x0, y0) != (x, y):
        start = time.perf_counter()
        while True:
            left = duration - (time.perf_counter() - start)
            if left <= 0:
                break
            time.sleep(min(STEP, left))
            t = (time.perf_counter() - start) / duration
            if t >= 1.0:
                break
            e = _ease(t)
            _set(int(round(x0 + (x - x0) * e)), int(round(y0 + (y - y0) * e)))
            if nudge:
                _send(MOUSEEVENTF_MOVE)      # zero-delta input event: apps that drag on real input see it
    _set(x, y)
    if position() != (x, y):                 # first call can miss when crossing monitors with different DPI
        _set(x, y)
    if nudge:
        _send(MOUSEEVENTF_MOVE)


def position() -> tuple[int, int]:
    """Current cursor position in absolute screen pixels."""
    pt = wintypes.POINT()
    _user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def move(x, y, duration=0.07) -> None:
    """Short smooth eased glide, then exactly at (x, y). duration=0 teleports."""
    x, y = _pt(x, y)
    with _lock:
        _glide(x, y, duration)


def click(x, y, button="left", count=1, duration=0.07) -> None:
    """Glide to (x, y), then press/release `count` times (count=2 is a double click)."""
    down, up = _button_flags(button)                 # ValueError before anything moves
    x, y = _pt(x, y)
    count = max(1, int(count))
    with _lock:
        _glide(x, y, duration)
        time.sleep(SETTLE)
        for i in range(count):
            if i:
                time.sleep(DOUBLE_GAP)
            _send(down)
            try:
                time.sleep(HOLD)
            finally:
                _send(up)                            # never leave a button held


def drag(x1, y1, x2, y2, duration=0.25, button="left") -> None:
    """Press at (x1, y1), glide in several steps, release at (x2, y2)."""
    down, up = _button_flags(button)
    x1, y1 = _pt(x1, y1)
    x2, y2 = _pt(x2, y2)
    with _lock:
        _glide(x1, y1, 0.07)
        time.sleep(SETTLE)
        _send(down)
        try:
            time.sleep(HOLD + 0.010)                 # let the app register the press before moving
            _glide(x2, y2, max(float(duration), 0.05), nudge=True)   # a drag always needs a few steps
            time.sleep(HOLD + 0.010)                 # let the app see the final position
        finally:
            _send(up)


def wheel(x, y, direction="down", amount=3) -> None:
    """Move to (x, y) and turn the wheel `amount` notches: "up", "down", "left" or "right"."""
    if not isinstance(direction, str) or direction.lower() not in _WHEEL:
        raise ValueError(f"direction must be 'up', 'down', 'left' or 'right', not {direction!r}")
    flag, sign = _WHEEL[direction.lower()]
    x, y = _pt(x, y)
    amount = max(0, int(amount))
    with _lock:
        _glide(x, y, 0.07)
        time.sleep(SETTLE)
        for i in range(amount):
            if i:
                time.sleep(NOTCH_GAP)
            _send(flag, sign * WHEEL_DELTA)
