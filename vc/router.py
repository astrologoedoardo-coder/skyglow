# -*- coding: utf-8 -*-
"""Instant voice commands: text -> steps. No AI, no side effects.

Public API
    normalize(text) -> str
    match(text) -> {"label": str, "steps": [step, ...]} | None
    SITES     dict  site name -> url
    EXAMPLES  list of (phrase, expected_first_step_or_None)

A follow-up such as "ancora" / "a little more" returns
    {"label": ..., "steps": [{"a": "repeat"}]}
and the app repeats the last instant command.
"""
import re
import unicodedata
from urllib.parse import quote_plus

__all__ = ["normalize", "match", "SITES", "EXAMPLES"]

SITES = {
    "google": "https://www.google.com",
    "youtube": "https://www.youtube.com",
    "gmail": "https://mail.google.com",
    "instagram": "https://www.instagram.com",
    "facebook": "https://www.facebook.com",
    "github": "https://github.com",
    "chatgpt": "https://chatgpt.com",
    "claude": "https://claude.ai",
    "netflix": "https://www.netflix.com",
    "twitch": "https://www.twitch.tv",
    "linkedin": "https://www.linkedin.com",
    "whatsapp web": "https://web.whatsapp.com",
    "google drive": "https://drive.google.com",
    "drive": "https://drive.google.com",
    "google maps": "https://www.google.com/maps",
    "maps": "https://www.google.com/maps",
    "amazon": "https://www.amazon.com",
    "figma": "https://www.figma.com/files",
    "canva": "https://www.canva.com",
    "pinterest": "https://www.pinterest.com",
    "behance": "https://www.behance.net",
    "dribbble": "https://dribbble.com",
    "x": "https://x.com",
    "twitter": "https://x.com",
    "reddit": "https://www.reddit.com",
    "wikipedia": "https://www.wikipedia.org",
    "fiverr": "https://www.fiverr.com",
    "upwork": "https://www.upwork.com",
}

# ---------------------------------------------------------------- normalize

_LEAD_FILLERS = ("per favore", "per piacere", "please", "grazie", "ehi", "hey",
                 "okay", "ok", "allora", "claude")
_TRAIL_FILLERS = ("per favore", "per piacere", "please", "grazie")


def _clean(text):
    """normalize() without the filler stripping."""
    s = unicodedata.normalize("NFC", text or "").lower()
    s = re.sub(r"[’‘`´']", " ", s)
    s = re.sub(r"[^\w\s.:/\-]", " ", s, flags=re.UNICODE)
    toks = [t.strip(".:/-_") for t in s.split()]
    return " ".join(t for t in toks if t)


def normalize(text):
    """Lowercase, drop punctuation (keeps . : / - inside tokens), collapse
    spaces, drop polite fillers at the start and at the end."""
    s = _clean(text)
    changed = True
    while changed and s:
        changed = False
        for f in _LEAD_FILLERS:
            if s == f or s.startswith(f + " "):
                s = s[len(f):].strip()
                changed = True
        for f in _TRAIL_FILLERS:
            if s == f or s.endswith(" " + f):
                s = s[:-len(f)].strip()
                changed = True
    return s


def _deaccent(s):
    return "".join(c for c in unicodedata.normalize("NFD", s)
                   if not unicodedata.combining(c))


_ART = {"il", "lo", "la", "l", "le", "gli", "the", "un", "una", "uno", "a", "an"}


def _noart(s):
    return " ".join(t for t in s.split() if t not in _ART)


def _key(phrase):
    return _noart(_deaccent(normalize(phrase)))


# ------------------------------------------------------------------- tables
# _TABLE: phrase key -> (kind, data, label)
#   kind "keys"   data = combo
#   kind "media"  data = media key
#   kind "scroll" data = (dir, amount or None)
#   kind "repeat" data = None
_TABLE = {}


def _add(kind, data, label_it, label_en, it=(), en=()):
    for p in it:
        _TABLE[_key(p)] = (kind, data, label_it)
    for p in en:
        _TABLE[_key(p)] = (kind, data, label_en)


# --- volume / media
_add("media", "vol_up", "Volume su", "Volume up",
     it=["alza il volume", "alza volume", "alza", "alza l'audio", "alza la musica",
         "volume su", "su il volume", "aumenta il volume", "aumenta volume",
         "aumenta l'audio", "più alto", "volume più alto", "più forte",
         "volume più forte"],
     en=["volume up", "turn up the volume", "turn the volume up", "turn it up",
         "turn up", "louder", "raise the volume", "increase the volume",
         "volume higher", "make it louder", "turn up the music",
         "turn the music up"])
_add("media", "vol_down", "Volume giù", "Volume down",
     it=["abbassa il volume", "abbassa volume", "abbassa", "abbassa l'audio",
         "abbassa la musica", "volume giù", "giù il volume",
         "diminuisci il volume", "riduci il volume", "più basso",
         "volume più basso", "più piano"],
     en=["volume down", "turn down the volume", "turn the volume down",
         "turn it down", "turn down", "quieter", "lower the volume",
         "decrease the volume", "volume lower", "make it quieter", "softer",
         "turn down the music", "turn the music down"])
_add("media", "mute", "Muto", "Mute",
     it=["muto", "muta", "silenzia", "silenzio", "metti muto", "metti in muto",
         "metti il muto", "togli il muto", "togli muto", "togli l'audio",
         "riattiva l'audio", "riattiva audio", "disattiva l'audio",
         "disattiva audio", "silenzia l'audio"],
     en=["mute", "unmute", "mute the sound", "mute the volume", "mute audio",
         "unmute audio", "mute it", "sound off"])
_add("media", "play_pause", "Play/pausa", "Play/pause",
     it=["pausa", "play", "riprendi", "metti in pausa", "metti pausa",
         "metti play", "ferma la musica", "stoppa la musica",
         "riprendi la musica", "pausa la musica", "metti in pausa la musica",
         "fai partire la musica", "play pausa"],
     en=["pause", "resume", "stop the music", "pause the music",
         "play the music", "resume the music", "start the music", "play music",
         "pause music", "resume playback", "pause playback", "unpause"])
_add("media", "next", "Canzone successiva", "Next track",
     it=["prossima canzone", "prossima traccia", "canzone successiva",
         "traccia successiva", "canzone dopo", "salta", "salta canzone",
         "salta la canzone", "salta questa canzone", "skip", "cambia canzone",
         "prossimo brano", "brano successivo", "canzone avanti",
         "avanti canzone"],
     en=["next song", "next track", "skip song", "skip this song", "skip track",
         "skip this track", "skip the song"])
_add("media", "prev", "Canzone precedente", "Previous track",
     it=["canzone precedente", "traccia precedente", "precedente canzone",
         "brano precedente", "canzone prima", "canzone indietro",
         "indietro canzone", "torna alla canzone precedente",
         "torna alla canzone prima"],
     en=["previous song", "previous track", "last song", "last track",
         "go back a song"])

# --- scroll
_add("scroll", ("down", None), "Scorro giù", "Scrolling down",
     it=["scorri giù", "scorri in giù", "scorri verso il basso",
         "scorri in basso", "vai giù", "vai in giù", "scendi", "scendi giù",
         "giù", "scrolla giù", "scrolla", "scorri", "più giù", "vai più giù",
         "vai in basso"],
     en=["scroll down", "scroll", "go down", "down", "move down",
         "scroll downwards"])
_add("scroll", ("up", None), "Scorro su", "Scrolling up",
     it=["scorri su", "scorri in su", "scorri verso l'alto", "scorri in alto",
         "vai su", "vai in su", "sali", "sali su", "su", "scrolla su",
         "torna su", "più su", "vai più su", "vai in alto"],
     en=["scroll up", "go up", "up", "move up", "scroll upwards"])
_add("scroll", ("down", 10), "Pagina giù", "Page down",
     it=["pagina giù", "pagina in giù", "giù di una pagina", "una pagina giù",
         "scorri di una pagina", "scendi di una pagina"],
     en=["page down", "scroll down a page", "down a page",
         "scroll a page down"])
_add("scroll", ("up", 10), "Pagina su", "Page up",
     it=["pagina su", "pagina in su", "su di una pagina", "una pagina su",
         "sali di una pagina"],
     en=["page up", "scroll up a page", "up a page", "scroll a page up"])
_add("keys", "ctrl+end", "Vado in fondo", "Going to the bottom",
     it=["in fondo", "vai in fondo", "scorri in fondo", "scorri fino in fondo",
         "fino in fondo", "vai alla fine", "alla fine", "fine pagina",
         "vai a fine pagina"],
     en=["to the bottom", "scroll to the bottom", "go to the bottom", "bottom",
         "bottom of the page", "go to the end", "scroll to the end"])
_add("keys", "ctrl+home", "Vado in cima", "Going to the top",
     it=["in cima", "vai in cima", "scorri in cima", "torna in cima",
         "all'inizio", "vai all'inizio", "torna all'inizio", "inizio pagina",
         "vai a inizio pagina"],
     en=["to the top", "scroll to the top", "go to the top", "top",
         "back to the top", "top of the page"])

# --- follow-ups
_add("repeat", None, "Ancora", "Again",
     it=["ancora", "ancora un po'", "un po' di più", "di più", "ancora di più",
         "ancora una volta", "un'altra volta", "di nuovo", "un altro po'"],
     en=["a little more", "a bit more", "more", "again", "once more",
         "one more time", "some more", "keep going"])

# --- tabs / windows / editing keys
_add("keys", "ctrl+t", "Nuova scheda", "New tab",
     it=["nuova scheda", "apri nuova scheda", "apri una nuova scheda",
         "nuovo tab", "apri nuovo tab", "nuova tab"],
     en=["new tab", "open new tab", "open a new tab"])
_add("keys", "ctrl+w", "Chiudo la scheda", "Closing tab",
     it=["chiudi scheda", "chiudi la scheda", "chiudi questa scheda",
         "chiudi tab", "chiudi il tab"],
     en=["close tab", "close the tab", "close this tab"])
_add("keys", "ctrl+shift+t", "Riapro la scheda", "Reopening tab",
     it=["riapri scheda", "riapri la scheda", "riapri ultima scheda",
         "riapri la scheda chiusa", "riapri tab"],
     en=["reopen tab", "reopen the tab", "reopen last tab",
         "reopen closed tab"])
_add("keys", "ctrl+tab", "Scheda successiva", "Next tab",
     it=["prossima scheda", "scheda successiva", "scheda dopo",
         "tab successiva", "prossimo tab"],
     en=["next tab"])
_add("keys", "ctrl+shift+tab", "Scheda precedente", "Previous tab",
     it=["scheda precedente", "precedente scheda", "scheda prima",
         "tab precedente"],
     en=["previous tab", "prev tab"])
_add("keys", "f5", "Ricarico la pagina", "Reloading page",
     it=["ricarica", "aggiorna", "ricarica la pagina", "aggiorna la pagina",
         "ricarica questa pagina"],
     en=["refresh", "reload", "refresh the page", "reload the page",
         "refresh this page", "reload this page"])
_add("keys", "alt+left", "Indietro", "Back",
     it=["indietro", "torna indietro", "vai indietro", "pagina indietro",
         "indietro pagina", "pagina precedente"],
     en=["go back", "back", "previous page", "back page"])
_add("keys", "alt+right", "Avanti", "Forward",
     it=["avanti", "vai avanti", "pagina avanti", "avanti pagina",
         "pagina successiva"],
     en=["go forward", "forward", "next page"])
_add("keys", "alt+f4", "Chiudo la finestra", "Closing window",
     it=["chiudi finestra", "chiudi la finestra", "chiudi questa finestra"],
     en=["close window", "close the window", "close this window"])
_add("keys", "windows+down", "Riduco la finestra", "Minimizing window",
     it=["riduci", "minimizza", "riduci finestra", "riduci la finestra",
         "minimizza la finestra", "riduci a icona"],
     en=["minimize", "minimize window", "minimize the window",
         "minimize this window"])
_add("keys", "windows+up", "Ingrandisco la finestra", "Maximizing window",
     it=["ingrandisci", "massimizza", "ingrandisci finestra",
         "ingrandisci la finestra", "massimizza la finestra"],
     en=["maximize", "maximize window", "maximize the window",
         "maximize this window"])
_add("keys", "windows+d", "Mostro il desktop", "Showing desktop",
     it=["mostra desktop", "mostra il desktop", "vai al desktop", "desktop"],
     en=["show desktop", "show the desktop", "go to desktop",
         "go to the desktop"])
_add("keys", "alt+tab", "Cambio finestra", "Switching window",
     it=["cambia finestra", "altra finestra", "finestra precedente"],
     en=["switch window", "switch windows", "previous window"])
_add("keys", "ctrl+c", "Copia", "Copy", it=["copia"], en=["copy"])
_add("keys", "ctrl+v", "Incolla", "Paste", it=["incolla"], en=["paste"])
_add("keys", "ctrl+x", "Taglia", "Cut", it=["taglia"], en=["cut"])
_add("keys", "ctrl+z", "Annulla", "Undo", it=["annulla"], en=["undo"])
_add("keys", "ctrl+y", "Ripeti", "Redo", it=["ripeti", "rifai"], en=["redo"])
_add("keys", "ctrl+s", "Salvo", "Saving", it=["salva"], en=["save"])
_add("keys", "ctrl+a", "Seleziono tutto", "Selecting all",
     it=["seleziona tutto"], en=["select all"])
_add("keys", "windows+shift+s", "Screenshot", "Screenshot",
     it=["screenshot", "cattura schermo", "cattura lo schermo",
         "cattura schermata", "fai screenshot", "fai uno screenshot"],
     en=["take screenshot", "take a screenshot"])
_add("keys", "enter", "Invio", "Enter",
     it=["invio", "premi invio", "premi enter", "dai invio"],
     en=["enter", "press enter", "hit enter"])
_add("keys", "esc", "Esc", "Esc",
     it=["esc", "premi esc", "premi escape"],
     en=["escape", "press escape", "press esc"])
_add("keys", "windows+l", "Blocco il PC", "Locking PC",
     it=["blocca pc", "blocca il pc", "blocca il computer", "blocca schermo",
         "blocca lo schermo"],
     en=["lock pc", "lock the pc", "lock computer", "lock the computer",
         "lock screen", "lock the screen", "lock my pc", "lock my computer"])
_add("keys", "windows+e", "Esplora file", "File Explorer",
     it=["esplora file", "apri esplora file", "esplora risorse",
         "apri esplora risorse", "apri file explorer"],
     en=["file explorer", "open file explorer", "open explorer"])
_add("keys", "windows+i", "Impostazioni", "Settings",
     it=["impostazioni", "apri impostazioni", "apri le impostazioni",
         "apri settings", "impostazioni di windows",
         "apri le impostazioni di windows"],
     en=["settings", "open settings", "open the settings", "windows settings",
         "open windows settings"])

# combos an "open X" command may resolve to through the table
_OPEN_VIA_KEYS = {"windows+i", "windows+e", "ctrl+t"}

# ------------------------------------------------------- amount modifiers
_SMALL = re.compile(
    r"\b(?:di )?(?:un (?:pochino|pochetto|poco|po|attimo)|leggermente|appena|"
    r"just a bit|a little bit|a little|a bit|a tad|slightly)\b")
_BIG = re.compile(
    r"\b(?:di )?(?:molto|tanto|tantissimo|parecchio|un sacco|a lot|a bunch|"
    r"way|much)\b")
_MORE = re.compile(r"\b(?:ancora|di piu|di nuovo|again|some more|more|further)\b")

_VOL_TIMES = {None: 3, "small": 2, "big": 6}
_SCROLL_AMT = {None: 5, "small": 2, "big": 10}


def _squash(s):
    return " ".join(s.split())


def _lookup(k):
    """k = deaccented normalized text -> (entry, size) or (None, None)."""
    e = _TABLE.get(_noart(k))
    if e:
        return e, None
    size, s = None, k
    if _SMALL.search(s):
        size, s = "small", _SMALL.sub(" ", s)
    elif _BIG.search(s):
        size, s = "big", _BIG.sub(" ", s)
    if size:
        e = _TABLE.get(_noart(_squash(s)))
        if e and (e[0] == "scroll" or (e[0] == "media" and e[1] in ("vol_up", "vol_down"))):
            return e, size
    s2 = _noart(_squash(_MORE.sub(" ", s)))
    e = _TABLE.get(s2)
    if e and e[0] == "scroll":
        return e, size
    return None, None


def _entry_result(e, size):
    kind, data, label = e
    if kind == "keys":
        return {"label": label, "steps": [{"a": "keys", "combo": data}]}
    if kind == "media":
        times = _VOL_TIMES[size] if data in ("vol_up", "vol_down") else 1
        return {"label": label, "steps": [{"a": "media", "key": data, "times": times}]}
    if kind == "scroll":
        direction, amount = data
        if amount is None:
            amount = _SCROLL_AMT[size]
        return {"label": label, "steps": [{"a": "scroll", "dir": direction, "amount": amount}]}
    return {"label": label, "steps": [{"a": "repeat"}]}

# ------------------------------------------------------ multi-part guards
_IT_VERBS = {
    "apri", "avvia", "lancia", "crea", "fai", "metti", "scrivi", "digita",
    "cerca", "chiudi", "premi", "clicca", "vai", "manda", "invia", "salva",
    "copia", "incolla", "seleziona", "sposta", "elimina", "cancella",
    "aggiungi", "cambia", "riproduci", "scarica", "togli", "disegna", "colora",
    "ingrandisci", "riduci", "allinea", "esporta", "importa", "rendi",
    "rinomina", "duplica", "ruota", "torna", "usa", "prendi", "trova", "leggi",
    "rispondi", "mostra", "alza", "abbassa", "ferma", "scorri", "sali",
    "scendi", "taglia", "annulla", "ricarica", "aggiorna", "blocca",
    "pubblica", "condividi", "carica", "riempi", "nascondi", "controlla",
    "trascina", "zooma", "fallo", "falla", "fammi", "dammi", "dimmi", "dillo",
}
_IT_ENCLITICS = {"lo", "la", "li", "le", "mi", "ci", "ne", "gli", "melo",
                 "mela", "celo", "cela"}
_EN_VERBS = {
    "open", "launch", "start", "create", "make", "put", "type", "write",
    "search", "close", "press", "click", "go", "send", "save", "copy", "paste",
    "select", "play", "find", "download", "add", "change", "move", "delete",
    "remove", "tell", "show", "read", "reply", "draw", "export", "import",
    "rename", "duplicate", "rotate", "resize", "set", "turn", "scroll", "zoom",
    "use", "take", "get", "do", "run", "stop", "pause", "mute", "minimize",
    "maximize", "switch", "cut", "undo", "redo", "refresh", "reload", "lock",
    "post", "share", "upload", "fill", "color", "align", "hide", "check",
    "drag",
}


def _is_verb(w):
    if w in _IT_VERBS or w in _EN_VERBS:
        return True
    for stem in _IT_VERBS:
        if w.startswith(stem) and w[len(stem):] in _IT_ENCLITICS:
            return True
    return False


def _multi_part(k):
    toks = k.split()
    if "poi" in toks or "then" in toks:
        return True
    for i, t in enumerate(toks[:-1]):
        if t in ("e", "ed", "and") and _is_verb(toks[i + 1]):
            return True
    return False


# ------------------------------------------------------------------ search
_IT_SEARCH = {"cerca", "cercami", "googla", "apri", "aprimi", "vai su",
              "google", "youtube"}

_S_TWO = re.compile(
    r"^(apri|aprimi|vai su|open|go to)\s+(google|youtube)\s+(?:e|ed|and)\s+"
    r"(?:cerca|cercami|trova|search for|search|look for|look up|find)\s+(.+)$")
_S_SUFFIX = re.compile(
    r"^(cerca|cercami|googla|search for|search|look up)\s+(.+?)\s+"
    r"(?:su|sul|on|in)\s+(?:the\s+)?(google|youtube|internet|web)$")
_S_PREFIX = re.compile(
    r"^(cerca|cercami|search)\s+(?:(?:su|sul|on|in)\s+)?(google|youtube)\s+"
    r"(?:for\s+|per\s+)?(.+)$")
_S_BARE = re.compile(
    r"^(cerca|cercami|googla|search for|search|look up|google|youtube)\s+(.+)$")

_SEARCH_STOP = {"file", "files", "cartella", "folder", "desktop", "mail",
                "email", "pc", "computer", "figma", "photoshop", "illustrator",
                "pagina", "page", "documento", "document", "schermo", "screen",
                "progetto", "project", "chat", "qui", "here"}
_SEARCH_BAD_START = {"il", "lo", "la", "i", "gli", "le", "mio", "mia", "miei",
                     "my", "nel", "nella", "nei", "in", "su", "sul", "sulla",
                     "tra", "fra", "dentro", "inside", "this", "questo",
                     "questa", "the"}
_GOOGLE_NOT_QUERY = {"chrome", "drive", "maps", "docs", "translate",
                     "traduttore", "foto", "photos", "calendar", "meet",
                     "earth", "play", "sheets", "slides", "fogli", "documenti",
                     "lens", "home", "keep"}
_YOUTUBE_NOT_QUERY = {"music", "studio", "premium", "tv", "kids", "shorts"}


def _search_result(engine, query, it):
    query = query.strip()
    if not query:
        return None
    shown = query if len(query) <= 40 else query[:37] + "..."
    if engine == "youtube":
        url = "https://www.youtube.com/results?search_query=" + quote_plus(query)
        label = ('Cerco "%s" su YouTube' if it else 'Searching YouTube for "%s"') % shown
    else:
        url = "https://www.google.com/search?q=" + quote_plus(query)
        label = ('Cerco "%s" su Google' if it else 'Searching Google for "%s"') % shown
    return {"label": label, "steps": [{"a": "open_url", "url": url}]}


def _search(n):
    """n = normalized text (accents kept). Returns result, None, or False
    (False = it is a search-like phrase that must go to Claude)."""
    m = _S_SUFFIX.match(n)
    if m:
        return _search_result(m.group(3), m.group(2), m.group(1) in _IT_SEARCH)
    m = _S_PREFIX.match(n)
    if m:
        return _search_result(m.group(2), m.group(3), m.group(1) in _IT_SEARCH)
    m = _S_BARE.match(n)
    if not m:
        return None
    verb, q = m.group(1), m.group(2)
    toks = _deaccent(q).split()
    if verb == "google":
        if toks[0] in _GOOGLE_NOT_QUERY or ("google " + q) in SITES:
            return False
        return _search_result("google", q, True)
    if verb == "youtube":
        if toks[0] in _YOUTUBE_NOT_QUERY:
            return False
        return _search_result("youtube", q, True)
    if toks[0] in _SEARCH_BAD_START or set(toks) & _SEARCH_STOP:
        return False
    return _search_result("google", q, verb in _IT_SEARCH)

# --------------------------------------------------------------- dictation
_FILL = (r"(?:(?:per favore|per piacere|please|grazie|ehi|hey|okay|ok|allora|"
         r"claude)\b[\s,.!:;]*)*")
_RAW_DICT = re.compile(r"^[\s\W]*" + _FILL + r"(scrivi|digita|type|write)\b[\s,:]*(.*?)\s*$",
                       re.I | re.S)
_DICT_BAD_START = {"un", "una", "uno", "an", "a", "ad", "al", "alla", "ai",
                   "to", "il", "lo", "la", "le", "gli", "the", "del", "della",
                   "dei", "qualcosa", "something", "me", "mi", "ci", "us",
                   "qui", "here", "questo", "questa", "this", "quello", "that",
                   "in", "su", "on", "nel", "nella", "come", "how", "cosa",
                   "what", "per", "for"}
_DICT_BAD_ANY = {"email", "e-mail", "mail", "whatsapp", "telegram", "sms",
                 "messaggio", "message"}


def _dictation(raw):
    """Returns result, None (not a dictation phrase) or False (dictation verb
    but the request must go to Claude)."""
    m = _RAW_DICT.match(raw or "")
    if not m:
        return None
    verb, x = m.group(1).lower(), m.group(2).strip()
    x = x.strip("\"'“”«» ").strip()
    if x.endswith(".") and not x.endswith(".."):
        x = x[:-1].rstrip()
    if not x:
        return False
    toks = _deaccent(_clean(x)).split()
    if not toks:
        return False
    it = verb in ("scrivi", "digita")
    if toks[0] in _DICT_BAD_START or (it and toks[0] == "i"):
        return False
    if set(toks) & _DICT_BAD_ANY:
        return False
    shown = x if len(x) <= 40 else x[:37] + "..."
    label = ("Scrivo: %s" if it else "Typing: %s") % shown
    return {"label": label, "steps": [{"a": "type", "text": x}]}


# -------------------------------------------------------------------- open
_OPEN_IT = ("apri", "aprimi", "avvia", "avviami", "lancia")
_OPEN_EN = ("open up", "open", "launch", "start")
_GOTO_IT = ("vai su", "vai a", "portami su")
_GOTO_EN = ("go to", "take me to")
_OPEN_VERBS = "|".join(_OPEN_IT + _OPEN_EN + _GOTO_IT + _GOTO_EN)
_K_OPEN = re.compile(r"^(" + _OPEN_VERBS + r")\s+(.+)$")
_RAW_OPEN = re.compile(r"^[\s\W]*" + _FILL + r"(" + _OPEN_VERBS + r")\b[\s,:]*(.*?)\s*$",
                       re.I | re.S)
_RAW_TRAIL_FILL = re.compile(r"[\s,]+(?:per favore|per piacere|please|grazie)$", re.I)
_RAW_ARTICLE = re.compile(r"^(?:(?:il|lo|la|le|gli|the)\s+|l['’`]\s*)", re.I)
_RAW_APP_WORD = re.compile(r"^(?:app|applicazione|programma)\s+(?:di\s+|of\s+)?", re.I)
_DOMAIN = re.compile(r"^(?:https?://)?[a-z0-9-]+(?:\.[a-z0-9-]+)+(?:/\S*)?$")
_OPEN_STOP = {
    "che", "that", "file", "files", "cartella", "folder", "progetto",
    "project", "documento", "document", "ultimo", "ultima", "last", "mio",
    "mia", "miei", "my", "nuovo", "nuova", "new", "questo", "questa", "this",
    "quello", "quella", "link", "pagina", "page", "foto", "photo", "immagine",
    "image", "video", "mail", "email", "messaggio", "message", "chat",
    "scheda", "tab", "finestra", "window", "menu", "pannello", "panel",
    "download", "scaricati", "recording", "registrazione", "music", "musica",
    "timer", "again", "over", "in", "su", "on", "con", "with", "e", "and",
}


def _open(raw, k):
    """Returns result, None (not an open phrase) or False (open verb but the
    request must go to Claude)."""
    mk = _K_OPEN.match(k)
    if not mk:
        return None
    verb = mk.group(1)
    it = verb in _OPEN_IT or verb in _GOTO_IT
    goto = verb in _GOTO_IT or verb in _GOTO_EN
    mr = _RAW_OPEN.match(raw or "")
    x = mr.group(2) if mr else mk.group(2)
    x = re.sub(r"[\s.!?:\"“”]+$", "", x)
    while _RAW_TRAIL_FILL.search(x):
        x = _RAW_TRAIL_FILL.sub("", x)
    if "," in x or ";" in x:
        return False
    x = _RAW_ARTICLE.sub("", x)
    x = _RAW_APP_WORD.sub("", x)
    x = re.sub(r"\s+app$", "", x, flags=re.I).strip()
    kx = _deaccent(_clean(x))
    toks = kx.split()
    if not toks:
        return False
    if not goto:
        e = _TABLE.get(_noart(kx))
        if e and e[0] == "keys" and e[1] in _OPEN_VIA_KEYS:
            return _entry_result(e, None)
    label = ("Apro %s" if it else "Opening %s") % x
    if kx in SITES:
        return {"label": label, "steps": [{"a": "open_url", "url": SITES[kx]}]}
    if len(toks) == 1 and _DOMAIN.match(kx):
        url = kx if kx.startswith("http") else "https://" + kx
        return {"label": label, "steps": [{"a": "open_url", "url": url}]}
    if goto:
        return False
    if toks[0] in ("un", "una", "uno", "a", "an") or len(toks) > 3:
        return False
    if set(toks) & _OPEN_STOP or any(_is_verb(t) for t in toks[1:]):
        return False
    return {"label": label, "steps": [{"a": "open_app", "name": x}]}

# ------------------------------------------------------------------- match
def match(text):
    """Instant command for `text`, or None when Claude must handle it."""
    n = normalize(text)
    if not n:
        return None
    k = _deaccent(n)
    toks = k.split()
    # the only allowed two-part form: "open google and search for X"
    m = _S_TWO.match(n)
    if m and "poi" not in toks and "then" not in toks:
        return _search_result(m.group(2), m.group(3), m.group(1) in _IT_SEARCH)
    if _multi_part(k):
        return None
    e, size = _lookup(k)
    if e:
        return _entry_result(e, size)
    for handler in (lambda: _search(n), lambda: _dictation(text), lambda: _open(text, k)):
        r = handler()
        if r is not None:
            return r or None
    return None


# ---------------------------------------------------------------- examples
def _k(combo):
    return {"a": "keys", "combo": combo}


def _m(key, times=1):
    return {"a": "media", "key": key, "times": times}


def _s(direction, amount):
    return {"a": "scroll", "dir": direction, "amount": amount}


def _u(url):
    return {"a": "open_url", "url": url}


def _app(name):
    return {"a": "open_app", "name": name}


_G = "https://www.google.com/search?q="
_Y = "https://www.youtube.com/results?search_query="
_R = {"a": "repeat"}

EXAMPLES = [
    # --- italiano: apri / cerca
    ("Apri Spotify.", _app("Spotify")),
    ("apri google", _u(SITES["google"])),
    ("Apri YouTube per favore.", _u(SITES["youtube"])),
    ("Avvia Photoshop.", _app("Photoshop")),
    ("Lancia l'app Blender", _app("Blender")),
    ("Aprimi Figma.", _u(SITES["figma"])),
    ("Apri Visual Studio Code.", _app("Visual Studio Code")),
    ("apri github.com", _u("https://github.com")),
    ("Apri le impostazioni.", _k("windows+i")),
    ("Apri esplora file.", _k("windows+e")),
    ("Vai su Instagram.", _u(SITES["instagram"])),
    ("Claude, apri Claude.", _u(SITES["claude"])),
    ("Cerca Blender su Google.", _u(_G + "blender")),
    ("Cerca tutorial Godot su YouTube.", _u(_Y + "tutorial+godot")),
    ("Cerca ristoranti a Tel Aviv.", _u(_G + "ristoranti+a+tel+aviv")),
    ("Apri Google e cerca logo design.", _u(_G + "logo+design")),
    ("Google font serif eleganti", _u(_G + "font+serif+eleganti")),
    ("YouTube lofi beats.", _u(_Y + "lofi+beats")),
    # --- italiano: volume / musica
    ("Alza il volume.", _m("vol_up", 3)),
    ("Abbassa un po' il volume.", _m("vol_down", 2)),
    ("Alza molto il volume", _m("vol_up", 6)),
    ("Volume giù.", _m("vol_down", 3)),
    ("Più alto.", _m("vol_up", 3)),
    ("Muto.", _m("mute")),
    ("Togli il muto", _m("mute")),
    ("Pausa.", _m("play_pause")),
    ("Metti in pausa", _m("play_pause")),
    ("Riprendi.", _m("play_pause")),
    ("Prossima canzone.", _m("next")),
    ("Canzone precedente.", _m("prev")),
    ("Salta.", _m("next")),
    # --- italiano: scroll
    ("Scorri giù.", _s("down", 5)),
    ("Scorri su", _s("up", 5)),
    ("Scendi un po'.", _s("down", 2)),
    ("Vai su.", _s("up", 5)),
    ("Pagina giù.", _s("down", 10)),
    ("Ancora giù", _s("down", 5)),
    ("Vai in fondo.", _k("ctrl+end")),
    ("Torna in cima.", _k("ctrl+home")),
    ("All'inizio.", _k("ctrl+home")),
    ("Ancora.", _R),
    ("Un po' di più.", _R),
    # --- italiano: schede / finestre / tasti
    ("Nuova scheda.", _k("ctrl+t")),
    ("Chiudi la scheda.", _k("ctrl+w")),
    ("Riapri scheda", _k("ctrl+shift+t")),
    ("Scheda precedente.", _k("ctrl+shift+tab")),
    ("Prossima scheda", _k("ctrl+tab")),
    ("Ricarica la pagina.", _k("f5")),
    ("Indietro.", _k("alt+left")),
    ("Avanti.", _k("alt+right")),
    ("Chiudi la finestra.", _k("alt+f4")),
    ("Riduci.", _k("windows+down")),
    ("Ingrandisci", _k("windows+up")),
    ("Mostra il desktop.", _k("windows+d")),
    ("Cambia finestra.", _k("alt+tab")),
    ("Copia.", _k("ctrl+c")),
    ("Incolla.", _k("ctrl+v")),
    ("Annulla.", _k("ctrl+z")),
    ("Salva.", _k("ctrl+s")),
    ("Seleziona tutto.", _k("ctrl+a")),
    ("Cattura lo schermo.", _k("windows+shift+s")),
    ("Premi invio.", _k("enter")),
    ("Blocca il PC.", _k("windows+l")),
    ("Scrivi ciao a tutti.", {"a": "type", "text": "ciao a tutti"}),
    ("Digita Blender", {"a": "type", "text": "Blender"}),
    # --- english
    ("Open Spotify.", _app("Spotify")),
    ("Open Google and search for Blender.", _u(_G + "blender")),
    ("Launch the Calculator", _app("Calculator")),
    ("Open settings.", _k("windows+i")),
    ("Open file explorer.", _k("windows+e")),
    ("Start Blender.", _app("Blender")),
    ("Go to YouTube.", _u(SITES["youtube"])),
    ("Hey Claude, open YouTube please.", _u(SITES["youtube"])),
    ("Search for Godot multiplayer tutorial.", _u(_G + "godot+multiplayer+tutorial")),
    ("Search lofi beats on YouTube.", _u(_Y + "lofi+beats")),
    ("Volume up.", _m("vol_up", 3)),
    ("Turn it down a bit.", _m("vol_down", 2)),
    ("Louder.", _m("vol_up", 3)),
    ("Much louder", _m("vol_up", 6)),
    ("Mute.", _m("mute")),
    ("Pause.", _m("play_pause")),
    ("Stop the music.", _m("play_pause")),
    ("Next song.", _m("next")),
    ("Previous track.", _m("prev")),
    ("Scroll down.", _s("down", 5)),
    ("Scroll up a little.", _s("up", 2)),
    ("Page down.", _s("down", 10)),
    ("Scroll to the bottom.", _k("ctrl+end")),
    ("Go to the top.", _k("ctrl+home")),
    ("A little more.", _R),
    ("Again", _R),
    ("New tab.", _k("ctrl+t")),
    ("Close tab.", _k("ctrl+w")),
    ("Reopen tab", _k("ctrl+shift+t")),
    ("Next tab.", _k("ctrl+tab")),
    ("Refresh.", _k("f5")),
    ("Go back.", _k("alt+left")),
    ("Close the window.", _k("alt+f4")),
    ("Minimize.", _k("windows+down")),
    ("Maximize", _k("windows+up")),
    ("Show desktop.", _k("windows+d")),
    ("Switch window", _k("alt+tab")),
    ("Copy.", _k("ctrl+c")),
    ("Paste", _k("ctrl+v")),
    ("Undo.", _k("ctrl+z")),
    ("Redo", _k("ctrl+y")),
    ("Save.", _k("ctrl+s")),
    ("Select all.", _k("ctrl+a")),
    ("Take a screenshot.", _k("windows+shift+s")),
    ("Press enter.", _k("enter")),
    ("Escape.", _k("esc")),
    ("Lock the computer.", _k("windows+l")),
    ("Type hello world.", {"a": "type", "text": "hello world"}),
    # --- must go to Claude (None)
    ("Apri Figma e crea un cerchio rosso.", None),
    ("Scrivi a Marco che arrivo tra dieci minuti.", None),
    ("Fai un cerchio.", None),
    ("What's on my screen?", None),
    ("Metti il logo più grande.", None),
    ("Apri Spotify e poi alza il volume.", None),
    ("Open Chrome and then go to YouTube.", None),
    ("Apri il file che ho scaricato ieri.", None),
    ("Write an email to Sara.", None),
    ("Cerca il file del logo sul desktop.", None),
    ("Copia e incolla.", None),
    ("Chiudi.", None),
    ("Next.", None),
    ("Stop.", None),
    ("Manda un messaggio a Luca su WhatsApp.", None),
    ("Crea un nuovo frame in Figma.", None),
    ("Scrivi una caption per Instagram.", None),
    ("Open a new document in Photoshop.", None),
    ("Make the circle red.", None),
    ("Alza il volume e apri Spotify.", None),
    ("Apri Spotify, pausa.", None),
    ("Vai alla prossima slide.", None),
]
