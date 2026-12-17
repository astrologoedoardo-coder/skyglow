"""Microphone recording and local speech-to-text (Parakeet v3, Italian + English).

The microphone stream stays open while the app runs (opening it on every key press costs ~0.6 s and
would cut the first word). Audio only lives in memory: a quarter of a second is kept as pre-roll and
everything else is thrown away unless the talk key is held."""
import collections, threading
import numpy as np

RATE = 16000
BLOCK = 800          # 50 ms


class Recorder:
    def __init__(self, preroll=0.25, device=None):
        self.device = device or None          # name of the chosen microphone; None = Windows default
        self._lock = threading.Lock()
        self._preroll = preroll
        self.sr = RATE                        # rate the microphone really records at (resampled to 16 kHz in stop())
        self._ring = collections.deque(maxlen=int(preroll * RATE / BLOCK) + 1)
        self._chunks = None
        self._stream = None

    def _wasapi_device(self):
        """The same microphone on WASAPI (modern Windows audio). MME names are cut at 31 letters, so match the start."""
        import sounddevice as sd
        try:
            api = next(i for i, h in enumerate(sd.query_hostapis()) if "WASAPI" in h["name"])
        except StopIteration:
            return None
        if not self.device or self._index() is None:
            i = sd.query_hostapis(api).get("default_input_device", -1)
            return i if i is not None and i >= 0 else None
        want = self.device.strip().lower()
        for i, d in enumerate(sd.query_devices()):
            if d["hostapi"] == api and d["max_input_channels"] > 0 and d["name"].strip().lower().startswith(want):
                return i
        return None

    def open(self):
        """Records at the microphone's own rate and converts to 16 kHz here. Letting Windows (MME) convert
        48 kHz headsets down to 16 kHz smears the consonants, and the speech model then writes nonsense."""
        import sounddevice as sd
        if self._stream is not None:
            try:
                self._stream.close()
            except Exception:
                pass
            self._stream = None
        tries = []
        w = self._wasapi_device()
        if w is not None:
            tries.append((w, sd.WasapiSettings(auto_convert=True)))
        tries.append((self._index(), None))
        last = None
        for dev, extra in tries:
            for rate in self._rates(dev):
                try:
                    blk = max(1, int(rate * BLOCK / RATE))
                    s = sd.InputStream(device=dev, samplerate=rate, channels=1, dtype="float32", blocksize=blk,
                                       callback=self._cb, extra_settings=extra)
                    s.start()
                except Exception as e:
                    last = e
                    continue
                with self._lock:
                    self.sr = int(rate)
                    self._ring = collections.deque(maxlen=int(self._preroll * RATE / BLOCK) + 1)
                    self._chunks = [] if self._chunks is not None else None
                self._stream = s
                try:
                    d = sd.query_devices(dev) if dev is not None else sd.query_devices(kind="input")
                    from . import config
                    config.log("microphone: %s | %s | %d Hz" % (d.get("name"), sd.query_hostapis(d["hostapi"])["name"], rate))
                except Exception:
                    pass
                return
        raise last or RuntimeError("no microphone")

    @staticmethod
    def _rates(dev):
        import sounddevice as sd
        try:
            d = sd.query_devices(dev) if dev is not None else sd.query_devices(kind="input")
            native = int(d["default_samplerate"])
        except Exception:
            native = 48000
        return [r for r in (native, 48000, 44100, RATE) if r] if native != RATE else [RATE]

    @staticmethod
    def _to16k(x, sr):
        """Good-quality conversion to 16 kHz (FFT, no extra package needed)."""
        if sr == RATE or len(x) == 0:
            return x.astype(np.float32)
        pad = min(len(x), int(sr * 0.05))
        y = np.concatenate([x[:pad][::-1], x, x[-pad:][::-1]]).astype(np.float64)
        n_out = int(round(len(y) * RATE / sr))
        spec = np.fft.rfft(y)[: n_out // 2 + 1]
        out = np.fft.irfft(spec, n_out) * (n_out / len(y))
        p = int(round(pad * RATE / sr))
        return out[p: p + int(round(len(x) * RATE / sr))].astype(np.float32)

    @staticmethod
    def devices():
        """Microphones Windows offers (one entry per name, from the same audio system as the default one)."""
        import sounddevice as sd
        try:
            api = sd.query_devices(kind="input")["hostapi"]
            default = sd.query_devices(kind="input")["name"]
        except Exception:
            api, default = 0, ""
        out, seen = [], set()
        for d in sd.query_devices():
            n = d["name"].strip()
            if d["max_input_channels"] > 0 and d["hostapi"] == api and n not in seen and "mapper" not in n.lower():
                seen.add(n)
                out.append({"name": n, "default": n == default})
        return out

    def _index(self):
        if not self.device:
            return None
        import sounddevice as sd
        try:
            api = sd.query_devices(kind="input")["hostapi"]
            devs = list(enumerate(sd.query_devices()))
            for same_api in (True, False):
                for i, d in devs:
                    if d["max_input_channels"] > 0 and d["name"].strip() == self.device and (d["hostapi"] == api or not same_api):
                        return i
        except Exception:
            pass
        return None                            # gone (unplugged): fall back to the Windows default

    def set_device(self, name):
        self.device = name or None
        if self._stream is not None:
            self.open()

    def _cb(self, indata, frames, t, status):
        b = indata[:, 0].copy()
        with self._lock:
            if self._chunks is not None:
                self._chunks.append(b)
            else:
                self._ring.append(b)

    def start(self):
        if self._stream is None or not self._stream.active:
            self.open()
        with self._lock:
            self._chunks = list(self._ring)
            self._ring.clear()

    def level(self, blocks=2):
        """Loudness (RMS) of the last few blocks being recorded: used to hear when you start and stop talking."""
        with self._lock:
            ch = self._chunks[-blocks:] if self._chunks else []
        if not ch:
            return 0.0
        a = np.concatenate(ch)
        return float(np.sqrt(np.mean(a * a)))

    def stop(self):
        with self._lock:
            ch, self._chunks = self._chunks, None
            sr = self.sr
        if not ch:
            return np.zeros(0, dtype=np.float32)
        return self._to16k(np.concatenate(ch), sr)

    def close(self):
        if self._stream is not None:
            try:
                self._stream.stop(); self._stream.close()
            except Exception:
                pass
            self._stream = None


class STT:
    def __init__(self, threads=4):
        import onnxruntime as ort
        import onnx_asr
        so = ort.SessionOptions()
        so.intra_op_num_threads = threads
        self.m = onnx_asr.load_model("nemo-parakeet-tdt-0.6b-v3", quantization="int8", sess_options=so)
        self.masked = self._latin_only()
        self.m.recognize(np.zeros(RATE, dtype=np.float32), sample_rate=RATE)  # warm-up

    def _latin_only(self):
        """The model knows 25 languages and on short commands it sometimes writes Italian in Cyrillic.
        Users speak Latin-script languages to it, so every non-Latin token is switched off."""
        import unicodedata
        asr = getattr(self.m, "asr", None)
        if asr is None or not hasattr(asr, "_vocab") or not hasattr(asr, "_decode"):
            return 0
        mask = np.zeros(len(asr._vocab), dtype=np.float32)
        for i, tok in asr._vocab.items():
            if any(ch.isalpha() and not unicodedata.name(ch, "X").startswith("LATIN") for ch in tok):
                mask[i] = -1e9
        original = asr._decode

        def decode(prev_tokens, prev_state, encoder_out):
            logits, step, state = original(prev_tokens, prev_state, encoder_out)
            return logits + mask[: logits.shape[-1]], step, state
        asr._decode = decode
        return int((mask < 0).sum())

    def transcribe(self, audio):
        if len(audio) < RATE * 0.3:
            return ""
        audio = audio.astype(np.float32)
        peak = float(np.abs(audio).max())
        if peak < 0.002:                            # silence
            return ""
        if peak < 0.5:                              # quiet microphones (many headsets): turn it up, like Discord does
            audio = audio - float(audio.mean())
            audio = audio * min(0.7 / max(float(np.abs(audio).max()), 1e-6), 40.0)
        text = self.m.recognize(audio, sample_rate=RATE)
        return (text or "").strip()
