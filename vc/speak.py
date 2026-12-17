"""Spoken replies: offline text-to-speech for Skyglow (Supertonic-3, ONNX Runtime on the CPU).

Speech is made on the PC: the model files live in models/tts/supertonic-3. On the first start they are
downloaded once from Hugging Face (Supertone/supertonic-3, OpenRAIL-M licence, see README); after that
nothing is downloaded. One voice style is used for Italian and English (the model is multilingual),
so the assistant keeps the same voice in both languages.

Speaker.say() is non-blocking: the text is cleaned (markdown, emoji, URLs), numbers are written out,
it is split into sentences and a worker thread synthesizes them one by one while the previous one
plays, so the first sentence is heard as soon as it is ready. A new say() or stop() drops everything
queued and silences the output within one audio block (~23 ms).
"""
import os, re, threading, time, unicodedata, collections
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_DIR = os.path.join(ROOT, "models", "tts", "supertonic-3")
ELEVEN_KEY_FILE = os.path.join(ROOT, "data", "elevenlabs.key")   # the user's own key, written by the Skyglow app


def eleven_key():
    try:
        with open(ELEVEN_KEY_FILE, encoding="utf-8") as f:
            return f.read().strip()
    except Exception:
        return ""

DEFAULTS = {"voice_it": "F5", "voice_en": "F5", "voice_speed": 1.05, "voice_volume": 0.9,
            "tts_threads": 2, "tts_steps": 4,
            "tts_engine": "pc", "eleven_voice": "", "eleven_model": ""}   # ElevenLabs choice survives a restart

# ----------------------------------------------------------------------------------------------
# text cleaning
# ----------------------------------------------------------------------------------------------
_URL = re.compile(r"(?:https?://|www\.)[^\s<>()\[\]]+|\b[\w.-]+\.(?:com|it|org|net|io|dev)(?:/[^\s<>()]*)?\b",
                  re.I)
_MD_IMG = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_MD_LINK = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_FENCE = re.compile(r"```.*?(```|$)", re.S)
_INLINE_CODE = re.compile(r"`([^`]*)`")
_EMPH = re.compile(r"(\*\*|__|\*|~~)(?=\S)(.+?)(?<=\S)\1")
_UNDERSCORE_EMPH = re.compile(r"(?<!\w)_(?=\S)(.+?)(?<=\S)_(?!\w)")
_ENDP = re.compile(r"[.!?…:;,]$")


def _is_emoji(ch):
    o = ord(ch)
    if o in (0x200D, 0xFE0F, 0xFE0E, 0x20E3) or 0x1F000 <= o <= 0x1FAFF or 0x2600 <= o <= 0x27BF \
            or 0x2B00 <= o <= 0x2BFF or 0xE000 <= o <= 0xF8FF or 0x1F1E6 <= o <= 0x1F1FF:
        return True
    return unicodedata.category(ch) in ("So", "Cs", "Co")


def clean(text, lang="it"):
    """Markdown/emoji/URL-free plain text, one sentence per line break."""
    t = str(text or "")
    t = _FENCE.sub(" ", t)
    t = _MD_IMG.sub(" ", t)
    t = _MD_LINK.sub(r"\1", t)
    t = _URL.sub(" link ", t)
    t = _INLINE_CODE.sub(r"\1", t)
    for _ in range(2):
        t = _EMPH.sub(r"\2", t)
    t = _UNDERSCORE_EMPH.sub(r"\1", t)
    t = "".join(" " if _is_emoji(c) else c for c in t)
    lines = []
    for ln in t.splitlines():
        ln = ln.strip()
        if re.fullmatch(r"[|:\-\s]+", ln or "-"):          # table rules, --- separators, blank lines
            continue
        ln = re.sub(r"^#{1,6}\s*", "", ln)                  # headings
        ln = re.sub(r"^>\s*", "", ln)                       # quotes
        ln = re.sub(r"^(?:[-*+•]|\d{1,2}[.)])\s+", "", ln)   # list bullets / numbered items
        ln = ln.strip("|").replace("|", ", ")               # table cells
        ln = re.sub(r"[*_#~`<>\[\]{}^\\]", " ", ln)
        ln = re.sub(r"\s+", " ", ln).strip()
        if not ln:
            continue
        if not _ENDP.search(ln):
            ln += "."
        lines.append(ln)
    t = " ".join(lines)
    t = re.sub(r"(?:\blink\b[\s,.]*){2,}", "link ", t)       # several URLs in a row -> one "link"
    t = re.sub(r"\s+([.,!?;:])", r"\1", t)
    t = re.sub(r"([.!?])[.,]+", r"\1", t)
    return re.sub(r"\s+", " ", t).strip()


# ----------------------------------------------------------------------------------------------
# language detection (Italian / English only, Italian on a tie)
# ----------------------------------------------------------------------------------------------
_IT_W = set("""il lo gli la le un una uno di da del della dei delle dal nel nella sul sulla con per tra fra
che non è e ed ho hai ha abbiamo hanno sono sei siamo siete questo questa questi quello quella cosa come
perché perche più piu anche ma ciao grazie fatto fatta apro aperto aperta ecco bene sì si già gia ancora
dove quando quale quanto adesso ora poi vuoi vorrei puoi posso devo mi ti ci vi ne lo nuovo nuova file
cartella salvato salvata finito pronto pronta scusa prego allora qui qua tutto tutti niente nulla sempre
oggi domani ieri ore minuti messaggi messaggio dei degli alle alla al ai""".split())
_EN_W = set("""the of to and is are was were i you it this that what how why not do does did have has had
can could would should will be been being ok okay done sorry please hello hi yes your my we they he she
there here with for from just now already opened open saved created file folder new ready sure thanks
thank let me want would like about which when where all any some one an at by""".split())


def detect_lang(text):
    t = (text or "").lower().replace("’", "'")
    it = en = 0
    it += 2 * len(re.findall(r"[àèéìòù]", t))
    it += 2 * len(re.findall(r"\b(?:l|un|dell|nell|all|sull|dall|c|d|quest|po)'", t))
    en += 2 * len(re.findall(r"\w'(?:s|t|re|m|ll|ve|d)\b", t))
    for w in re.findall(r"[a-zàèéìòù]+", t):
        if w in _IT_W and w not in _EN_W:
            it += 1
        elif w in _EN_W and w not in _IT_W:
            en += 1
    return "en" if en > it else "it"


# ----------------------------------------------------------------------------------------------
# numbers and symbols
# ----------------------------------------------------------------------------------------------
_IT_U = "zero uno due tre quattro cinque sei sette otto nove dieci undici dodici tredici quattordici " \
        "quindici sedici diciassette diciotto diciannove".split()
_IT_T = "_ _ venti trenta quaranta cinquanta sessanta settanta ottanta novanta".split()


def _it_lt1000(n):
    if n < 20:
        return _IT_U[n]
    if n < 100:
        t, u = divmod(n, 10)
        w = _IT_T[t]
        if u in (1, 8):
            w = w[:-1]
        return w + ("" if u == 0 else ("tré" if u == 3 else _IT_U[u]))
    h, r = divmod(n, 100)
    w = "cento" if h == 1 else _IT_U[h] + "cento"
    if r == 0:
        return w
    if r // 10 == 8:                                   # centottanta
        w = w[:-1]
    return w + _it_lt1000(r)


def it_number(n):
    n = int(n)
    if n < 0:
        return "meno " + it_number(-n)
    if n < 1000:
        return _it_lt1000(n)
    if n < 1000000:
        k, r = divmod(n, 1000)
        w = "mille" if k == 1 else _it_lt1000(k) + "mila"
        return w + (_it_lt1000(r) if r else "")
    if n < 1000000000:
        m, r = divmod(n, 1000000)
        w = "un milione" if m == 1 else _it_lt1000(m) + " milioni"
        return w + (" " + it_number(r) if r else "")
    return " ".join(_IT_U[int(d)] for d in str(n))


_EN_U = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen " \
        "sixteen seventeen eighteen nineteen".split()
_EN_T = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def _en_lt1000(n):
    if n < 20:
        return _EN_U[n]
    if n < 100:
        t, u = divmod(n, 10)
        return _EN_T[t] + ("" if u == 0 else "-" + _EN_U[u])
    h, r = divmod(n, 100)
    return _EN_U[h] + " hundred" + (" " + _en_lt1000(r) if r else "")


def en_number(n):
    n = int(n)
    if n < 0:
        return "minus " + en_number(-n)
    if n < 1000:
        return _en_lt1000(n)
    for div, name in ((1000000000, "billion"), (1000000, "million"), (1000, "thousand")):
        if n >= div:
            q, r = divmod(n, div)
            return en_number(q) + " " + name + (" " + en_number(r) if r else "")
    return str(n)


def _digits(s, lang):
    U = _IT_U if lang == "it" else _EN_U
    return " ".join(U[int(d)] for d in s)


def normalize_numbers(t, lang):
    num = it_number if lang == "it" else en_number
    it = lang == "it"
    # times 15:30 / 3:30 PM
    def _time(m):
        h, mi = int(m.group(1)), int(m.group(2))
        if it:
            return num(h) + ("" if mi == 0 else " e " + num(mi))
        return num(h) + ("" if mi == 0 else " " + ("oh " + num(mi) if mi < 10 else num(mi)))
    t = re.sub(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", _time, t)
    if not it:
        t = re.sub(r"(?<=\w )(a\.m\.|p\.m\.|am|pm)(?=\W|$)",
                   lambda m: " ".join(m.group(1).replace(".", "").upper()), t, flags=re.I)
    # thousands separators: 1.250.000 (it) / 1,250,000 (en)
    sep = r"\." if it else ","
    t = re.sub(r"\b\d{1,3}(?:%s\d{3})+\b(?![.,]\d)" % sep, lambda m: re.sub(r"\D", "", m.group(0)), t)
    # currency and percent
    t = re.sub(r"[€]\s*(\d[\d.,]*)", r"\1 euro", t)
    t = re.sub(r"(\d[\d.,]*)\s*€", r"\1 euro", t)
    t = re.sub(r"\$\s*(\d[\d.,]*)", r"\1 " + ("dollari" if it else "dollars"), t)
    t = re.sub(r"(\d)\s*%", r"\1 " + ("percento" if it else "percent"), t)
    # decimals 3,5 (it) / 3.5 (en)
    dec = "," if it else r"\."
    word = " virgola " if it else " point "
    t = re.sub(r"\b(\d+)%s(\d+)\b" % dec, lambda m: num(m.group(1)) + word + (
        num(m.group(2)) if len(m.group(2)) <= 2 and not m.group(2).startswith("0") else _digits(m.group(2), lang)), t)
    # ordinals 1° / 2ª
    if it:
        t = re.sub(r"\b1[°ºª]", "primo", t)
    # plain integers (long digit strings such as phone numbers are read digit by digit)
    def _int(m):
        s = m.group(0)
        return _digits(s, lang) if len(s) > 9 or (len(s) > 1 and s[0] == "0") else num(s)
    t = re.sub(r"\d+", lambda m: " " + _int(m) + " ", t)
    # a few symbols
    t = t.replace("&", " e " if it else " and ").replace("+", " più " if it else " plus ")
    t = re.sub(r"\s*/\s*", " ", t)
    t = re.sub(r"\s*[=→⇒➜]\s*", ", ", t)
    t = re.sub(r"\s+([.,!?;:])", r"\1", t)
    return re.sub(r"\s+", " ", t).strip()


# English app names inside Italian sentences: respellings that make the Italian voice say them the
# English way.  Only names whose Italian reading came out wrong in the round-trip test belong here.
IT_RESPELL = {"Figma": "Fig-ma"}     # plain "Figma" came back as "film"/"figlia" in 3/6 takes, "Fig-ma" 1/6


def respell(t, lang):
    if lang != "it":
        return t
    for k, v in IT_RESPELL.items():
        t = re.sub(r"\b%s\b" % re.escape(k), v, t, flags=re.I)
    return t


# ----------------------------------------------------------------------------------------------
# sentence splitting
# ----------------------------------------------------------------------------------------------
def split_sentences(t, max_chars=220, first_words=6):
    parts = [p.strip() for p in re.split(r"(?<=[.!?…;])\s+", t) if p.strip()]
    out = []
    for p in parts:
        while len(p) > max_chars:                            # very long sentence: cut at a comma
            cut = p.rfind(", ", 0, max_chars)
            if cut < 40:
                cut = p.rfind(" ", 0, max_chars)
            if cut < 1:
                break
            out.append(p[:cut + 1].strip())
            p = p[cut + 1:].strip()
        if p:
            out.append(p)
    # the first piece is synthesized while nothing plays: keep it short so audio starts sooner
    if out and len(out[0].split()) > first_words:
        m = None
        words = 0
        for mm in re.finditer(r"[,:](?=\s)", out[0]):
            words = len(out[0][:mm.start()].split())
            if words >= 1:
                m = mm
                break
        if m is not None and len(out[0][m.end():].split()) >= 2:
            out[0:1] = [out[0][:m.end()].strip(), out[0][m.end():].strip()]
    return out


# ----------------------------------------------------------------------------------------------
# audio output
# ----------------------------------------------------------------------------------------------
class _Player:
    """Plays float32 mono chunks through sounddevice. The stream is opened on demand and closed after
    some idle seconds (an always-open stream would keep Windows from sleeping)."""
    BLOCK = 1024

    def __init__(self, sr, log, idle_close=12.0):
        self.sr, self.log, self.idle_close = sr, log, idle_close
        self.lock = threading.Lock()
        self.q = collections.deque()
        self.pos = 0
        self.stream = None
        self.last_active = 0.0
        self.on_first = None          # callback(gen) when the first sample of a generation is output
        self.gen_tag = None
        self.first_done = set()

    def ensure_open(self):
        try:
            if self.stream is not None and self.stream.active:
                return True
            import sounddevice as sd
            self._close()
            s = sd.OutputStream(samplerate=self.sr, channels=1, dtype="float32", blocksize=self.BLOCK,
                                latency="low", callback=self._cb)
            s.start()
            self.stream = s
            self.last_active = time.monotonic()
            return True
        except Exception as e:
            self.log("speaker: audio output unavailable", repr(e)[:160])
            self._close()
            return False

    def _cb(self, out, frames, t, status):
        fill = 0
        first = None
        with self.lock:
            while fill < frames and self.q:
                gen, a = self.q[0]
                if gen not in self.first_done:
                    self.first_done.add(gen); first = gen
                n = min(frames - fill, len(a) - self.pos)
                out[fill:fill + n, 0] = a[self.pos:self.pos + n]
                fill += n
                self.pos += n
                if self.pos >= len(a):
                    self.q.popleft(); self.pos = 0
            if fill:
                self.last_active = time.monotonic()
        if fill < frames:
            out[fill:, 0] = 0.0
        if first is not None and self.on_first:
            try:
                self.on_first(first)
            except Exception:
                pass

    def push(self, gen, a):
        with self.lock:
            self.q.append((gen, a))

    def clear(self):
        with self.lock:
            self.q.clear(); self.pos = 0

    def busy(self):
        with self.lock:
            return bool(self.q)

    def maybe_idle_close(self):
        if self.stream is not None and not self.busy() and time.monotonic() - self.last_active > self.idle_close:
            self._close()

    def _close(self):
        s, self.stream = self.stream, None
        if s is not None:
            try:
                s.stop(); s.close()
            except Exception:
                pass

    def close(self):
        self.clear(); self._close()


class _NullPlayer(_Player):
    """Silent sink for tests: consumes audio in real time on a thread, no device involved."""

    def __init__(self, sr, log):
        super().__init__(sr, log)
        self.played = []
        self._stop = False
        self._th = threading.Thread(target=self._run, daemon=True)
        self._th.start()

    def ensure_open(self):
        return True

    def _run(self):
        buf = np.zeros((self.BLOCK, 1), dtype=np.float32)
        while not self._stop:
            self._cb(buf, self.BLOCK, None, None)
            if np.any(buf):
                self.played.append(buf[:, 0].copy())
            time.sleep(self.BLOCK / self.sr)

    def maybe_idle_close(self):
        pass

    def close(self):
        self._stop = True; self.clear()


# ----------------------------------------------------------------------------------------------
# Speaker
# ----------------------------------------------------------------------------------------------
class _Aborted(Exception):
    pass


class _Abortable:
    """Wraps an onnxruntime session so stop()/say() can cut a synthesis short: a stale piece is refused
    before each model call and the call in progress is terminated through RunOptions."""

    def __init__(self, sess, owner):
        self._s, self._o = sess, owner

    def run(self, out, feeds, run_options=None):
        o = self._o
        g, ro = o._synth_gen, o._run_opts
        if g is not None and g != o._gen:
            raise _Aborted()
        try:
            return self._s.run(out, feeds, ro)
        except Exception:
            if g is not None and g != o._gen:
                raise _Aborted()
            raise

    def __getattr__(self, name):
        return getattr(self._s, name)


class Speaker:
    KEEP_WARM_S = 90.0      # a tiny silent synthesis after this much idle keeps the model paged in
    def __init__(self, cfg=None, log=print, sink=None):
        c = dict(DEFAULTS)
        c.update({k: v for k, v in (cfg or {}).items() if k in DEFAULTS and v is not None})
        self.cfg = c
        self.log = log
        self._sink = sink                  # "null" = silent test sink
        self.ready = False
        self.error = None
        self.speaking = False
        self.load_time = None
        self.last_first_audio = None       # seconds from say() to the first sample reaching the output
        self.last_synth = []               # (text, lang, synth_s, audio_s) of the last say()
        self._tts = None
        self._styles = {}
        self._player = None
        self._cv = threading.Condition()
        self._job = None
        self._gen = 0
        self._t_say = {}
        self._closed = False
        self._worker = None
        self._synth_gen = None
        self._run_opts = None
        self._last_synth_t = time.monotonic()

    # -- loading ---------------------------------------------------------------------------------
    def load(self):
        t0 = time.perf_counter()
        try:
            os.environ.setdefault("HF_HUB_OFFLINE", "1")
            import supertonic
            from supertonic.loader import load_model
            from supertonic.loader import load_voice_style_from_name
            th = max(1, int(self.cfg["tts_threads"]))
            self._tts = load_model(MODEL_DIR, not os.path.isdir(os.path.join(MODEL_DIR, "onnx")), th, 1, "supertonic-3")  # first start: download once from Hugging Face
            for attr in ("dp_ort", "text_enc_ort", "vector_est_ort", "vocoder_ort"):
                setattr(self._tts, attr, _Abortable(getattr(self._tts, attr), self))
            self._tts.sample_noisy_latent = self._noisy_latent    # seeded: same text -> same audio
            self._supported = self._tts.text_processor.supported_character_set
            for v in {self.cfg["voice_it"], self.cfg["voice_en"]}:
                self._styles[v] = load_voice_style_from_name(MODEL_DIR, v)
            self.sr = int(self._tts.sample_rate)
            # warm-up: short pieces in both languages plus one long piece, so ONNX Runtime has grown its
            # buffers before the first real reply
            for txt, lg in (("Ciao.", "it"), ("Hi.", "en"), ("Fatto, ho aperto il file che mi hai chiesto.", "it"),
                            ("Ho controllato tutte le cartelle del progetto sul desktop e ho trovato tre file "
                             "che non erano stati salvati, quindi li ho messi in una nuova cartella chiamata "
                             "archivio, cosi' non perdi niente.", "it")):
                self._synth(txt, lg)
            if self._sink == "null":
                self._player = _NullPlayer(self.sr, self.log)
            else:
                self._player = _Player(self.sr, self.log)
            self._player.on_first = self._on_first
            self._worker = threading.Thread(target=self._run, name="speaker", daemon=True)
            self._worker.start()
            self.ready = True
            self.load_time = time.perf_counter() - t0
            self.log("speaker ready (supertonic-3, voice %s/%s, %d threads, %.1fs)" % (
                self.cfg["voice_it"], self.cfg["voice_en"], th, self.load_time))
        except Exception as e:
            self.error = "%s: %s" % (type(e).__name__, str(e)[:200])
            self.ready = False
            try:
                self.log("speaker load failed", self.error)
            except Exception:
                pass

    # -- synthesis -------------------------------------------------------------------------------
    def _filter_chars(self, t):
        out = []
        for ch in t:
            if all(c in self._supported for c in unicodedata.normalize("NFKD", ch)):
                out.append(ch)
            else:
                out.append(" ")
        return re.sub(r"\s+", " ", "".join(out)).strip()

    NOISE_SEED = 4          # seeds 0-4 on 15 it/en sentences: round-trip WER .028/.008/.037/.059/.000

    def _noisy_latent(self, duration):
        """Same as supertonic's sampler but with a private, fixed-seed generator (reproducible speech,
        and the app's global numpy random state is left alone)."""
        from supertonic.core import get_latent_mask
        m = self._tts
        rng = np.random.default_rng(self.NOISE_SEED)
        wav_lengths = (duration * m.sample_rate).astype(np.int64)
        chunk = m.base_chunk_size * m.chunk_compress_factor
        latent_len = int((duration.max() * m.sample_rate + chunk - 1) / chunk)
        x = rng.standard_normal((len(duration), m.ldim * m.chunk_compress_factor, latent_len)).astype(np.float32)
        mask = get_latent_mask(wav_lengths, m.base_chunk_size, m.chunk_compress_factor)
        return x * mask, mask

    def _synth(self, text, lang, gen=None):
        """Synthesize one piece. With gen set, a stop()/say() that makes gen stale aborts it (_Aborted)."""
        if self.cfg.get("tts_engine") == "elevenlabs":
            a = self._synth_eleven(text, gen)
            if a is not None:
                return a                        # if ElevenLabs fails, the voice on the PC speaks instead
        voice = self.cfg["voice_en"] if lang == "en" else self.cfg["voice_it"]
        style = self._styles.get(voice)
        if style is None:                       # voice picked in the Skyglow app: load it the first time
            from supertonic.loader import load_voice_style_from_name
            style = self._styles[voice] = load_voice_style_from_name(MODEL_DIR, voice)
        t = self._filter_chars(text)
        if not re.search(r"\w", t):
            return np.zeros(0, dtype=np.float32)
        import onnxruntime as ort
        with self._cv:
            if gen is not None and gen != self._gen:
                raise _Aborted()
            self._synth_gen = gen
            self._run_opts = ort.RunOptions()
        try:
            wav, dur = self._tts([t], style, int(self.cfg["tts_steps"]), float(self.cfg["voice_speed"]), lang)
        finally:
            with self._cv:
                self._synth_gen = None
                self._run_opts = None
        self._last_synth_t = time.monotonic()
        a = np.asarray(wav, dtype=np.float32).reshape(-1)[:int(float(np.asarray(dur).reshape(-1)[0]) * self.sr)]
        return self._shape(a)

    def _synth_eleven(self, text, gen=None):
        """One piece through ElevenLabs (the user's own key, typed by him in the Skyglow app). None if not possible."""
        try:
            key = eleven_key()
            vid = self.cfg.get("eleven_voice")
            t = str(text or "").strip()
            if not key or not vid or not re.search(r"\w", t):
                return None
            import json as _json, urllib.request
            body = _json.dumps({"text": t, "model_id": self.cfg.get("eleven_model") or "eleven_flash_v2_5"}).encode()
            req = urllib.request.Request(
                "https://api.elevenlabs.io/v1/text-to-speech/%s?output_format=pcm_24000" % vid, data=body,
                headers={"xi-api-key": key, "Content-Type": "application/json", "Accept": "audio/pcm"})
            with urllib.request.urlopen(req, timeout=15) as r:
                pcm = r.read()
            with self._cv:
                if gen is not None and gen != self._gen:
                    raise _Aborted()
            a = np.frombuffer(pcm[:len(pcm) // 2 * 2], dtype="<i2").astype(np.float32) / 32768.0
            if a.size == 0:
                return None
            if self.sr != 24000:
                n = int(len(a) * self.sr / 24000)
                a = np.interp(np.linspace(0, len(a) - 1, n), np.arange(len(a)), a).astype(np.float32)
            self._last_synth_t = time.monotonic()
            return self._shape(a)
        except _Aborted:
            raise
        except Exception as e:
            self.log("elevenlabs failed, PC voice instead:", type(e).__name__, str(e)[:120])
            return None

    def _shape(self, a):
        """Trim the model's leading/trailing silence, level the loudness, apply volume and short fades."""
        if a.size == 0:
            return a
        sr = self.sr
        win = int(0.01 * sr)
        n = len(a) // win
        if n < 3:
            return a * 0
        rms = np.sqrt(np.mean(a[:n * win].reshape(n, win) ** 2, axis=1) + 1e-12)
        thr = max(rms.max() * 0.04, 1e-3)
        on = np.nonzero(rms > thr)[0]
        if on.size == 0:
            return np.zeros(0, dtype=np.float32)
        s = max(0, (on[0] - 2) * win)
        e = min(len(a), (on[-1] + 8) * win)
        a = a[s:e].astype(np.float32)
        voiced = rms[on[0]:on[-1] + 1]
        level = float(np.sqrt(np.mean(voiced[voiced > thr] ** 2)))
        gain = 0.12 / max(level, 1e-4)                    # ~ -18 dBFS speech level
        peak = float(np.abs(a).max()) or 1.0
        gain = min(gain, 0.97 / peak)
        a = a * (gain * float(self.cfg["voice_volume"]))
        f = min(int(0.006 * sr), len(a) // 4)
        if f > 0:
            ramp = np.linspace(0.0, 1.0, f, dtype=np.float32)
            a[:f] *= ramp; a[-f:] *= ramp[::-1]
        return a

    # -- public API ------------------------------------------------------------------------------
    @staticmethod
    def prepare(text, lang=None):
        """(language, list of sentence pieces) exactly as say() would speak them."""
        raw = str(text or "")
        lg = lang if lang in ("it", "en", "es", "fr", "de", "pt") else detect_lang(clean(raw))
        if lg in ("it", "en"):
            t = respell(normalize_numbers(clean(raw, lg), lg), lg)
        else:                       # Spanish/French/German/Portuguese: the model reads numbers itself
            t = clean(raw, lg)
        return lg, split_sentences(t)

    def _abort_current(self):
        """Called with _cv held after _gen changed: cut the model call that is running, if any."""
        ro = self._run_opts
        if ro is not None and self._synth_gen is not None:
            try:
                ro.terminate = True
            except Exception:
                pass

    def say(self, text, lang=None):
        try:
            if not self.ready or self._closed:
                return
            t0 = time.perf_counter()
            lg, parts = self.prepare(text, lang)
            with self._cv:
                self._gen += 1
                g = self._gen
                self._abort_current()
                self._player.clear()
                self._t_say = {g: t0}
                self.last_first_audio = None
                self.last_synth = []
                if not parts:
                    self._job = None
                    self.speaking = False
                    return
                self._job = (g, lg, parts)
                self.speaking = True
                self._cv.notify_all()
        except Exception as e:
            self.log("speaker: say failed", repr(e)[:160])

    def stop(self):
        try:
            with self._cv:
                self._gen += 1
                self._job = None
                self._abort_current()
                if self._player is not None:
                    self._player.clear()
                self.speaking = False
                self._cv.notify_all()
        except Exception:
            self.speaking = False

    def close(self):
        self.stop()
        self._closed = True
        with self._cv:
            self._cv.notify_all()
        try:
            if self._player is not None:
                self._player.close()
        except Exception:
            pass

    # -- worker ----------------------------------------------------------------------------------
    def _on_first(self, gen):
        t0 = self._t_say.get(gen)
        if t0 is not None and gen == self._gen:
            self.last_first_audio = time.perf_counter() - t0

    def _run(self):
        while not self._closed:
            job = None
            with self._cv:
                if self._job is None and not self._closed:
                    self._cv.wait(timeout=1.0)
                if self._closed:
                    return
                job, self._job = self._job, None
            if job is None:
                self._idle_tick()
                continue
            g = job[0]
            try:
                self._speak(*job)
            except _Aborted:
                pass
            except Exception as e:
                self.log("speaker: synthesis failed", repr(e)[:160])
            with self._cv:
                if g == self._gen:
                    self.speaking = False

    def _idle_tick(self):
        try:
            if self._player is not None:
                self._player.maybe_idle_close()
            if time.monotonic() - self._last_synth_t > self.KEEP_WARM_S and not self.speaking:
                self._synth("Ok.", "it", gen=self._gen)        # never played; aborted by any say()/stop()
        except _Aborted:
            pass
        except Exception:
            self._last_synth_t = time.monotonic()

    def _speak(self, g, lg, parts):
        opener = threading.Thread(target=self._player.ensure_open, daemon=True)
        opener.start()
        gap = np.zeros(int(0.12 * self.sr), dtype=np.float32)
        for i, p in enumerate(parts):
            if g != self._gen:
                return
            t = time.perf_counter()
            a = self._synth(p, lg, gen=g)
            st = time.perf_counter() - t
            if i == 0:
                opener.join(timeout=2.0)
            with self._cv:
                if g != self._gen:
                    return
                self.last_synth.append((p, lg, st, len(a) / self.sr))
                if a.size:
                    self._player.push(g, a)
                    if i < len(parts) - 1:
                        pause = gap if p.endswith(",") or p.endswith(":") else np.concatenate([gap, gap])
                        self._player.push(g, pause)
        # wait for playback to drain (speaking is cleared by _run unless something newer took over)
        while g == self._gen and self._player.busy() and not self._closed:
            time.sleep(0.02)
