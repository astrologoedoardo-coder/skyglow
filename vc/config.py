import json, os, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
os.makedirs(DATA, exist_ok=True)
PATH = os.path.join(ROOT, "config.json")
LOG = os.path.join(DATA, "log.txt")
LOG_MAX = 1_000_000          # the log never grows past ~1 MB: the oldest part is dropped
LOG_KEEP = 300_000

DEFAULT = {
    "hotkey": "right ctrl",        # key to HOLD while speaking (python `keyboard` name)
    "hold_ms": 180,                # hold at least this long before it counts as talking
    "model": "claude-opus-5-5",
    "effort": "low",
    "claude_exe": "",              # found by itself at start-up (see load), or set by hand
    "stt_threads": 4,
    "max_ui_elements": 140,
    "session_max_turns": 12,
    "eyes": True,                  # send a screenshot with the commands that go to Claude
    "eyes_max_side": 1568,
    "max_rounds": 20,              # look -> act -> look again, at most this many times per command
    "loop_max_rounds": 150,        # ... except games / "keep going until I say stop"
    "loop_max_minutes": 10,
    "first_token_timeout": 9,      # seconds without an answer before switching to the spare session
    "speak": "answers",            # spoken replies: "off", "answers" (questions and conversation), "all"
    "projects": {},                # filled in at start-up: {"my game": {"path": ..., "godot": ...}}
}


def load():
    cfg = dict(DEFAULT)
    if os.path.exists(PATH):
        try:
            with open(PATH, encoding="utf-8") as f:
                cfg.update(json.load(f))
        except Exception:
            pass
    else:
        save(cfg)
    if not cfg.get("claude_exe") or not os.path.exists(cfg["claude_exe"]):
        cfg["claude_exe"] = find_claude() or cfg.get("claude_exe") or ""
    return cfg


def find_claude():
    """Where Claude Code is installed on this PC (works for anyone, not just one user folder)."""
    import shutil
    for p in (shutil.which("claude"), os.path.join(os.path.expanduser("~"), ".local", "bin", "claude.exe"),
              os.path.join(os.environ.get("APPDATA", ""), "npm", "claude.cmd")):
        if p and os.path.exists(p):
            return p
    return ""


def save(cfg):
    try:
        with open(PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
    except Exception:
        pass


def set_value(cfg, key, value):
    """Change one setting, in memory and in config.json (other settings in the file are left as they are)."""
    cfg[key] = value
    data = {}
    try:
        with open(PATH, encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        data = dict(cfg)
    data[key] = value
    save(data)


_writes = 0


def _trim():
    try:
        if os.path.getsize(LOG) > LOG_MAX:
            with open(LOG, "rb") as f:
                f.seek(-LOG_KEEP, os.SEEK_END)
                tail = f.read()
            cut = tail.find(b"\n")
            with open(LOG, "wb") as f:
                f.write(tail[cut + 1:] if cut >= 0 else tail)
    except Exception:
        pass


usage_hook = None      # set by the Skyglow bridge: fn(kind, data) for token use and plan limits


def report_usage(m):
    """Feed one stream-json message from any Claude Code session: tokens per answer and how much of the plan is left."""
    if usage_hook is None or not isinstance(m, dict):
        return
    try:
        if m.get("type") == "rate_limit_event":
            usage_hook("limits", m.get("rate_limit_info") or {})
        elif m.get("type") == "result":
            u = m.get("usage") or {}
            usage_hook("turn", {"in": int(u.get("input_tokens") or 0) + int(u.get("cache_creation_input_tokens") or 0)
                                      + int(u.get("cache_read_input_tokens") or 0),
                                "out": int(u.get("output_tokens") or 0),
                                "cost": float(m.get("total_cost_usd") or 0)})
    except Exception:
        pass


def log(*parts):
    global _writes
    line = time.strftime("%H:%M:%S ") + " ".join(str(p) for p in parts)
    if len(line) > 1500:
        line = line[:1500] + " ..."
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
        _writes += 1
        if _writes % 200 == 1:
            _trim()
    except Exception:
        pass
    try:
        print(line, flush=True)
    except Exception:
        pass
