"""Keyboard input through SendInput: virtual key + scan code + the "extended" flag.
The `keyboard` library sends arrows, Home, End, Delete... as numpad keys, which browser games
(2048) and many apps ignore. Here they arrive exactly like the real keys."""
import ctypes, re, threading, time
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
ULONG_PTR = ctypes.c_size_t
KEYUP, EXTENDED, UNICODE, SCANCODE = 0x0002, 0x0001, 0x0004, 0x0008


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class _U(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _U)]


user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wintypes.UINT
user32.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
user32.MapVirtualKeyW.restype = wintypes.UINT
user32.VkKeyScanW.argtypes = [wintypes.WCHAR]
user32.VkKeyScanW.restype = ctypes.c_short

VK = {
    "backspace": 0x08, "tab": 0x09, "enter": 0x0D, "return": 0x0D, "invio": 0x0D, "pause": 0x13, "capslock": 0x14,
    "esc": 0x1B, "escape": 0x1B, "space": 0x20, "spazio": 0x20, "spacebar": 0x20,
    "pageup": 0x21, "pagedown": 0x22, "pgup": 0x21, "pgdn": 0x22, "end": 0x23, "fine": 0x23, "home": 0x24,
    "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
    "sinistra": 0x25, "su": 0x26, "destra": 0x27, "giu": 0x28,
    "printscreen": 0x2C, "insert": 0x2D, "ins": 0x2D, "delete": 0x2E, "del": 0x2E, "canc": 0x2E,
    "win": 0x5B, "windows": 0x5B, "cmd": 0x5B, "super": 0x5B, "apps": 0x5D, "menu": 0x5D,
    "shift": 0xA0, "ctrl": 0xA2, "control": 0xA2, "alt": 0xA4, "altgr": 0xA5, "rshift": 0xA1, "rctrl": 0xA3,
    "plus": 0xBB, "minus": 0xBD, "comma": 0xBC, "period": 0xBE, "dot": 0xBE,
    "volumeup": 0xAF, "volumedown": 0xAE, "volumemute": 0xAD,
    "num0": 0x60, "num1": 0x61, "num2": 0x62, "num3": 0x63, "num4": 0x64, "num5": 0x65, "num6": 0x66,
    "num7": 0x67, "num8": 0x68, "num9": 0x69, "multiply": 0x6A, "add": 0x6B, "subtract": 0x6D, "divide": 0x6F,
}
for _i in range(1, 25):
    VK["f%d" % _i] = 0x6F + _i
ALIAS = {"arrow": "", "freccia": "", "key": "", "tasto": "", "ctl": "ctrl", "option": "alt", "page up": "pageup",
         "page down": "pagedown", "pag su": "pageup", "pag giu": "pagedown", "giù": "giu", "+": "plus", "-": "minus"}
EXT = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2C, 0x2D, 0x2E, 0x5B, 0x5C, 0x5D, 0xA3, 0xA5, 0x6F}
MODS = {0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0x5B, 0x5C}

_lock = threading.Lock()
_until = 0.0          # Skyglow's own key hook ignores what arrives before this time


def injecting():
    """True while (and just after) Skyglow itself is pressing keys: its hotkey hook must ignore them."""
    return time.time() < _until


def _mark(seconds=0.25):
    global _until
    _until = max(_until, time.time() + seconds)


def _key(vk, up=False):
    flags = (KEYUP if up else 0) | (EXTENDED if vk in EXT else 0)
    inp = INPUT(type=1)
    inp.u.ki = KEYBDINPUT(vk, user32.MapVirtualKeyW(vk, 0), flags, 0, 0)
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def _uni(ch, up=False):
    inp = INPUT(type=1)
    inp.u.ki = KEYBDINPUT(0, ord(ch), UNICODE | (KEYUP if up else 0), 0, 0)
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def parse(combo):
    """'ctrl+shift+s' -> [vk, ...] (modifiers first). Raises ValueError for unknown names."""
    text = str(combo).strip().lower()
    if not text:
        raise ValueError("combinazione vuota")
    parts = ["plus"] if text == "+" else [p for p in re.split(r"\s*\+\s*", text.replace("++", "+plus")) if p != ""]
    out = []
    for p in parts:
        p = ALIAS.get(p, p)
        for word, repl in ALIAS.items():
            if " " not in word and word in ("arrow", "freccia", "key", "tasto"):
                p = re.sub(r"\b%s\b" % word, repl, p).strip()
        p = ALIAS.get(p, p).replace(" ", "")
        if p in VK:
            out.append((VK[p], False))
        elif len(p) == 1:
            r = user32.VkKeyScanW(p)
            if r == -1:
                raise ValueError("tasto sconosciuto: %s" % p)
            out.append((r & 0xFF, bool(r & 0x100)))
        else:
            raise ValueError("tasto sconosciuto: %s" % p)
    return out


def send(combo, times=1, hold_ms=28, gap_ms=35):
    """Presses a key or a shortcut. times > 1 repeats it."""
    keys = parse(combo)
    mods = [vk for vk, _ in keys if vk in MODS]
    rest = [(vk, sh) for vk, sh in keys if vk not in MODS]
    if any(sh for _, sh in rest) and 0xA0 not in mods:
        mods.append(0xA0)
    with _lock:
        for n in range(max(1, int(times))):
            _mark(0.3 + hold_ms / 1000)
            for vk in mods:
                _key(vk)
            if mods:
                time.sleep(0.012)
            if rest:
                for vk, _ in rest:
                    _key(vk)
                time.sleep(max(0, hold_ms) / 1000)
                for vk, _ in reversed(rest):
                    _key(vk, True)
            else:
                time.sleep(max(0, hold_ms) / 1000)
            for vk in reversed(mods):
                _key(vk, True)
            if n + 1 < times:
                time.sleep(max(0, gap_ms) / 1000)
        _mark(0.2)


def hold(combo, ms=500):
    """Keeps a key down for a while (games: accelerate, move)."""
    send(combo, 1, hold_ms=max(30, int(ms)))


def sequence(names, gap_ms=90, hold_ms=28, cancel=None):
    """Several keys one after the other (game moves). Stops if cancel is set."""
    done = 0
    for name in names:
        if cancel is not None and cancel.is_set():
            break
        send(name, 1, hold_ms)
        done += 1
        time.sleep(max(0, gap_ms) / 1000)
    return done


def write(text, delay_ms=0):
    """Types text as characters (any layout, accents, emoji). New lines become Enter."""
    with _lock:
        for ch in str(text):
            _mark(0.3)
            if ch == "\n":
                _key(0x0D); _key(0x0D, True)
            elif ch == "\t":
                _key(0x09); _key(0x09, True)
            else:
                data = ch.encode("utf-16-le")
                units = [chr(int.from_bytes(data[i:i + 2], "little")) for i in range(0, len(data), 2)]
                for u in units:
                    _uni(u)
                for u in units:
                    _uni(u, True)
            if delay_ms:
                time.sleep(delay_ms / 1000)
        _mark(0.2)
