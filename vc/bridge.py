"""Skyglow bridge: the brain (Skyglow) talks to the face (skyglow_ui, a separate Qt process) over 127.0.0.1.

* BridgeIndicator is a drop-in for vc.ui.Indicator.  While the face is connected the old pill stays hidden
  and every post() becomes an event for the face (bar + ciclope + app window).  If the face is not there,
  it falls back to the old pill, so Skyglow keeps working.
* A tiny HTTP server serves the face's files (/ui/...), a Server-Sent-Events stream (/events) and a JSON API
  (/api/...).  Only 127.0.0.1 is bound: nothing is reachable from the network.
* History (what was asked and how it ended) is text only, in data/history.jsonl.  No screenshots, no audio.
"""
import json, os, queue, threading, time, glob
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse

from . import config, i18n
from .ui import Indicator, clean_text

PORT = 47811
ROOT = config.ROOT
UI_DIR = os.path.join(ROOT, "skyglow_ui")
HIST = os.path.join(config.DATA, "history.jsonl")
HIST_KEEP = 400
CLAUDE_HOME = os.path.join(os.path.expanduser("~"), ".claude")
USER_SKILLS = os.path.join(CLAUDE_HOME, "skills")   # Claude Code's own skills folder: everyone's skills live here
OLD_SKILLS = os.path.join(ROOT, "skills")           # Skyglow's first skills folder, still read if you used it
CLAUDE_PROJECTS = os.path.join(CLAUDE_HOME, "projects")


def _read_skill(p):
    """(name, description, body) of one SKILL.md."""
    name = os.path.basename(os.path.dirname(p))
    with open(p, encoding="utf-8", errors="replace") as f:
        text = f.read()
    desc = ""
    if text.startswith("---"):
        head = text.split("---", 2)
        if len(head) == 3:
            for ln in head[1].splitlines():
                low = ln.strip().lower()
                if low.startswith("description:"):
                    desc = ln.split(":", 1)[1].strip().strip('"').strip("'")
                elif low.startswith("name:"):
                    name = ln.split(":", 1)[1].strip().strip('"').strip("'") or name
            text = head[2]
    return name, desc, text.strip()


def user_skills():
    """[{id, name, title, body, src}] for the skills of the person using Skyglow, as Claude Code sees them:
    ~/.claude/skills/<skill>/SKILL.md ("mine"), the ones synced from the Claude account
    (~/.claude/skills/synced/<id>/<skill>/SKILL.md, "account"), and Skyglow's old skills folder."""
    out, seen = [], set()
    places = [(os.path.join(USER_SKILLS, "*", "SKILL.md"), "mine"),
              (os.path.join(USER_SKILLS, "synced", "*", "*", "SKILL.md"), "account"),
              (os.path.join(OLD_SKILLS, "*", "SKILL.md"), "mine")]
    for pattern, src in places:
        for p in sorted(glob.glob(pattern)):
            try:
                name, desc, body = _read_skill(p)
            except Exception as e:
                config.log("skill unreadable", p, repr(e)[:80])
                continue
            if name.lower() in seen:
                continue
            seen.add(name.lower())
            out.append({"id": "user:" + name, "name": name, "title": desc[:160], "body": body, "src": src})
    return out


_conn = {"t": 0.0, "rows": None, "lock": threading.Lock()}


def claude_connections(exe, max_age=120):
    """The connections the person really has in Claude Code (`claude mcp list`): connectors of the Claude account,
    plugins and servers set up on the PC, each with its real state. Addresses are never passed on (they can hold keys)."""
    import subprocess, re as _re
    with _conn["lock"]:
        if _conn["rows"] is not None and time.time() - _conn["t"] < max_age:
            return _conn["rows"]
        rows = []
        try:
            r = subprocess.run([exe or "claude", "mcp", "list"], cwd=os.path.expanduser("~"), capture_output=True,
                               timeout=45, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            text = (r.stdout or b"").decode("utf-8", "replace")
            for ln in text.splitlines():
                ln = ln.strip()
                if ": " not in ln or " - " not in ln or ln.lower().startswith("checking"):
                    continue
                left, state = ln.rsplit(" - ", 1)
                name = left.split(": ", 1)[0].strip()
                st = state.lower()
                status = ("Collegato" if "connected" in st else "Da autorizzare" if "auth" in st
                          else "Non controllato" if "not checked" in st else "Non va")
                if name.startswith("claude.ai "):
                    name, src = name[10:], "Dal tuo account Claude"
                elif name.startswith("plugin:"):
                    name, src = (name.split(":") + [""])[1], "Plugin di Claude Code"
                else:
                    src = "Configurato sul PC"
                name = _re.sub(r"\s*\(\d+\)$", "", name).split(" — ")[0].strip()
                if any(x["name"].lower() == name.lower() and x["status"] == "Collegato" for x in rows):
                    continue                    # the same service twice: keep the one that works
                prev = next((x for x in rows if x["name"].lower() == name.lower()), None)
                if prev is not None:            # a working copy replaces one that needs authorizing
                    name = prev["name"] if prev["name"][:1].isupper() else name
                    rows.remove(prev)
                rows.append({"id": "mcp:" + name.lower(), "name": name, "desc": src, "status": status})
            order = {"Collegato": 0, "Da autorizzare": 1, "Non controllato": 2, "Non va": 3}
            rows.sort(key=lambda x: (order.get(x["status"], 9), x["name"].lower()))
        except Exception as e:
            config.log("claude mcp list failed", repr(e)[:160])
            rows = None
        _conn["rows"], _conn["t"] = rows, time.time()
        return rows


def claude_sessions(n=15):
    """Recent Claude Code sessions on this PC: [{id, cwd, project, title, t}] (text only, read-only)."""
    dirs = [d for d in glob.glob(os.path.join(CLAUDE_PROJECTS, "*"))
            if "observer" not in os.path.basename(d).lower() and not os.path.basename(d).lower().endswith("voce-claude-data")]
    files = sorted((p for d in dirs for p in glob.glob(os.path.join(d, "*.jsonl"))),
                   key=os.path.getmtime, reverse=True)[:n * 3]
    out = []
    for p in files:
        if len(out) >= n:
            break
        sid, cwd, title, summary = os.path.splitext(os.path.basename(p))[0], "", "", ""
        try:
            with open(p, encoding="utf-8", errors="replace") as f:
                for i, ln in enumerate(f):
                    if i > 400 or (cwd and title and summary):
                        break
                    try:
                        d = json.loads(ln)
                    except Exception:
                        continue
                    if d.get("type") == "summary" and d.get("summary"):
                        summary = summary or d["summary"]
                    cwd = cwd or d.get("cwd") or ""
                    if not title and d.get("type") == "user":
                        c = (d.get("message") or {}).get("content")
                        if isinstance(c, list):
                            c = " ".join(x.get("text", "") for x in c if isinstance(x, dict) and x.get("type") == "text")
                        if isinstance(c, str) and c.strip() and not c.lstrip().startswith("<"):
                            title = " ".join(c.split())[:110]
        except Exception:
            continue
        # sessions that tools start by themselves (memory/observer plugins), not yours
        if not title or title.startswith("[") or "observer" in cwd.lower():
            continue
        out.append({"id": sid, "cwd": cwd, "project": os.path.basename(cwd.rstrip("\\/")) if cwd else "",
                    "title": summary or title or "(senza titolo)", "t": os.path.getmtime(p)})
    return out

MIME = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css",
        ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon", ".json": "application/json"}

# old pill states -> ciclope states
STATE = {"listen": "ascolto", "confirm": "aspetta", "done": "finito", "error": "errore", "info": "pronto"}


class Hub:
    """Fan-out of events to every connected face window."""
    def __init__(self):
        self.clients = []
        self.lock = threading.Lock()
        self.last = {"type": "state", "state": "pronto", "text": "", "show": False}
        self.last_seen = 0.0

    def add(self):
        q = queue.Queue()
        with self.lock:
            self.clients.append(q)
        return q

    def drop(self, q):
        with self.lock:
            if q in self.clients:
                self.clients.remove(q)

    def send(self, ev):
        if ev.get("type") == "state":
            self.last = ev
        with self.lock:
            for q in list(self.clients):
                q.put(ev)

    @property
    def connected(self):
        with self.lock:
            return bool(self.clients) or (time.time() - self.last_seen < 3)


class BridgeIndicator(Indicator):
    def __init__(self):
        super().__init__()
        self.hub = Hub()
        self._b_text, self._b_show, self._b_sticky = "", False, False
        self._phase = "idle"      # idle -> heard -> working, per job
        self.job = None           # current history item
        self.usage = _load_usage()
        config.usage_hook = self._usage

    # ---- tokens per command and what is left of the Claude plan ----
    def _usage(self, kind, data):
        u = self.usage
        if kind == "limits":
            w = data.get("unifiedWindows") or {}
            for name in ("five_hour", "seven_day"):
                if name in w:
                    u[name] = {"used": float(w[name].get("utilization") or 0), "resets": w[name].get("resetsAt")}
            u["status"] = data.get("status", "allowed")
        elif kind == "turn":
            today = time.strftime("%Y-%m-%d")
            if u.get("day") != today:
                u["day"], u["day_in"], u["day_out"] = today, 0, 0
            u["day_in"] += data["in"]
            u["day_out"] += data["out"]
            j = self.job
            if j is not None:
                j["tok_in"] = j.get("tok_in", 0) + data["in"]
                j["tok_out"] = j.get("tok_out", 0) + data["out"]
        _save_usage(u)
        self.hub.send({"type": "usage", "usage": u})

    # ---- Indicator API ----
    def post(self, state, text, hide_ms=None, sticky=False):
        txt = clean_text(text)
        heard = state == "think" and self._phase in ("listening", "idle", "done")
        if not heard:
            txt = i18n.tr(txt)                  # fixed engine messages in the chosen language; your words stay as said
        st = STATE.get(state, "pronto")
        if state == "listen":
            self._phase = "listening"
        elif state == "think":
            if self._phase in ("listening", "idle", "done"):
                self._phase = "heard"
                st = "pensa"
                self.job = {"t": time.time(), "said": txt, "steps": [], "status": "working"}
                self.hub.send({"type": "job", "said": txt})
            else:
                self._phase = "working"
                st = "lavora"
                if self.job is not None and txt and (not self.job["steps"] or self.job["steps"][-1] != txt):
                    self.job["steps"].append(txt[:120])
        elif state in ("done", "error") or (state == "info" and sticky):
            self._finish(state, txt)
        self._b_text, self._b_show, self._b_sticky = txt, True, bool(sticky)
        ev = {"type": "state", "state": st, "raw": state, "text": txt, "sticky": bool(sticky),
              "hide_ms": hide_ms, "show": True}
        self.hub.send(ev)
        if not self.hub.connected and time.time() > getattr(self, "face_grace", 0):
            super().post(state, text, hide_ms, sticky)      # the bar window never came up: the old pill as a fallback
            self._old_pill = True
        elif getattr(self, "_old_pill", False):
            self._old_pill = False                          # the face is here now: put the old pill away
            try:
                super().hide()
            except Exception:
                pass

    def face_arrived(self):
        """The bar window just connected: the old pill shown while starting goes away at once."""
        if getattr(self, "_old_pill", False):
            self._old_pill = False
            try:
                Indicator.hide(self)
            except Exception:
                pass

    def _finish(self, state, txt):
        self._phase = "done"
        j = self.job
        if j is None:
            return
        self.job = None
        j["status"] = {"done": "fatto", "error": "errore"}.get(state, "fatto")
        j["result"] = txt[:240]
        j["dur"] = round(time.time() - j["t"], 1)
        try:
            with open(HIST, "a", encoding="utf-8") as f:
                f.write(json.dumps(j, ensure_ascii=False) + "\n")
            _trim_history()
        except Exception as e:
            config.log("history write failed", e)
        self.hub.send({"type": "history", "item": j})

    def stopped(self):
        """Job stopped by the user (Esc Esc / Fermo)."""
        if self.job is not None:
            self.job["status"] = "fermato"
            self._finish("info", i18n.tr("Fermato."))
            self.job = None

    def hide(self):
        self._b_text, self._b_show, self._b_sticky = "", False, False
        self.hub.send({"type": "hide"})
        super().hide()

    def next_page(self):
        super().next_page()

    @property
    def text(self):
        return self._b_text if self.hub.connected else super().text

    @property
    def showing(self):
        return self._b_show if self.hub.connected else super().showing

    @property
    def sticky(self):
        return self._b_sticky if self.hub.connected else super().sticky


USAGE = os.path.join(config.DATA, "usage.json")


def _load_usage():
    try:
        with open(USAGE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save_usage(u):
    try:
        with open(USAGE, "w", encoding="utf-8") as f:
            json.dump(u, f)
    except Exception:
        pass


def _trim_history():
    try:
        with open(HIST, encoding="utf-8") as f:
            lines = f.readlines()
        if len(lines) > HIST_KEEP * 1.2:
            with open(HIST, "w", encoding="utf-8") as f:
                f.writelines(lines[-HIST_KEEP:])
    except Exception:
        pass


def read_history(n=120):
    out = []
    try:
        with open(HIST, encoding="utf-8") as f:
            for ln in f.readlines()[-n:]:
                try:
                    out.append(json.loads(ln))
                except Exception:
                    pass
    except FileNotFoundError:
        pass
    return out[::-1]


# ---------------------------------------------------------------- server --
class Server:
    def __init__(self, app):
        self.app = app          # app.VoiceApp
        self.ui = app.ui        # BridgeIndicator
        self.httpd = None

    def start(self):
        srv = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def _send(self, code, body, ctype="application/json"):
                if isinstance(body, (dict, list)):
                    body = json.dumps(body, ensure_ascii=False)
                if isinstance(body, str):
                    body = body.encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                path = urlparse(self.path).path
                if path == "/events":
                    return srv.events(self)
                if path.startswith("/api/"):
                    try:
                        return self._send(200, srv.get(path[5:]))
                    except Exception as e:
                        config.log("bridge get", path, repr(e))
                        return self._send(500, {"error": str(e)})
                if path in ("/", "/ui", "/ui/"):
                    path = "/ui/app.html"
                if path == "/ui/lang.js":          # chosen language + dictionary, made from strings.json
                    return self._send(200, i18n.js(srv.app.cfg.get("lang", "it")), MIME[".js"])
                if path.startswith("/ui/"):
                    rel = os.path.normpath(path[4:]).lstrip("\\/")
                    full = os.path.join(UI_DIR, rel)
                    if not os.path.abspath(full).startswith(os.path.abspath(UI_DIR)) or not os.path.isfile(full):
                        return self._send(404, "not found", "text/plain")
                    with open(full, "rb") as f:
                        return self._send(200, f.read(), MIME.get(os.path.splitext(full)[1], "application/octet-stream"))
                return self._send(404, "not found", "text/plain")

            def do_POST(self):
                path = urlparse(self.path).path
                # only Skyglow's own windows send this header: a web page in a browser cannot (no CORS here),
                # so no site can make Skyglow act by posting to 127.0.0.1
                if self.headers.get("X-Skyglow") != "1":
                    return self._send(403, {"error": "forbidden"})
                n = int(self.headers.get("Content-Length") or 0)
                try:
                    data = json.loads(self.rfile.read(n) or b"{}")
                except Exception:
                    data = {}
                try:
                    return self._send(200, srv.post(path[5:], data) or {"ok": True})
                except Exception as e:
                    config.log("bridge post", path, repr(e))
                    return self._send(500, {"error": str(e)})

        self.httpd = ThreadingHTTPServer(("127.0.0.1", PORT), H)
        self.httpd.daemon_threads = True
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        config.log("skyglow bridge on 127.0.0.1:%d" % PORT)

        def warm():         # Claude Code takes ~10 s to check the connections: have them ready before you look
            time.sleep(25)
            exe = self.app.cfg.get("claude_exe", "")
            if exe and os.path.exists(exe):
                claude_connections(exe)
        threading.Thread(target=warm, daemon=True).start()

    def stop(self):
        try:
            self.httpd.shutdown()
        except Exception:
            pass

    # ---- SSE ----
    def events(self, h):
        h.send_response(200)
        h.send_header("Content-Type", "text/event-stream")
        h.send_header("Cache-Control", "no-store")
        h.send_header("Connection", "keep-alive")
        h.end_headers()
        hub = self.ui.hub
        q = hub.add()
        self.ui.face_arrived()
        try:
            first = [{"type": "hello", "settings": self.settings()}, hub.last]
            for ev in first:
                h.wfile.write(("data: " + json.dumps(ev, ensure_ascii=False) + "\n\n").encode("utf-8"))
            h.wfile.flush()
            while True:
                try:
                    ev = q.get(timeout=10)
                    msg = "data: " + json.dumps(ev, ensure_ascii=False) + "\n\n"
                except queue.Empty:
                    msg = ": ping\n\n"
                hub.last_seen = time.time()
                h.wfile.write(msg.encode("utf-8"))
                h.wfile.flush()
        except Exception:
            pass
        finally:
            hub.drop(q)

    # ---- data ----
    def settings(self):
        c = self.app.cfg
        return {
            "hotkey": c.get("hotkey"), "hotkey_label": self.app.pretty_key(),
            "name": c.get("buddy_name", "Iri"), "onboarded": bool(c.get("onboarded")),
            "speed": c.get("speed", "normale"), "speak": c.get("speak", "answers"),
            "lang": c.get("lang", "it"), "listen_mode": c.get("listen_mode", "press"), "bar_pos": c.get("bar_pos", "top"), "bar_size": c.get("bar_size", 64),
            "finish": c.get("finish", "txt"), "voice": c.get("voice_it", "F5"),
            "skills_off": c.get("skills_off", []), "ready": self.app.ready,
            "tts_engine": c.get("tts_engine", "pc"), "eleven_voice": c.get("eleven_voice", ""),
            "skills_dir": USER_SKILLS,
        }

    def get(self, what):
        app = self.app
        if what == "settings":
            return self.settings()
        if what == "ping":
            show, self.show_app = getattr(self, "show_app", False), False
            return {"ok": True, "ready": app.ready, "show_app": show}
        if what == "history":
            return read_history()
        if what == "usage":
            return self.ui.usage
        if what == "lessons":
            try:
                from . import learn
                items = learn.list_lessons()
            except Exception as e:
                items = []
                config.log("lessons list", e)
            notes = []
            try:
                with open(os.path.join(config.DATA, "notes.json"), encoding="utf-8") as f:
                    notes = json.load(f)
            except Exception:
                pass
            return {"lessons": items, "notes": notes}
        if what == "skills":
            out = []
            for p in sorted(glob.glob(os.path.join(ROOT, "knowledge", "*.md"))):
                name = os.path.splitext(os.path.basename(p))[0]
                if name.endswith("_worker"):
                    continue
                first = ""
                try:
                    with open(p, encoding="utf-8") as f:
                        for ln in f:
                            ln = ln.strip().lstrip("#").strip()
                            if ln:
                                first = ln
                                break
                except Exception:
                    pass
                out.append({"id": name, "title": first[:80], "on": name not in app.cfg.get("skills_off", [])})
            for s in user_skills():
                out.append({"id": s["id"], "title": s["title"] or s["name"], "mine": s["src"] == "mine",
                            "src": s["src"], "on": s["id"] not in app.cfg.get("skills_off", [])})
            return out
        if what == "sessions":
            return claude_sessions()
        if what == "eleven":
            from .speak import eleven_key
            key = eleven_key()
            if not key:
                return {"has_key": False, "voices": []}
            try:
                import urllib.request
                req = urllib.request.Request("https://api.elevenlabs.io/v1/voices", headers={"xi-api-key": key})
                with urllib.request.urlopen(req, timeout=10) as r:
                    vs = json.loads(r.read()).get("voices", [])
                voices = [{"id": v.get("voice_id"), "name": v.get("name", ""),
                           "desc": ", ".join(x for x in [(v.get("labels") or {}).get("gender", ""),
                                                         (v.get("labels") or {}).get("accent", ""),
                                                         v.get("category", "")] if x)} for v in vs]
                return {"has_key": True, "voices": voices}
            except Exception as e:
                code = getattr(e, "code", None)
                return {"has_key": True, "voices": [],
                        "error": "La chiave non va bene" if code in (401, 403) else "ElevenLabs non risponde"}
        if what == "claude_status":            # quick check for the first run
            return {"ok": os.path.exists(app.cfg.get("claude_exe", ""))}
        if what == "connections":
            from . import actions
            exe = app.cfg.get("claude_exe", "")
            ok = os.path.exists(exe)
            rows = [{"id": "claude", "name": "Claude Code", "desc": "Usa il tuo piano Claude, niente costi in più.",
                     "status": "Collegato" if ok else "Da collegare"}]
            mcp = claude_connections(exe) if ok else []
            if mcp is None:
                rows.append({"id": "mcp:error", "name": "Claude Code",
                             "desc": "Non riesco a leggere i collegamenti di Claude Code.", "status": "Non va"})
            else:
                rows += mcp
            apps = [n.lower() for n, _ in (actions._apps or [])]
            for app_id, app_name in (("photoshop", "Photoshop"), ("illustrator", "Illustrator")):
                if any(app_id in a for a in apps):     # Skyglow drives these itself, with scripts
                    rows.append({"id": app_id, "name": app_name, "desc": "App sul tuo PC.", "status": "Pronto"})
            return rows
        if what == "mic":
            return {"level": self.mic_level()}
        if what == "mics":
            try:
                from .voice import Recorder
                lst = Recorder.devices()
            except Exception as e:
                config.log("mics", e)
                lst = []
            return {"list": lst, "current": app.cfg.get("mic_device", "")}
        raise ValueError("unknown " + what)

    def mic_level(self):
        rec = self.app.rec
        try:
            with rec._lock:
                blocks = list(rec._chunks[-3:]) if rec._chunks else list(rec._ring)[-3:]
            if not blocks:
                return 0.0
            import numpy as np
            b = np.concatenate(blocks)
            return float(min(1.0, (float(np.sqrt(np.mean(b * b))) * 12) ** 0.7))
        except Exception:
            return 0.0

    def post(self, what, d):
        app = self.app
        if what == "text":
            t = (d.get("text") or "").strip()
            if t:
                threading.Thread(target=app.run_text, args=(t,), daemon=True).start()
            return {"ok": bool(t)}
        if what == "stop":
            app.core.interrupted, app.core.resume = False, None
            app.core.cancel.set()
            self.ui.stopped()
            self.ui.post("info", "Fermato.", 1200)
            return
        if what == "answer":
            if app.confirm_evt is not None:
                app.confirm_ans = bool(d.get("yes"))
                app.confirm_evt.set()
            return
        if what == "set":
            key, val = d.get("key"), d.get("value")
            allowed = {"buddy_name", "onboarded", "speed", "speak", "lang", "bar_pos", "bar_size", "finish",
                       "voice_it", "voice_en", "skills_off", "tts_engine", "eleven_voice", "listen_mode"}
            if key == "hotkey":
                app.set_hotkey(str(val))
            elif key == "mic_device":
                config.set_value(app.cfg, key, str(val or ""))
                try:
                    app.rec.set_device(str(val or ""))
                except Exception as e:
                    config.log("mic change", e)
            elif key in allowed:
                if key == "lang":
                    val = val if val in i18n.LANGS else "it"
                    i18n.set_lang(val)
                config.set_value(app.cfg, key, val)
                if key == "listen_mode" and val != "always":
                    app.handsfree_stop()
                if key == "speed" and val == "turbo":
                    app.core.prepare_turbo()
                if (key.startswith("voice_") or key in ("tts_engine", "eleven_voice")) and app.core.speaker is not None:
                    try:
                        app.core.speaker.cfg[key] = val
                    except Exception:
                        pass
            else:
                raise ValueError("setting not allowed: %s" % key)
            self.ui.hub.send({"type": "settings", "settings": self.settings()})
            return
        if what == "say":
            sp = app.core.speaker
            if sp is not None:
                try:
                    sp.say(str(d.get("text", ""))[:200], i18n.speech_lang())
                except Exception as e:
                    config.log("say", e)
            return {"ok": sp is not None}
        if what == "forget":
            from . import learn
            return {"ok": learn.forget_lesson(str(d.get("id")))}
        if what == "mic":
            on = bool(d.get("on"))
            try:
                if on:
                    app.rec.start()
                else:
                    app.rec.stop()
            except Exception as e:
                return {"ok": False, "error": str(e)}
            return
        if what == "watch":
            threading.Thread(target=app.run_text, args=("guardami lavorare",), daemon=True).start()
            return
        if what == "learn_video":
            # Learn page: paste a link, Skyglow watches it (claude-video) and saves a lesson; answers when done
            url = str(d.get("url") or "").strip()
            if not url.lower().startswith("http"):
                return {"ok": False, "say": i18n.tr("Incolla un link che inizia con http.")}
            from . import learn
            core = app.core
            try:
                core.show("think", "Guardo il video…")
            except Exception:
                pass
            res = learn.learn_from_video(url, "", app.cfg, on_progress=lambda t: core.show("think", t))
            say = res.get("say") or ""
            try:
                core.speak(say)
            except Exception as e:
                config.log("learn_video speak", e)
            return {"ok": bool(res.get("ok")), "say": i18n.tr(say)}
        if what == "eleven_key":
            # typed by the user in the app; stored only on this PC, never logged or shown again
            from .speak import ELEVEN_KEY_FILE
            k = str(d.get("key") or "").strip()
            if k:
                with open(ELEVEN_KEY_FILE, "w", encoding="utf-8") as f:
                    f.write(k)
            elif os.path.exists(ELEVEN_KEY_FILE):
                os.remove(ELEVEN_KEY_FILE)
                config.set_value(app.cfg, "tts_engine", "pc")
                if app.core.speaker is not None:
                    app.core.speaker.cfg["tts_engine"] = "pc"
            self.ui.hub.send({"type": "settings", "settings": self.settings()})
            return {"ok": True, "has_key": bool(k)}
        if what == "session_open":
            sid = str(d.get("id") or "")
            known = {s["id"]: s for s in claude_sessions(60)}
            if sid not in known:
                raise ValueError("sessione sconosciuta")
            cwd = known[sid]["cwd"] or os.path.expanduser("~")
            exe = app.cfg.get("claude_exe") or "claude"
            import subprocess, shutil
            if shutil.which("wt.exe"):
                subprocess.Popen(["wt.exe", "-d", cwd, exe, "--resume", sid])
            else:
                subprocess.Popen(["cmd.exe", "/c", "start", "", "/d", cwd, "cmd.exe", "/k", exe, "--resume", sid])
            return {"ok": True}
        if what == "show":
            self.show_app = True          # the face picks this up on its next ping and opens the window
            return
        if what == "skills_folder":
            os.makedirs(USER_SKILLS, exist_ok=True)
            os.startfile(USER_SKILLS)
            return
        if what == "collapse":
            self.ui.hub.send({"type": "collapse", "on": bool(d.get("on", True))})
            return
        if what == "hide":
            app.quiet()
            return
        if what == "quit":
            threading.Thread(target=lambda: (time.sleep(0.3), app.quit()), daemon=True).start()
            return
        raise ValueError("unknown " + what)
