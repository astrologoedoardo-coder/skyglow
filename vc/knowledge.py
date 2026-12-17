"""Design knowledge packs for the brain (Illustrator / Photoshop / Figma / design taste / logo method).

The packs are Markdown files in <project>/knowledge/<name>.md. core.py asks for_context() which packs matter
for the current command and window, then sends pack(*names) once per Claude session.

Public API
- pack(*names, max_chars=None) -> str   joined text of the named packs ("" for missing ones; never raises).
                                        Cached; a file is re-read only when its mtime/size changes.
- for_context(illustrator_open, photoshop_open, front_process="", command="") -> list[str]
- sizes() -> {name: {"chars": int, "tokens": int}}   (tokens is a rough estimate)
"""
import os, re, threading

DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "knowledge")
NAMES = ("design", "logo", "illustrator", "photoshop", "figma")
_SAFE = re.compile(r"^[a-z0-9_-]{1,40}$")
_cache = {}                      # name -> ((mtime_ns, size), text)
_lock = threading.Lock()


def _read(name):
    path = os.path.join(DIR, name + ".md")
    try:
        st = os.stat(path)
    except OSError:
        with _lock:
            _cache.pop(name, None)
        return ""
    key = (st.st_mtime_ns, st.st_size)
    with _lock:
        hit = _cache.get(name)
    if hit and hit[0] == key:
        return hit[1]
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read().replace("\r\n", "\n").strip()
    except Exception:
        return ""
    with _lock:
        _cache[name] = (key, text)
    return text


def _cut(text, limit):
    """Shorten to <= limit chars at a section (or line) boundary, never inside a code block."""
    mark = "\n[...]"
    room = max(0, limit - len(mark))
    if room <= 0:
        return ""
    head = text[:room]
    for sep in ("\n## ", "\n\n", "\n"):
        i = head.rfind(sep)
        if i > room * 0.5:
            head = head[:i]
            break
    if head.count("```") % 2:                    # we would stop inside a code block: drop that block
        head = head[:head.rfind("```")]
    return head.rstrip() + mark


def pack(*names, max_chars=None):
    try:
        parts, seen = [], set()
        for n in names:
            n = str(n or "").strip().lower()
            if n.endswith(".md"):
                n = n[:-3]
            if n in seen or not _SAFE.match(n):
                continue
            seen.add(n)
            t = _read(n)
            if t:
                parts.append(t)
        if max_chars is None:
            return "\n\n".join(parts)
        limit, out = int(max_chars), ""
        for t in parts:                          # whole packs first; the first one that does not fit is cut
            add = ("\n\n" if out else "") + t
            if len(out) + len(add) <= limit:
                out += add
                continue
            rest = limit - len(out) - (2 if out else 0)
            if rest > 200:
                cut = _cut(t, rest)
                if cut:
                    out += ("\n\n" if out else "") + cut
            break
        return out
    except Exception:
        return ""


def _rx(words):
    return re.compile(r"(?<![a-zà-ù0-9])(?:" + "|".join(words) + r")", re.I)


_ILL = _rx([r"illustrator", r"adobe ai\b"])
_PS = _rx([r"photoshop", r"fotoshop"])
_FIGMA = _rx([r"figma"])
_LOGO = _rx([r"logo", r"loghi", r"logotip", r"marchio", r"marchi\b", r"monogramm", r"wordmark", r"lettermark",
             r"emblem", r"pittogramm", r"simbolo del brand", r"brand ?mark", r"favicon"])
_DESIGN = _rx([r"design", r"poster", r"locandin", r"manifesto", r"volantin", r"flyer", r"banner", r"copertin",
               r"cover\b", r"palette", r"palett", r"tavolozz", r"abbinament\w* (di )?color", r"colori del brand",
               r"font\b", r"fonts\b", r"tipografi", r"typograph", r"kerning", r"crenatur", r"interlinea", r"layout",
               r"impagina", r"griglia", r"grid\b", r"brand", r"packaging", r"mockup", r"mock-up", r"post (per |su )?instagram",
               r"post ig", r"storia instagram", r"carosell", r"carousel", r"thumbnail", r"miniatura", r"biglietto da visita",
               r"business card", r"artboard", r"tavola", r"icona", r"icone", r"icon\b", r"icons\b", r"illustrazion",
               r"grafica", r"graphic", r"composizion", r"gerarchia", r"lettering", r"moodboard", r"ui\b", r"ux\b",
               r"interfaccia", r"wireframe", r"landing", r"gradient", r"sfumatura", r"vettorial", r"vector"])
# words that, with Illustrator or Photoshop open (but not in front, not named), mean "work in that app"
_VECTOR = _rx([r"disegna", r"draw", r"cerchi", r"circle", r"rettangol", r"rectangle", r"quadrat", r"square", r"stella",
               r"star\b", r"poligon", r"polygon", r"forma", r"forme", r"shape", r"linea", r"line\b", r"tracciat", r"path\b",
               r"titolo", r"title", r"tavola", r"artboard", r"campion", r"swatch",
               r"pathfinder", r"contorn", r"outline", r"logo", r"poster", r"gradient", r"sfumatura", r"livell", r"layer",
               r"allinea", r"align", r"centra", r"ruota", r"rotate", r"ripeti", r"repeat", r"raggruppa", r"group"])
_RASTER = _rx([r"foto", r"photo", r"immagine", r"image", r"livell", r"layer", r"maschera", r"mask", r"sfondo", r"background",
               r"ritaglia", r"crop", r"filtr", r"filter", r"sfoca", r"blur", r"grana", r"noise", r"regolazion", r"adjust",
               r"curve", r"saturazione", r"contrasto", r"luminosit", r"seleziona il soggetto", r"select subject",
               r"oggetto avanzato", r"smart object", r"ombra", r"shadow", r"ritocc", r"retouch"])


def for_context(illustrator_open, photoshop_open, front_process="", command=""):
    """Which packs matter now, most specific first. [] when the command has nothing to do with design."""
    try:
        cmd = str(command or "")
        front = str(front_process or "").lower()
        names = []
        ill = "illustrator" in front or bool(_ILL.search(cmd))
        ps = "photoshop" in front or bool(_PS.search(cmd))
        fig = "figma" in front or bool(_FIGMA.search(cmd))
        if not (ill or ps or fig):
            vec, ras = bool(_VECTOR.search(cmd)), bool(_RASTER.search(cmd))
            if illustrator_open and not photoshop_open:
                ill = vec or ras
            elif photoshop_open and not illustrator_open:
                ps = vec or ras
            elif illustrator_open and photoshop_open:
                ill, ps = vec and not ras, ras and not vec
                if vec and ras:                  # both kinds of words: send both recipe packs
                    ill = ps = True
        if ill:
            names.append("illustrator")
        if ps:
            names.append("photoshop")
        if fig:
            names.append("figma")
        logo = bool(_LOGO.search(cmd))
        if names or logo or _DESIGN.search(cmd):
            names.append("design")
        if logo:
            names.append("logo")
        return names
    except Exception:
        return []


def sizes():
    out = {}
    for n in NAMES:
        t = _read(n)
        if t:
            out[n] = {"chars": len(t), "tokens": int(round(len(t) / 3.6))}
    return out
