"""Reads the buttons/fields of the window in front (Windows UI Automation) and clicks them.
All UIA work happens on one dedicated thread, because the element handles belong to it."""
import ctypes, queue, threading, time
from ctypes import wintypes

user32 = ctypes.windll.user32
INTERACTIVE = {"ButtonControl", "CheckBoxControl", "ComboBoxControl", "EditControl", "HyperlinkControl",
               "ListItemControl", "MenuItemControl", "RadioButtonControl", "TabItemControl",
               "TreeItemControl", "SplitButtonControl", "SliderControl"}


def foreground_info():
    hwnd = user32.GetForegroundWindow()
    buf = ctypes.create_unicode_buffer(300)
    user32.GetWindowTextW(hwnd, buf, 300)
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    proc = ""
    try:
        import psutil
        proc = psutil.Process(pid.value).name()
    except Exception:
        pass
    return hwnd, buf.value, proc


class Snapshot:
    def __init__(self):
        self.hwnd, self.title, self.process = 0, "", ""
        self.elements = []   # dicts: id, type, name
        self.refs = []       # UIA controls (only valid on the worker thread)
        self.ms = 0

    def as_text(self):
        return "\n".join('%d|%s|%s' % (e["id"], e["type"], e["name"]) for e in self.elements)


class UIAWorker(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.jobs = queue.Queue()
        self.start()

    def run(self):
        import uiautomation as auto
        self.auto = auto
        with auto.UIAutomationInitializerInThread():
            while True:
                fn, args, box, done = self.jobs.get()
                try:
                    box["result"] = fn(*args)
                except Exception as e:
                    box["error"] = e
                done.set()

    def call(self, fn, *args, timeout=6.0):
        box, done = {}, threading.Event()
        self.jobs.put((fn, args, box, done))
        if not done.wait(timeout):
            raise TimeoutError("la finestra non risponde")
        if "error" in box:
            raise box["error"]
        return box.get("result")

    # ---- jobs (run on the worker thread) ----
    def _snapshot(self, max_n, budget):
        auto = self.auto
        t0 = time.time()
        snap = Snapshot()
        snap.hwnd, snap.title, snap.process = foreground_info()
        if not snap.hwnd:
            return snap
        top = auto.ControlFromHandle(snap.hwnd)
        if top is None:
            return snap
        for ctrl, depth in auto.WalkControl(top, includeTop=False, maxDepth=30):
            if time.time() - t0 > budget or len(snap.elements) >= max_n:
                break
            try:
                tname = ctrl.ControlTypeName
                if tname not in INTERACTIVE:
                    continue
                name = (ctrl.Name or "").strip().replace("\n", " ")
                if not name and tname != "EditControl":
                    continue
                if ctrl.IsOffscreen or not ctrl.IsEnabled:
                    continue
                r = ctrl.BoundingRectangle
                if r.width() <= 0 or r.height() <= 0:
                    continue
            except Exception:
                continue
            snap.elements.append({"id": len(snap.elements), "type": tname[:-7], "name": name[:70]})
            snap.refs.append(ctrl)
        snap.ms = int((time.time() - t0) * 1000)
        return snap

    def _click(self, snap, idx):
        ctrl = snap.refs[idx]
        ctrl.Click(simulateMove=False, waitTime=0.05)
        return "clic su " + (snap.elements[idx]["name"] or snap.elements[idx]["type"])

    def _click_name(self, name, typ, max_n, budget):
        snap = self._snapshot(max_n, budget)
        low = name.lower()
        cands = [e for e in snap.elements if e["name"].lower() == low and (not typ or e["type"] == typ)]
        if not cands:
            cands = [e for e in snap.elements if e["name"].lower() == low]
        if not cands:
            raise LookupError("non trovo \"%s\" in questa finestra" % name)
        return self._click(snap, cands[0]["id"])

    # ---- public ----
    def snapshot(self, max_n=140, budget=0.7):
        return self.call(self._snapshot, max_n, budget)

    def click(self, snap, idx):
        return self.call(self._click, snap, idx)

    def click_name(self, name, typ="", max_n=200, budget=1.0):
        return self.call(self._click_name, name, typ, max_n, budget)
