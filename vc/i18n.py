"""Skyglow's languages: one dictionary for the app, the bar and the engine (skyglow_ui/strings.json).

Keys are the Italian texts; each value is [en, es, fr, de, pt].  Keys may hold {0} {1}: tr() also matches a
filled-in Italian sentence against them ("Apro Figma" -> "Opening Figma"), and translates the pieces too.
Text that is not in the dictionary (what Claude writes, what you said) is left as it is.
"""
import json, os, re

from . import config

LANGS = ("it", "en", "es", "fr", "de", "pt")
NAMES = {"it": "italiano", "en": "inglese (English)", "es": "spagnolo (español)", "fr": "francese (français)",
         "de": "tedesco (Deutsch)", "pt": "portoghese (português)"}
_ORDER = LANGS[1:]
_FILE = os.path.join(config.ROOT, "skyglow_ui", "strings.json")
_D, _PAT = {}, []


def _load():
    global _D, _PAT
    try:
        with open(_FILE, encoding="utf-8") as f:
            _D = json.load(f)
    except Exception as e:
        config.log("i18n: strings.json not loaded", repr(e)[:120])
        _D = {}
    _PAT = []
    for k in _D:
        if "{0}" in k:
            rx = "^" + re.sub(r"\\\{(\d)\\\}", lambda m: "(?P<a%s>.+?)" % m.group(1), re.escape(k)) + "$"
            _PAT.append((re.compile(rx, re.S), k))
    _PAT.sort(key=lambda p: -len(p[1]))      # the most specific sentence wins


CUR = "it"          # the language chosen in the app; set at start-up and whenever it changes


def set_lang(lg):
    global CUR
    CUR = lg if lg in LANGS else "it"


def speech_lang():
    """Language to force on the voice: None for Italian/English (the voice tells them apart by itself)."""
    return CUR if CUR in ("es", "fr", "de", "pt") else None


def tr(text, lg=None, *args):
    """Italian `text` (optionally a template filled with args) in language lg (default: the chosen one)."""
    if not _D and not _PAT:
        _load()
    lg = lg or CUR
    s = "" if text is None else str(text)
    if lg not in _ORDER or not s:
        return s.format(*args) if args else s
    i = _ORDER.index(lg)
    e = _D.get(s)
    if e:
        out = e[i] or s
        return re.sub(r"\{(\d)\}", lambda m: str(args[int(m.group(1))]) if int(m.group(1)) < len(args) else "", out)
    st = s.strip()
    if st != s and st in _D:
        return s.replace(st, tr(st, lg))
    for rx, k in _PAT:
        m = rx.match(s)
        if m:
            parts = [m.group("a%d" % n) for n in range(2) if ("a%d" % n) in rx.groupindex]
            return tr(k, lg, *[tr(p, lg) for p in parts])
    return s


def js(lg):
    """The /ui/lang.js file: chosen language + dictionary for the app and the bar."""
    if not _D:
        _load()
    return "window.LANG=%s;window.I18N=%s;" % (json.dumps(lg if lg in LANGS else "it"), json.dumps(_D, ensure_ascii=False))
