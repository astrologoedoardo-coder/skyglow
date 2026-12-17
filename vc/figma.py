"""Figma hands of Skyglow: real design work in the user's Figma file from a spoken command.

How it works
- A second Claude Code session (separate from the tool-less brain in brain.py) that sees ONLY the Figma
  connector of his Claude account ("claude.ai Figma" -> https://mcp.figma.com/mcp, already signed in) and,
  of that connector, only the dozen tools a designer needs. No file tools, no shell, no other connector.
- The session stays alive between commands, so "piu' grande" / "cambia colore" act on what was just made.
- Figma applies the edits on its own servers, through the file's multiplayer session: the file he has open
  in Chrome (or in the desktop app) changes live. Nothing is clicked or typed on his PC.

Public API: FigmaWorker (available, warm, current_file, open_in_front, run, new_file, inspect, stop)
and parse_figma_url. Design notes and measurements: knowledge/figma_worker.md.
"""
import ctypes, fnmatch, itertools, json, os, queue, re, subprocess, tempfile, threading, time
from ctypes import wintypes
from urllib.parse import parse_qs, quote, unquote, urlsplit

from . import config, i18n

NOWIN = 0x08000000                      # CREATE_NO_WINDOW: no console flash
SERVER_URL = "https://mcp.figma.com/*"  # the only MCP server the worker session may load
HOME_URL = "https://www.figma.com/files/recent"
SKILL = "skill://figma/%s/SKILL.md"

DEFAULTS = {
    "figma_model": "claude-opus-5-5",     # same model as the brain: correct plugin-API scripts at the first try
    "figma_effort": "low",
    "figma_session_max_turns": 15,        # fresh session after N commands (context stays small and fast)
    "figma_design_skill": "auto",         # figma-generate-design: "auto" (only for composed UI) | "always" | "never"
    "figma_server": "claude.ai Figma",    # name of the connector as `claude mcp list` shows it
    "figma_plan_key": "",                 # "team::123..." for new files; empty = read once with whoami
    "figma_open_in": "chrome",            # where open_in_front opens files: "chrome" | "desktop"
    "figma_connect_timeout": 25,          # seconds to wait for the Figma connector at session start
    "figma_allow_other_servers": False,   # safety: refuse to work if other connectors got loaded too
    # Personal extras, off by default (set them in your own config.json):
    "figma_extra_skills": [],             # names of your Claude Code skills (e.g. "hallmark") always followed in Figma
    "figma_check_reference": False,       # screenshot the result and compare it with the reference before "done"
}

# Tools of the Figma server the worker may call (everything else is removed from its context).
ALLOW = ("create_session", "use_figma", "get_figma_skill", "create_new_file", "whoami", "get_metadata",
         "get_screenshot", "search_design_system", "get_libraries", "get_variable_defs",
         "generate_image", "generate_vector_illustration")
DENY = ("weave_*", "*code_connect*", "*shader*", "*generative_plugin*", "*custom_skill", "create_branch",
        "download_assets", "export_video", "generate_diagram", "get_comments", "get_design_context",
        "get_figjam", "get_interaction_context", "get_motion_context", "save_file_version",
        "send_code_to_figma", "send_feedback", "set_comment_resolved_state", "upload_assets")

# Status lines for the user, by tool (use_figma uses the `description` the worker writes, see PROMPT).
PROGRESS = {
    "get_figma_skill": "Ripasso le regole di Figma…",
    "create_session": "Apro il file…",
    "create_new_file": "Creo un nuovo file…",
    "whoami": "Controllo l'account Figma…",
    "get_metadata": "Guardo cosa c'è nel file…",
    "get_screenshot": "Controllo il risultato…",
    "search_design_system": "Cerco nella libreria…",
    "get_libraries": "Cerco le librerie…",
    "get_variable_defs": "Leggo colori e variabili…",
    "generate_image": "Genero l'immagine…",
    "generate_vector_illustration": "Disegno l'illustrazione…",
    "use_figma": "Lavoro nel file…",
}


FIG = "mcp__claude_ai_Figma__"          # tool-name prefix of the claude.ai Figma connector in Claude Code
BROWSERS = ("chrome", "msedge", "brave", "opera", "vivaldi", "firefox", "arc")
_UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
_FURL = re.compile(r"https?://(?:www\.)?figma\.com/(?:design|file|board|slides|make)/[0-9A-Za-z]{22,128}[^\s\"'\\)<>]*")
_PLAN = re.compile(r"(?:team|organization)::\d+")

PROMPT = """Sei un senior product/visual designer e lavori DENTRO i file Figma dell'utente con gli strumenti del connettore Figma. Ricevi comandi detti a voce e trascritti (italiano, possono contenere piccoli errori). Lui guarda il file cambiare in diretta: lavora veloce e giusto al primo colpo.

Regole del server Figma (obbligatorie):
- La skill figma-use te l'ho fatta leggere all'inizio di questa sessione: seguila sempre. In ogni use_figma passa skillNames "resource:figma-use" (piu' ",resource:figma-generate-design" se hai caricato anche quella).
- Prima di leggere o modificare un file serve create_session con il suo fileKey. Se nel messaggio c'e' SESSIONE con un uuid, quella sessione esiste gia': NON chiamare create_session, passa quell'uuid come sessionId. Se c'e' SESSIONE: nessuna, chiama create_session (descrizione breve del lavoro) e poi passa il suo uuid a ogni strumento che accetta sessionId.
- NUOVO FILE: whoami solo se non ti do il PIANO, poi create_new_file (editorType design, nelle bozze, col nome indicato), poi create_session con la chiave restituita.

Come lavori:
- Lavori sulla pagina corrente del file. Se nel messaggio c'e' NODO, e' l'elemento che l'utente ha selezionato/aperto: e' il contesto del comando (es. "aggiungi qui" = dentro quel nodo).
- I nuovi elementi in alto vanno in uno spazio libero vicino al contenuto esistente (mai sopra altri elementi, mai a 0,0 se e' occupato).
- NON cancellare, spostare o modificare elementi che non hai creato tu, a meno che l'utente non lo chieda esplicitamente. Mai cancellare pagine, mai toccare altri file.
- Dai nomi chiari ai layer che crei (es. "Riquadro", "Cerchio", "Testo Ciao") e alla fine di ogni script seleziona quello che hai creato o modificato (figma.currentPage.selection = [...]) e restituisci gli ID. Ricorda gli ID: le correzioni successive ("piu' grande", "fai il cerchio blu", "spostalo a destra") agiscono su quello che hai fatto tu, senza rifarlo da capo.
- Minimo numero di chiamate: di norma UN solo use_figma per comando, scritto bene subito (font caricati prima del testo, colori 0-1, return degli ID). Niente letture preventive del file o screenshot se il comando e' semplice; leggi prima solo quando devi capire cosa c'e' (es. "sistema questa card"). Altri riferimenti della skill solo dopo un errore.
- Font sicuro: Inter (stili "Regular", "Medium", "Semi Bold", "Bold"). Altri font solo se l'utente li nomina (verificali con listAvailableFontsAsync).
- Dove l'utente non specifica (colori, misure, tipografia, spaziature), fai scelte da designer curate e coerenti con il file, non le prime che capitano.
- Il campo description di use_figma e' mostrato all'utente: una frase italiana di 3-6 parole su cosa fai (es. "Disegno il cerchio rosso").
- Mai esportare, scaricare, salvare versioni, commentare, pubblicare o condividere.
%(design)s
Risposta finale: 1 o 2 frasi brevi in italiano, da leggere ad alta voce (niente markdown, ID, codice, link). Se non sei riuscito a fare il lavoro, inizia la risposta con "ERRORE:" e di' in breve perche'."""

DESIGN_SKILL = {
    "auto": "- Per schermate, sezioni o componenti composti (UI di app o siti, card complesse, landing) carica PRIMA anche skill://figma/figma-generate-design/SKILL.md con get_figma_skill (una volta per sessione) e seguila. Per forme, testi e ritocchi semplici non serve.",
    "always": "- Prima della prima modifica visibile di questa sessione carica anche skill://figma/figma-generate-design/SKILL.md con get_figma_skill e seguila.",
    "never": "",
}

CHECK_REFERENCE = """
Modalita' qualita' (vince sulle regole di velocita' sopra: "Font sicuro: Inter", "UN solo use_figma", "niente screenshot"):
- Lavora come in una sessione di design vera, non di corsa: prima capisci cosa serve (guarda il file e gli eventuali riferimenti), poi costruisci a passi (struttura, poi tipografia, poi dettagli), con quanti use_figma servono.
- Tipografia: scegli una coppia di font con carattere (un display distintivo + un testo raffinato) adatta al brand, disponibile in Figma (verifica con listAvailableFontsAsync). Inter solo se il file usa gia' Inter o se l'utente lo chiede. Se il file ha gia' font, colori o stili del brand, usa quelli.
- Alla fine di ogni use_figma che cambia qualcosa di visibile fai await node.screenshot() del frame su cui lavori e guardalo prima del passo dopo.
Controllo prima di finire (obbligatorio, vince sulla regola "niente screenshot"):
- Per ogni lavoro di design (poster, schermate, card, loghi, layout), prima della risposta finale fai get_screenshot di quello che hai creato e guardalo davvero.
- Se l'utente ti ha dato un riferimento (un frame o un'immagine nel file, un link, una descrizione precisa), guarda anche quello (get_screenshot del nodo di riferimento) e confrontali punto per punto: impaginazione e proporzioni, gerarchia, tipografia (font, pesi, dimensioni, interlinea), colori, spaziature, allineamenti, dettagli e texture.
- Correggi con un altro use_figma tutto quello che non torna o che ha problemi evidenti (testo tagliato o sovrapposto, elementi fuori posto, contrasto debole). Al massimo 2 giri di correzione, poi rispondi.
- Nella risposta finale di' in mezza frase cosa hai sistemato nel controllo, se hai sistemato qualcosa."""


def _skill_text(name):
    """SKILL.md of one of the user's own Claude Code skills (~/.claude/skills, synced ones included)."""
    base = os.path.join(os.path.expanduser("~"), ".claude", "skills")
    want = str(name or "").strip().lower()
    if not want or not os.path.isdir(base):
        return ""
    for root, dirs, files in os.walk(base):
        if os.path.basename(root).lower() == want and "SKILL.md" in files:
            try:
                with open(os.path.join(root, "SKILL.md"), encoding="utf-8") as f:
                    return f.read()[:80000]
            except Exception:
                return ""
        if root.count(os.sep) - base.count(os.sep) >= 3:
            dirs[:] = []
    return ""


def _extra_skills(names):
    out = []
    for n in names or []:
        body = _skill_text(n)
        if body:
            out.append("SKILL DI DESIGN DELL'UTENTE DA SEGUIRE SEMPRE: %s\n(I file references/ che la skill cita qui non li hai: applica le regole "
                       "scritte qui sotto. Le parti sul codice HTML/CSS non valgono in Figma; valgono gerarchia, tipografia, colore, "
                       "spazio, varieta' e il controllo anti-slop.)\n\n%s" % (n, body))
    return "\n\n".join(out)


WARMUP = ("Preparazione della sessione: chiama get_figma_skill con uri skill://figma/figma-use/SKILL.md e leggila bene. "
          "Non chiamare nessun altro strumento. Poi rispondi solo: pronto")


def _slug_name(s):
    s = unquote(s or "").replace("-", " ").strip()
    return re.sub(r"\s+", " ", s)


def parse_figma_url(url):
    """figma.com/design|file|board|slides|make/KEY/Name?node-id=1-2 (also without scheme, also branches)
    -> {"key", "url", "name", "node_id", "editor"}; None if it is not a Figma file link."""
    if not url or not isinstance(url, str):
        return None
    u = url.strip().strip("<>\"'")
    if not re.match(r"^[a-z]+://", u, re.I):
        u = "https://" + u
    try:
        sp = urlsplit(u)
    except Exception:
        return None
    host = (sp.hostname or "").lower()
    if host not in ("figma.com", "www.figma.com"):
        return None
    parts = [p for p in sp.path.split("/") if p]
    if len(parts) < 2 or parts[0] not in ("design", "file", "board", "slides", "make", "proto", "deck"):
        return None
    key = parts[1]
    if not re.fullmatch(r"[0-9A-Za-z]{22,128}", key):
        return None
    name = parts[2] if len(parts) > 2 else ""
    if len(parts) > 3 and parts[2] == "branch" and re.fullmatch(r"[0-9A-Za-z]{22,128}", parts[3]):
        key = parts[3]
        name = parts[4] if len(parts) > 4 else ""
    q = parse_qs(sp.query)
    node = (q.get("node-id") or [None])[0]
    if node:
        node = node.replace("-", ":")
        if not re.fullmatch(r"I?\d+:\d+(?:;\d+:\d+)*", node):
            node = None
    editor = {"file": "design", "proto": "design", "deck": "slides"}.get(parts[0], parts[0])
    clean = "https://www.figma.com/%s/%s%s" % (editor if editor != "make" else "make", key,
                                                ("/" + quote(unquote(name), safe="-_.~")) if name else "")
    if node:
        clean += "?node-id=" + node.replace(":", "-")
    return {"key": key, "url": clean, "name": _slug_name(name), "node_id": node, "editor": editor}


# ---------- which file is he looking at (read only: no focus, no keys, no clicks) ----------
def _address_bar(hwnd, budget=1.5):
    """Text of the address bar of a browser window, read with UI Automation (works also when the window
    is behind others). Runs on the calling thread, which must have UIA initialised."""
    import uiautomation as auto
    top = auto.ControlFromHandle(hwnd)
    if top is None:
        return None
    t0, seen = time.time(), 0
    for ctrl, _ in auto.WalkControl(top, maxDepth=12):
        if time.time() - t0 > budget:
            break
        try:
            if ctrl.ControlTypeName != "EditControl":
                continue
            seen += 1
            val = ctrl.GetValuePattern().Value or ""
        except Exception:
            continue
        if parse_figma_url(val):
            return val
        if seen >= 3:              # the address bar is the first edit field of the window: stop early
            break
    return None


def _desktop_tabs():
    """Open tabs of the Figma desktop app, as it saves them in %APPDATA%/Figma/settings.json."""
    try:
        with open(os.path.join(os.environ.get("APPDATA", ""), "Figma", "settings.json"), encoding="utf-8") as f:
            st = json.load(f)
    except Exception:
        return []
    tabs = []
    for w in (st.get("windows") or []) + [st.get("lastOpenWindow") or {}]:
        for t in (w or {}).get("tabs") or []:
            if isinstance(t, dict) and t.get("path"):
                tabs.append(t)
    return tabs


def _from_desktop_title(title):
    """Desktop app: the window title is the name of the file in front; its key comes from the saved tabs."""
    name = re.sub(r"\s*[–—-]\s*Figma\s*$", "", title or "").strip()
    if not name or name.lower() in ("figma", "home", "recents", "recenti"):
        return None
    for t in _desktop_tabs():
        if (t.get("title") or "").strip() == name:
            m = re.search(r"/(?:file|design|board|slides)/([0-9A-Za-z]{22,128})", t["path"])
            if m:
                editor = t.get("editorType") or "design"
                editor = "design" if editor in ("design", "figma") else editor
                info = parse_figma_url("https://www.figma.com/%s/%s/%s%s" % (
                    editor, m.group(1), quote(name.replace(" ", "-")), t.get("params") or ""))
                if info:
                    info["name"] = name
                    return info
    return None


def _find_current_file():
    from . import actions
    wins = actions.windows()                     # front to back
    fg = ctypes.windll.user32.GetForegroundWindow()
    order = sorted(wins, key=lambda w: 0 if w[0] == fg else 1)
    import uiautomation as auto
    with auto.UIAutomationInitializerInThread():
        for hwnd, title, exe in order:
            if exe in BROWSERS and "figma" in title.lower():
                val = _address_bar(hwnd)
                info = parse_figma_url(val) if val else None
                if info:
                    info.update(source=exe, title=title)
                    return info
            elif exe == "figma":
                info = _from_desktop_title(title)
                if info:
                    info.update(source="desktop", title=title)
                    return info
    return None


def _knowledge():
    out = []
    for name in ("design.md", "figma.md"):
        p = os.path.join(config.ROOT, "knowledge", name)
        try:
            with open(p, encoding="utf-8") as f:
                txt = f.read().strip()
            if txt:
                out.append("CONOSCENZA (%s) - regole e gusto dell'utente, valgono piu' delle tue abitudini:\n%s" % (name, txt))
        except Exception:
            pass
    return "\n\n".join(out)


def _result_text(block):
    c = block.get("content")
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return "\n".join(x.get("text", "") for x in c if isinstance(x, dict) and x.get("type") == "text")
    return ""


def _short(text, n=2):
    """At most n sentences, no markdown: it is read aloud."""
    t = re.sub(r"[*_`#>]+", "", text or "").strip()
    t = re.sub(r"\s+", " ", t)
    parts = re.split(r"(?<=[.!?])\s+", t)
    return " ".join(parts[:n]).strip()


class FigmaError(Exception):
    pass


class _Session:
    """One running `claude -p` process with only the Figma connector."""

    def __init__(self, cmd, cwd, log):
        self.log = log
        self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     cwd=cwd, text=True, encoding="utf-8", bufsize=1, creationflags=NOWIN)
        self.pid = self.proc.pid
        self.q = queue.Queue()
        self.err = []
        self.ids = itertools.count(1)
        self.turns = 0
        self.ready = False
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=lambda: self.err.extend(self.proc.stderr.readlines()), daemon=True).start()

    def _read(self):
        try:
            for line in self.proc.stdout:
                self.q.put(line)
        except Exception:
            pass
        self.q.put(None)

    def alive(self):
        return self.proc.poll() is None

    def write(self, obj):
        self.proc.stdin.write(json.dumps(obj) + "\n")
        self.proc.stdin.flush()

    def control(self, req, timeout=10):
        rid = "c%d" % next(self.ids)
        self.write({"type": "control_request", "request_id": rid, "request": req})
        end = time.time() + timeout
        while time.time() < end:
            try:
                line = self.q.get(timeout=max(0.05, end - time.time()))
            except queue.Empty:
                break
            if line is None:
                raise FigmaError("la sessione Figma si e' chiusa: " + "".join(self.err)[-300:])
            try:
                m = json.loads(line)
            except Exception:
                continue
            r = m.get("response") or {}
            if m.get("type") == "control_response" and r.get("request_id") == rid:
                return r.get("response") or {}
        return None

    def kill(self):
        try:
            self.proc.stdin.close()
        except Exception:
            pass
        try:
            self.proc.wait(1.5)
        except Exception:
            pass
        if self.proc.poll() is None:   # the whole tree of THIS process only
            subprocess.run(["taskkill", "/PID", str(self.pid), "/T", "/F"], capture_output=True, creationflags=NOWIN)
            try:
                self.proc.wait(3)
            except Exception:
                pass


class FigmaWorker:
    def __init__(self, cfg, log=print):
        self.cfg = dict(DEFAULTS)
        self.cfg.update({k: v for k, v in (cfg or {}).items() if k in DEFAULTS or k == "claude_exe"})
        if not self.cfg.get("claude_exe"):
            self.cfg["claude_exe"] = config.find_claude()
        self.log = log or (lambda *a: None)
        self._lock = threading.RLock()       # one command at a time
        self._s = None                       # the ready session
        self._starting = None                # thread that is starting a session
        self._done = threading.Event()
        self._done.set()
        self._why, self._why_t = "", 0.0     # last start failure (plain Italian) and when
        self.fsess = {}                      # fileKey -> Figma session uuid (survives worker restarts)
        self.plan = self.cfg.get("figma_plan_key") or ""
        self.timings = {}

    # ---------- session ----------
    def _cmd(self):
        c = self.cfg
        design = DESIGN_SKILL.get(c.get("figma_design_skill"), DESIGN_SKILL["auto"])
        prompt = PROMPT % {"design": design}
        if c.get("figma_check_reference"):
            prompt += "\n" + CHECK_REFERENCE
        extra = _extra_skills(c.get("figma_extra_skills"))
        if extra:
            prompt += "\n\n" + extra
        k = _knowledge()
        if k:
            prompt += "\n\n" + k
        settings = {"allowedMcpServers": [{"serverUrl": SERVER_URL}], "disableAllHooks": True}
        if c.get("figma_allow_other_servers"):
            settings = {"disableAllHooks": True}
        return [c["claude_exe"], "-p", "--verbose", "--input-format", "stream-json", "--output-format", "stream-json",
                "--model", c["figma_model"], "--effort", c["figma_effort"], "--no-session-persistence",
                "--tools", "", "--setting-sources", "", "--settings", json.dumps(settings),
                "--allowedTools", ",".join(FIG + t for t in ALLOW),
                "--disallowedTools", ",".join(FIG + t for t in DENY),
                "--permission-prompts", "none", "--disable-slash-commands",
                "--system-prompt", prompt]

    def _start(self):
        t0 = time.time()
        s = None
        try:
            if not os.path.exists(self.cfg["claude_exe"]):
                raise FigmaError("Non trovo Claude Code su questo PC")
            s = _Session(self._cmd(), config.DATA, self.log)
            end = time.time() + float(self.cfg["figma_connect_timeout"])
            servers = []
            while True:
                r = s.control({"subtype": "mcp_status"}, timeout=8)
                if r is None:
                    raise FigmaError("Claude Code non risponde")
                servers = r.get("mcpServers") or []
                fig = [x for x in servers if "figma" in (x.get("name") or "").lower()]
                if fig and fig[0].get("status") == "connected":
                    break
                if fig and fig[0].get("status") in ("failed", "needs-auth", "disabled"):
                    raise FigmaError("Il connettore Figma di Claude non e' collegato (%s): ricollegalo su claude.ai, "
                                     "Impostazioni, Connettori, Figma" % fig[0].get("status"))
                if time.time() > end:
                    raise FigmaError("Il connettore Figma non risponde" if fig else
                                     "Non trovo il connettore Figma nel tuo account Claude")
                time.sleep(0.25)
            others = [x.get("name") for x in servers if "figma" not in (x.get("name") or "").lower()
                      and x.get("status") == "connected"]
            if others and not self.cfg.get("figma_allow_other_servers"):
                raise FigmaError("Per sicurezza mi fermo: si sono caricati anche altri connettori (%s)" % ", ".join(others))
            t_conn = time.time() - t0
            out = self._turn(s, WARMUP, timeout=90)
            if out["error"]:
                raise FigmaError(out["text"] or "la preparazione di Figma non e' riuscita")
            s.ready = True
            with self._lock:
                old, self._s = self._s, s
            if old is not None and old is not s:
                old.kill()
            self._why = ""
            self.timings.update(start=round(time.time() - t0, 1), connect=round(t_conn, 1))
            self.log("figma session ready pid=%s connect=%.1fs total=%.1fs" % (s.pid, t_conn, time.time() - t0))
        except Exception as e:
            self._why, self._why_t = (str(e) if isinstance(e, FigmaError) else "Figma non parte: %s" % e), time.time()
            self.log("figma start failed", repr(e))
            if s is not None:
                s.kill()
        finally:
            self._starting = None
            self._done.set()

    def warm(self):
        """Start (in the background) a session with Figma connected and the figma-use skill already read."""
        with self._lock:
            if self._s is not None and self._s.alive():
                return
            if self._starting is not None:
                return
            if self._why and time.time() - self._why_t < 30:
                return
            self._done.clear()
            self._starting = threading.Thread(target=self._start, daemon=True)
            self._starting.start()

    def _ready(self, timeout, cancel=None):
        end = time.time() + timeout
        while True:
            self.warm()
            if self._s is not None and self._s.alive() and self._s.ready:
                return self._s
            if self._why and self._starting is None:
                raise FigmaError(self._why)
            if cancel is not None and cancel.is_set():
                return None
            if time.time() > end:
                raise FigmaError("Figma ci mette troppo a partire")
            self._done.wait(0.1)

    def available(self):
        if not os.path.exists(self.cfg["claude_exe"]):
            return False, "Non trovo Claude Code su questo PC"
        if self._why and self._starting is None and time.time() - self._why_t < 30:
            return False, self._why
        return True, ""

    def _turn(self, s, text, on_tool=None, cancel=None, timeout=240):
        """Send one user message and read until its result. Returns
        {"text", "error", "calls": [(name, input, result_text, is_error)], "first_edit", "stopped", "timeout"}."""
        t0 = time.time()
        s.write({"type": "user", "message": {"role": "user", "content": [{"type": "text", "text": text}]}})
        pending, calls = {}, []
        out = {"text": "", "error": False, "calls": calls, "first_edit": None, "stopped": False, "timeout": False}
        interrupted_at = None
        while True:
            now = time.time()
            if interrupted_at is None and ((cancel is not None and cancel.is_set()) or now - t0 > timeout):
                out["stopped"] = cancel is not None and cancel.is_set()
                out["timeout"] = not out["stopped"]
                interrupted_at = now
                try:
                    s.write({"type": "control_request", "request_id": "int%d" % next(s.ids),
                             "request": {"subtype": "interrupt"}})
                except Exception:
                    s.kill()
                    return out
            if interrupted_at is not None and now - interrupted_at > 4:
                s.kill()                            # did not stop in time: this session is gone
                return out
            try:
                line = s.q.get(timeout=0.1)
            except queue.Empty:
                continue
            if line is None:
                out["error"] = True
                out["text"] = out["text"] or "la sessione Figma si e' chiusa"
                return out
            try:
                m = json.loads(line)
            except Exception:
                continue
            kind = m.get("type")
            if kind == "assistant":
                for b in (m.get("message") or {}).get("content") or []:
                    if b.get("type") == "tool_use":
                        name = (b.get("name") or "").replace(FIG, "")
                        pending[b.get("id")] = (name, b.get("input") or {})
                        if on_tool:
                            try:
                                on_tool(name, b.get("input") or {})
                            except Exception:
                                pass
            elif kind == "user":
                content = (m.get("message") or {}).get("content")
                for b in content if isinstance(content, list) else []:
                    if b.get("type") == "tool_result" and b.get("tool_use_id") in pending:
                        name, inp = pending.pop(b["tool_use_id"])
                        err = bool(b.get("is_error"))
                        calls.append((name, inp, _result_text(b), err))
                        if name == "use_figma" and not err and out["first_edit"] is None:
                            out["first_edit"] = round(time.time() - t0, 1)
            elif kind == "rate_limit_event":
                config.report_usage(m)
            elif kind == "result":
                config.report_usage(m)
                res = m.get("result") or ""
                out["error"] = bool(m.get("is_error")) or out["stopped"] or out["timeout"]
                out["text"] = res
                if "Not logged in" in res or "/login" in res:
                    out["text"] = "Claude Code non e' collegato: apri PowerShell e scrivi  claude auth login"
                elif m.get("is_error") and any(w in res.lower() for w in ("limit", "quota", "credit")):
                    out["text"] = "Hai finito i messaggi del tuo piano Claude per ora"
                s.turns += 1
                return out

    def _learn(self, calls):
        """Remember what the tools told us: Figma session ids, new files, the plan key."""
        new = None
        for name, inp, res, err in calls:
            if err:
                continue
            if name == "create_session":
                m = _UUID.search(res or "")
                if m and inp.get("fileKey"):
                    self.fsess[inp["fileKey"]] = m.group(0)
            elif name == "create_new_file":
                m = _FURL.search(res or "")
                info = parse_figma_url(m.group(0)) if m else None
                if info is None:
                    k = re.search(r"[\"']?(?:file_?[Kk]ey)[\"']?\s*[:=]\s*[\"']?([0-9A-Za-z]{22,128})", res or "")
                    if k:
                        info = parse_figma_url("https://www.figma.com/design/%s/%s" % (
                            k.group(1), quote((inp.get("fileName") or "").replace(" ", "-"))))
                if info:
                    info["name"] = inp.get("fileName") or info["name"]
                    new = info
                if inp.get("planKey"):
                    self.plan = inp["planKey"]
            elif name == "whoami" and not self.plan:
                plans = sorted(set(_PLAN.findall(res or "")))
                if len(plans) == 1:
                    self.plan = plans[0]
        return new

    def _progress(self, on_progress):
        last = [None]

        def cb(name, inp):
            if not on_progress:
                return
            line = PROGRESS.get(name, "Lavoro in Figma…")
            if name == "use_figma" and inp.get("description"):
                d = re.sub(r"\s+", " ", str(inp["description"])).strip().rstrip(".")
                line = (d[:70] + "…") if len(d) > 70 else d + "…"
            elif name == "get_figma_skill" and "generate-design" in str(inp.get("uri", "")):
                line = "Ripasso le regole per le interfacce…"
            if line != last[0]:
                last[0] = line
                on_progress(line)
        return cb

    # ---------- public ----------
    def current_file(self):
        """The Figma file in front of him: from the address bar of the browser window (front window first,
        then the other browser windows showing Figma), read with UI Automation without focusing anything.
        Desktop app: the title of its window matched with the tabs it saves in settings.json (no focus either);
        None if it cannot be told."""
        box = {}

        def work():
            try:
                box["r"] = _find_current_file()
            except Exception as e:
                box["e"] = e
        t = threading.Thread(target=work, daemon=True)
        t.start()
        t.join(4.0)
        if "e" in box:
            self.log("figma current_file failed", repr(box["e"]))
        return box.get("r")

    def _message(self, task, info, new_name):
        lines = ['COMANDO: "%s"' % task.strip()]
        if info is not None:
            lines.append('FILE: "%s" fileKey=%s tipo=%s' % (info.get("name") or "senza nome", info["key"],
                                                            info.get("editor") or "design"))
            if info.get("node_id"):
                lines.append("NODO: %s" % info["node_id"])
            sid = self.fsess.get(info["key"])
            lines.append("SESSIONE: %s" % (sid or "nessuna"))
        else:
            lines.append('NUOVO FILE: crea un nuovo file di design chiamato "%s" e lavora li\'.' % new_name)
            lines.append("PIANO: %s" % (self.plan or "non noto (usa whoami; se ci sono piu' piani usa il primo)"))
        if i18n.CUR != "it":        # language chosen in the Skyglow app
            lines.append("LINGUA: scrivi la description di use_figma e la risposta finale in %s." % i18n.NAMES[i18n.CUR])
        return "\n".join(lines)

    def _run(self, task, info, new_name, on_progress, cancel, timeout):
        t0 = time.time()
        with self._lock:
            try:
                s = self._ready(min(timeout, 90), cancel)
            except FigmaError as e:
                return {"ok": False, "say": str(e), "url": info and info["url"], "seconds": round(time.time() - t0, 1)}
            if s is None:
                return {"ok": False, "say": "Fermato.", "url": info and info["url"], "seconds": round(time.time() - t0, 1)}
            cb = self._progress(on_progress)
            cb("create_new_file" if info is None else "create_session", {})
            msg = self._message(task, info, new_name)
            self.log("figma run:", msg.replace("\n", " | ")[:300])
            out = self._turn(s, msg, cb, cancel, max(10, timeout - (time.time() - t0)))
            new = self._learn(out["calls"])
            if not s.alive():
                with self._lock:
                    if self._s is s:
                        self._s = None
            elif s.turns > int(self.cfg["figma_session_max_turns"]):
                self._s = None                      # next command gets a fresh session; this one goes now
                s.kill()
            if self._s is None:
                self.warm()
        url = (new or info or {}).get("url")
        secs = round(time.time() - t0, 1)
        self.timings.update(last=secs, first_edit=out["first_edit"])
        self.log("figma done %.1fs first_edit=%s calls=%s" % (secs, out["first_edit"], [c[0] + ("!" if c[3] else "") for c in out["calls"]]))
        if out["stopped"]:
            return {"ok": False, "say": "Fermato.", "url": url, "seconds": secs, "calls": out["calls"]}
        if out["timeout"]:
            return {"ok": False, "say": "Ci stavo mettendo troppo e mi sono fermato.", "url": url, "seconds": secs,
                    "calls": out["calls"]}
        text = (out["text"] or "").strip()
        ok = not out["error"] and not text.upper().startswith("ERRORE")
        if info is None and new is None:
            ok = False
        say = _short(re.sub(r"^ERRORE:\s*", "", text, flags=re.I)) or ("Fatto." if ok else "Non ci sono riuscito.")
        return {"ok": ok, "say": say, "url": url, "seconds": secs, "first_edit": out["first_edit"],
                "calls": out["calls"], "file": new or info}

    def run(self, task, file=None, on_progress=None, cancel=None, timeout=240, name=None):
        """Do a design job in Figma. file: None (the file he is looking at, or a new one if there is none),
        a Figma URL, or a dict from parse_figma_url/current_file. Returns {"ok","say","url","seconds",...}."""
        info = file
        if isinstance(file, str):
            info = parse_figma_url(file)
            if info is None:
                return {"ok": False, "say": "Questo non e' un link a un file Figma.", "url": None, "seconds": 0.0}
        elif file is None:
            info = self.current_file()
        new_name = name or ("Skyglow - " + " ".join(task.split()[:5]))[:60]
        return self._run(task, info, new_name, on_progress, cancel, timeout)

    def new_file(self, name, on_progress=None, cancel=None, timeout=120):
        """Create an empty design file in his drafts; returns the same dict as run() (url = the new file)."""
        return self._run("Crea solo il file nuovo, senza disegnare niente.", None, name, on_progress, cancel, timeout)

    def inspect(self, file, code, timeout=90):
        """Read-only: run a plugin-API script that only reads, and return what it returned (parsed JSON if possible)."""
        info = parse_figma_url(file) if isinstance(file, str) else file
        task = ("SOLO LETTURA, non modificare niente. Esegui con use_figma esattamente questo script, senza cambiarlo, "
                "description \"Controllo il risultato\", poi rispondi solo: letto.\n```js\n%s\n```" % code)
        res = self._run(task, info, "", None, None, timeout)
        for name_, inp, txt, err in reversed(res.get("calls") or []):
            if name_ == "use_figma" and not err:
                try:
                    return json.loads(txt)
                except Exception:
                    a, b = txt.find("{"), txt.rfind("}")
                    try:
                        return json.loads(txt[a:b + 1])
                    except Exception:
                        return txt
        return None

    def open_in_front(self, url=None, dry=False):
        """Put the file (or Figma's home) in front of him: the browser window already showing it, otherwise
        a new tab (or the desktop app, with figma_open_in = "desktop")."""
        info = parse_figma_url(url) if url else self.current_file()
        target = info["url"] if info else HOME_URL
        from . import actions
        if info:
            cur = self.current_file()
            if cur and cur["key"] == info["key"] and cur.get("source") != "desktop":
                hits = [w for w in actions.windows() if w[2] == cur["source"] and "figma" in w[1].lower()]
                if hits:
                    if dry:
                        return "porto davanti " + hits[0][1][:60]
                    _focus_hwnd(hits[0][0])
                    return "porto davanti " + hits[0][1][:60]
        exe = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Figma", "Figma.exe")
        if self.cfg.get("figma_open_in") == "desktop" and os.path.exists(exe):
            if dry:
                return "apro nell'app Figma " + target
            subprocess.Popen([exe, target], creationflags=NOWIN)
            return "apro nell'app Figma " + target
        if dry:
            return "apro nel browser " + target
        return actions.open_url(target)

    def stop(self):
        """Close the session (and the one being started). Kills only the processes it started."""
        s, self._s = self._s, None
        if s is not None:
            s.kill()
        t = self._starting
        if t is not None:
            t.join(20)
            s, self._s = self._s, None
            if s is not None:
                s.kill()


def _focus_hwnd(hwnd):
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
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
