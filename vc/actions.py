"""Things the app can do on the PC. Every function returns a short string describing what it did."""
import ctypes, json, os, subprocess, time, webbrowser
from . import config

DRY = False          # when True nothing is executed, only described
_apps = None         # list of (name, appid)

VK = {"vol_up": 0xAF, "vol_down": 0xAE, "mute": 0xAD, "play_pause": 0xB3, "next": 0xB0, "prev": 0xB1}
user32 = ctypes.windll.user32
NOWIN = 0x08000000


def load_apps(force=False):
    """Start-menu apps (name -> AppID), cached for a day."""
    global _apps
    cache = os.path.join(config.DATA, "apps.json")
    if not force and os.path.exists(cache) and time.time() - os.path.getmtime(cache) < 86400:
        try:
            with open(cache, encoding="utf-8") as f:
                _apps = [tuple(x) for x in json.load(f)]
            return _apps
        except Exception:
            pass
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json -Compress"],
            capture_output=True, text=True, encoding="utf-8", timeout=40, creationflags=NOWIN).stdout
        data = json.loads(out)
        if isinstance(data, dict):
            data = [data]
        _apps = [(d["Name"], d["AppID"]) for d in data if d.get("Name") and d.get("AppID")]
        with open(cache, "w", encoding="utf-8") as f:
            json.dump(_apps, f)
    except Exception as e:
        config.log("load_apps failed", e)
        _apps = _apps or []
    return _apps


def resolve_app(name):
    from rapidfuzz import fuzz, process
    apps = _apps if _apps is not None else load_apps()
    if not apps:
        return None
    low = name.lower().strip()
    for a in apps:
        if a[0].lower() == low:
            return a
    words = [a for a in apps if (" " + low + " ") in (" " + a[0].lower() + " ")]   # whole-word match
    if words:
        return min(words, key=lambda a: len(a[0]))
    best = process.extractOne(low, [a[0].lower() for a in apps], scorer=fuzz.WRatio, score_cutoff=88)
    return apps[best[2]] if best else None


_launched = {}       # exe name (lower) -> time it was started by Skyglow


def open_app(name):
    hit = resolve_app(name)
    if not hit:
        return None
    low = hit[0].lower()
    for word, exe in (("illustrator", "illustrator.exe"), ("photoshop", "photoshop.exe")):
        if word in low:
            _launched[exe] = time.time()
    if not DRY:
        subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + hit[1]])
    return "apro " + hit[0]


def open_url(url):
    if not url.lower().startswith(("http://", "https://")):
        url = "https://" + url
    if not DRY:
        webbrowser.open(url)
    return "apro " + url.split("//", 1)[1][:60]


def youtube_query(url):
    """The search words of a YouTube results URL, or "" if it is not one."""
    from urllib.parse import urlparse, parse_qs
    try:
        u = urlparse(url)
        if "youtube.com" in u.netloc and u.path.startswith("/results"):
            return (parse_qs(u.query).get("search_query") or [""])[0].strip()
    except Exception:
        pass
    return ""


def play_youtube(query):
    """Find the first video for `query` and open it playing (not the results page). Falls back to the results."""
    from urllib.parse import quote_plus
    query = (query or "").strip()
    vid = None
    try:
        import yt_dlp
        o = {"quiet": True, "no_warnings": True, "skip_download": True, "extract_flat": True,
             "socket_timeout": 8, "noplaylist": True}
        with yt_dlp.YoutubeDL(o) as y:
            info = y.extract_info("ytsearch1:" + query, download=False)
        ents = (info or {}).get("entries") or []
        if ents:
            vid = ents[0].get("id")
    except Exception:
        vid = None
    if vid:
        return open_url("https://www.youtube.com/watch?v=%s&autoplay=1" % vid)
    return open_url("https://www.youtube.com/results?search_query=" + quote_plus(query))


def keys(combo, times=1, hold_ms=None):
    from . import keys as K
    K.parse(combo)                      # unknown key names fail here, also in dry mode
    if not DRY:
        K.send(combo, times, int(hold_ms) if hold_ms else 28)
    return "tasti " + combo


def key_sequence(names, gap_ms=110, cancel=None):
    from . import keys as K
    for n in names:
        K.parse(n)
    if not DRY:
        K.sequence(names, int(gap_ms), cancel=cancel)
    return "tasti " + " ".join(names[:8])


def media(key, times=1):
    vk = VK.get(key)
    if vk is None:
        raise ValueError("tasto media sconosciuto: %s" % key)
    if not DRY:
        for _ in range(max(1, int(times))):
            user32.keybd_event(vk, 0, 0, 0)
            user32.keybd_event(vk, 0, 2, 0)
            time.sleep(0.02)
    return "%s x%s" % (key, times)


def type_text(text):
    if not DRY:
        from . import keys as K
        K.write(text)
    return "scrivo: " + text[:40]


def scroll(direction, amount=5):
    up = direction == "up"
    if not DRY:
        for _ in range(max(1, int(amount))):
            user32.mouse_event(0x0800, 0, 0, ctypes.c_ulong(120 if up else 0xFFFFFFFF - 119), 0)
            time.sleep(0.01)
    return "scorro " + ("su" if up else "giu")


_names = (0.0, set())


def running(exe, fresh=False):
    """Is a program with this exe name running? The process list is cached for 1.5 s."""
    global _names
    try:
        if fresh or time.time() - _names[0] > 1.5:
            import psutil
            _names = (time.time(), {(p.info["name"] or "").lower() for p in psutil.process_iter(["name"])})
        return exe.lower() in _names[1]
    except Exception:
        return False


ADOBE = {"illustrator_js": ("Illustrator.Application", "Illustrator.exe"),
         "photoshop_js": ("Photoshop.Application", "Photoshop.exe")}
RISKY_JS = ("remove(", "File(", "Folder(", "callSystem", "system(", ".quit(", "saveAs", "exportFile",
            "execute(", ".close(")


BUSY = (-2147418111, -2147417846, -2147023174, -2147023170, -2146959355, -2147221021)   # app still starting / busy


def adobe_js(kind, code, wait=60, cancel=None):
    """Run a small ExtendScript in Illustrator/Photoshop. If Skyglow has just started the app,
    waits until it is ready instead of failing (so "open Illustrator and draw a star" is one go)."""
    progid, exe = ADOBE[kind]
    name = exe.replace(".exe", "")
    if DRY:
        return "script " + exe
    just = time.time() - _launched.get(exe.lower(), 0) < 90
    end = time.time() + wait
    while not running(exe, fresh=True):
        if not just:
            raise RuntimeError(name + " non e' aperto")
        if time.time() > end or (cancel is not None and cancel.is_set()):
            raise RuntimeError(name + " non si e' aperto in tempo")
        time.sleep(0.3)
    import pythoncom, win32com.client
    pythoncom.CoInitialize()
    try:
        while True:
            try:
                app = win32com.client.Dispatch(progid)
                if just:
                    app.DoJavaScript("1")          # is it answering yet?
                break
            except pythoncom.com_error as e:
                if not just or time.time() > end or e.hresult not in BUSY:
                    if just and time.time() <= end and (cancel is None or not cancel.is_set()):
                        time.sleep(0.5)
                        continue
                    raise RuntimeError(name + " non risponde: " + str(e)[:80])
                time.sleep(0.5)
        _launched.pop(exe.lower(), None)
        res = app.DoJavaScript(code)
        return "script ok" + ((": " + str(res)[:60]) if res else "")
    finally:
        pythoncom.CoUninitialize()


# ---------- windows ----------
kernel32 = ctypes.windll.kernel32
_WNDENUM = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
user32.GetForegroundWindow.restype = ctypes.c_void_p
_exe_cache = {}
SKIP_EXE = {"pythonw", "python", "textinputhost", "shellexperiencehost", "searchhost", "startmenuexperiencehost",
            "applicationframehost", "systemsettings", "lockapp", "nvidia overlay", "widgets"}
NICK = {"google chrome": "chrome", "chrome": "chrome", "edge": "msedge", "microsoft edge": "msedge",
        "esplora file": "explorer", "file explorer": "explorer", "vs code": "code", "visual studio code": "code",
        "adobe illustrator": "illustrator", "adobe photoshop": "photoshop", "whatsapp": "whatsapp",
        "terminale": "windowsterminal", "terminal": "windowsterminal", "blocco note": "notepad"}


def _exe_of(pid):
    if pid not in _exe_cache:
        try:
            import psutil
            _exe_cache[pid] = os.path.splitext(psutil.Process(pid).name())[0].lower()
        except Exception:
            _exe_cache[pid] = ""
    return _exe_cache[pid]


def windows():
    """Visible top-level windows with a title: [(hwnd, title, exe-name-without-extension)], front to back."""
    out = []

    def cb(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            n = user32.GetWindowTextLengthW(hwnd)
            if n:
                buf = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, buf, n + 1)
                pid = ctypes.c_ulong()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                exe = _exe_of(pid.value)
                if exe not in SKIP_EXE and not (exe == "explorer" and buf.value in ("Program Manager", "")):
                    out.append((hwnd, buf.value, exe))
        return True
    user32.EnumWindows(_WNDENUM(cb), 0)
    return out


def find_windows(name):
    low = " ".join(str(name).lower().split())
    want = NICK.get(low, low)
    wins = windows()
    hit = [w for w in wins if w[2] == want or w[2] == want.replace(" ", "")]
    if not hit:
        words = [x for x in low.split() if len(x) >= 3]
        hit = [w for w in wins if any(x in w[2] for x in words)]
    if not hit:
        hit = [w for w in wins if low in w[1].lower()]
    return hit


def front_window():
    hwnd = user32.GetForegroundWindow()
    for w in windows():
        if w[0] == hwnd:
            return w
    return None


def focus(name):
    hit = find_windows(name)
    if not hit:
        raise RuntimeError("non trovo una finestra di \"%s\"" % name)
    if DRY:
        return "porto davanti " + hit[0][1][:40]
    hwnd = hit[0][0]
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)
    fg = user32.GetForegroundWindow()
    mine, other = kernel32.GetCurrentThreadId(), user32.GetWindowThreadProcessId(fg, None)
    user32.AttachThreadInput(mine, other, True)
    try:
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
    finally:
        user32.AttachThreadInput(mine, other, False)
    time.sleep(0.12)
    return "porto davanti " + hit[0][1][:40]


def close_app(name):
    hit = find_windows(name)
    if not hit:
        raise RuntimeError("non trovo una finestra di \"%s\"" % name)
    if not DRY:
        for hwnd, _, _ in hit:
            user32.PostMessageW(ctypes.c_void_p(hwnd), 0x0010, 0, 0)      # WM_CLOSE: the app can still ask to save
    return "chiudo " + hit[0][2]


def wait_window(name, timeout_ms=20000, cancel=None):
    """Returns as soon as a window of that app exists (it was probably just started)."""
    if DRY:
        return "aspetto " + str(name)
    end = time.time() + max(500, min(60000, int(timeout_ms))) / 1000
    while time.time() < end:
        if cancel is not None and cancel.is_set():
            return "fermato"
        if find_windows(name):
            time.sleep(0.25)
            return "finestra pronta"
        time.sleep(0.1)
    raise RuntimeError("la finestra di \"%s\" non e' comparsa" % name)


def settle(max_ms=1400, quiet_ms=200, cancel=None):
    """Waits until the screen stops changing (a page loaded, a window opened), at most max_ms.
    Compares tiny grayscale copies of the screen in memory. Returns the milliseconds waited."""
    if DRY:
        return 0
    from PIL import ImageGrab
    t0 = time.time()

    def tiny():
        return ImageGrab.grab().resize((64, 36)).convert("L").tobytes()
    try:
        prev, quiet = tiny(), None
        while (time.time() - t0) * 1000 < max_ms:
            if cancel is not None and cancel.is_set():
                break
            time.sleep(0.07)
            cur = tiny()
            diff = sum(abs(a - b) for a, b in zip(cur, prev)) / len(cur)
            prev = cur
            if diff < 1.2:
                quiet = quiet or time.time()
                if (time.time() - quiet) * 1000 >= quiet_ms:
                    break
            else:
                quiet = None
    except Exception:
        time.sleep(0.3)
    return int((time.time() - t0) * 1000)


# ---------- game projects (Godot) ----------
_running_game = {}


def project(op, name, projects):
    """op: open (the project in the Godot editor), run (the game), stop (the game Skyglow started)."""
    low = " ".join(str(name or "").lower().split())
    key = next((k for k in projects if k in low or low in k), None) or (next(iter(projects)) if len(projects) == 1 and not low else None)
    if key is None:
        raise RuntimeError("non conosco il progetto \"%s\"" % name)
    p = projects[key]
    godot, path, exe = p.get("godot"), p.get("path"), p.get("exe")
    has_godot = bool(godot and os.path.exists(godot))
    if op == "stop":
        proc = _running_game.pop(key, None)
        if proc is not None and proc.poll() is None:
            if not DRY:
                proc.terminate()
            return "fermo " + key
        if exe and find_windows(os.path.splitext(os.path.basename(exe))[0]):
            return close_app(os.path.splitext(os.path.basename(exe))[0])
        raise RuntimeError("il gioco non e' aperto")
    if op == "run":
        if exe and os.path.exists(exe):                     # the latest exported build
            if not DRY:
                _running_game[key] = subprocess.Popen([exe], cwd=os.path.dirname(exe))
            return "avvio " + key
        if has_godot and path:
            if not DRY:
                _running_game[key] = subprocess.Popen([godot, "--path", path], cwd=path)
            return "avvio " + key
        raise RuntimeError("non trovo l'eseguibile di " + key)
    if op == "open":
        if not path or not os.path.exists(path):
            raise RuntimeError("non trovo la cartella del progetto " + key)
        if not DRY:
            if has_godot:
                subprocess.Popen([godot, "--editor", "--path", path], cwd=path)
            else:
                subprocess.Popen(["explorer.exe", path])      # Godot is not installed on this PC
        return ("apro " + key + " in Godot") if has_godot else ("Godot non e' installato: apro la cartella di " + key)
    raise RuntimeError("operazione sconosciuta: %s" % op)


def find_projects():
    """Godot projects on the Desktop, with their newest exported .exe (old builds in _DA ELIMINARE are skipped)."""
    import glob
    out = {}
    home = os.path.expanduser("~")
    desks = [d for d in (os.path.join(home, "OneDrive", "Desktop"), os.path.join(home, "Desktop")) if os.path.isdir(d)]
    for pg in [g for desk in desks for g in glob.glob(os.path.join(desk, "*", "**", "project.godot"), recursive=True)]:
        if "_DA ELIMINARE" in pg or "drift-game-\\" in pg:
            continue
        top = os.path.relpath(pg, desk).split(os.sep)[0]
        name = " ".join(top.lower().replace("_", " ").split())
        path = os.path.dirname(pg)
        exes = [e for e in glob.glob(os.path.join(desk, top, "**", "*.exe"), recursive=True)
                if "_DA ELIMINARE" not in e and "console" not in e.lower()]
        prev = out.get(name)
        if prev and os.path.getmtime(os.path.join(prev["path"], "project.godot")) > os.path.getmtime(pg):
            continue
        out[name] = {"path": path, "exe": max(exes, key=os.path.getmtime) if exes else None, "godot": None}
    return out
