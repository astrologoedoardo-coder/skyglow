"""Skyglow (ex Skyglow) - press a key, speak, and the PC does it. Runs on your Claude plan.

  pythonw app.py                 normal use: the brain + the Skyglow face (bar, ciclope, app window)
  python  app.py --text "..."    run one command typed as text (add --dry to only show what it would do)

Key: tap = start listening, tap again = stop and do it.  Hold = walkie-talkie (stops when you let go).
While it works: tap = close the bar (it keeps working on the cursor), hold and talk = correct it.
"""
import argparse, ctypes, os, subprocess, sys, threading, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vc import config, actions, memory, i18n
from vc.core import Core


def _voice_models_cached():
    """True once both voice models are on this PC. Only then Hugging Face may stay offline;
    on a fresh install the models must be downloaded first."""
    hub = os.path.join(os.environ.get("HF_HOME") or os.path.join(os.path.expanduser("~"), ".cache", "huggingface"), "hub")
    stt_ok = os.path.isdir(os.path.join(hub, "models--istupakov--parakeet-tdt-0.6b-v3-onnx", "snapshots"))
    tts_ok = os.path.isdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), "models", "tts", "supertonic-3", "onnx"))
    return stt_ok and tts_ok


os.environ["HF_HUB_OFFLINE"] = "1" if _voice_models_cached() else "0"


def _allow_downloads():
    os.environ["HF_HUB_OFFLINE"] = "0"
    try:
        import huggingface_hub.constants as hc
        hc.HF_HUB_OFFLINE = False
    except Exception:
        pass


HOT_ALIASES = {
    "right ctrl": {"ctrl (destra)", "ctrl destro", "ctrl (right)", "rctrl"},
    "right alt": {"alt (destra)", "alt gr", "altgr", "alt (right)"},
    "right shift": {"maiusc (destra)", "shift (destra)", "maiusc destro", "shift (right)"},
}
PRETTY = {"right ctrl": "Ctrl destro", "right alt": "Alt destro", "right shift": "Shift destro",
          "left ctrl": "Ctrl sinistro", "space": "Spazio", "caps lock": "Bloc Maiusc"}
ESC_NAMES = {"esc", "escape"}
TAP_MAX = 0.45        # shorter than this = a tap (toggle); longer = walkie-talkie


class VoiceApp:
    def __init__(self, cfg):
        from vc.bridge import BridgeIndicator, Server
        from vc.voice import Recorder
        self.cfg = cfg
        self.ui = BridgeIndicator()
        self.core = Core(cfg, self.ui, on_quit=self.quit)
        self.core.confirm_fn = self.confirm
        self.rec = Recorder(device=cfg.get("mic_device") or None)
        self.stt = None
        self.set_hotkey(cfg["hotkey"], save=False)
        self.down = False
        self.t_down = 0.0
        self.cancelled = False
        self.listening = False         # toggle mode: recording until the key is tapped again
        self.handsfree = False         # "always listening": one tap on, one tap off (setting listen_mode = always)
        self.hf_quiet_until = 0.0
        self.stt_lock = threading.Lock()
        self.down_mode = None          # what this key press started: "listen" | "stop" | "busy"
        self.busy = threading.Lock()
        self.snap_box = {}
        self.last_esc = 0.0
        self.confirm_evt = None
        self.confirm_ans = False
        self.ready = False
        self.face = None
        self.server = Server(self)

    def set_hotkey(self, name, save=True):
        name = (name or "right ctrl").lower()
        self.hot = name
        extra = set(self.cfg.get("hotkey_names", [])) if name == self.cfg.get("hotkey") else set()
        self.hot_names = {name} | HOT_ALIASES.get(name, set()) | extra
        if save:
            config.set_value(self.cfg, "hotkey", name)

    # ---------- startup ----------
    def boot(self):
        t0 = time.time()
        # no text while starting: the bar shows the ciclope asleep ("<name> si sveglia...") until ready
        self.ui._phase = "idle"
        self.ui.job = None
        errors = []

        def load_stt():
            try:
                from vc.voice import STT
                for attempt in range(3):
                    try:
                        self.stt = STT(self.cfg["stt_threads"])
                        break
                    except Exception as e:
                        config.log("stt load failed (try %d)" % (attempt + 1), repr(e)[:400])
                        if attempt == 2:
                            raise
                        _allow_downloads()        # a half-downloaded model: fetch it again
                        time.sleep(3)
                try:
                    from vc import learn
                    learn.set_stt(self.stt)        # learning reuses the same speech model (no second copy in RAM)
                except Exception as e:
                    config.log("learn stt link failed", repr(e)[:120])
            except Exception as e:
                errors.append("voce: %s" % e)

        def load_brain():
            try:
                self.core._brain_n.start()
                if self.cfg.get("speed") == "turbo":
                    self.core.prepare_turbo()
            except Exception as e:
                errors.append(str(e))

        def open_mic():
            try:
                self.rec.open()
            except Exception as e:
                errors.append("microfono: %s" % e)

        def load_voice():
            try:
                from vc.speak import Speaker
                sp = Speaker(self.cfg, config.log)
                sp.load()
                if sp.ready:
                    self.core.speaker = sp
                else:
                    config.log("spoken replies off:", sp.error)
            except Exception as e:
                config.log("spoken replies unavailable:", repr(e)[:160])

        def load_projects():
            try:
                found = actions.find_projects()
                found.update(self.cfg.get("projects") or {})       # settings written by hand win
                self.cfg["projects"] = found
                config.log("projects:", ", ".join(found) or "none")
            except Exception as e:
                config.log("projects failed", e)

        threading.Thread(target=load_voice, daemon=True).start()   # not waited for: usable without it
        ts = [threading.Thread(target=f, daemon=True)
              for f in (load_stt, load_brain, actions.load_apps, open_mic, load_projects)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        import keyboard
        keyboard.hook(self.on_key)
        self.ready = True
        config.log("ready in %.1fs, recipes=%d" % (time.time() - t0, memory.count()), errors or "")
        self.ui.hub.send({"type": "settings", "settings": self.server.settings()})
        if errors:
            self.ui.post("error", "Problema all'avvio: " + errors[0][:90], 8000)
        elif not self.ui.hub.connected:
            self.ui.post("info", "Pronto. Premi %s e parla." % self.pretty_key(), 3000)   # only if the bar never came up
        self.ui._phase = "idle"
        self.ui.job = None

    def start_face(self):
        if os.environ.get("SKYGLOW_NO_FACE") == "1":
            return
        here = os.path.dirname(os.path.abspath(__file__))
        exe = os.path.join(here, ".venv", "Scripts", "pythonw.exe")
        if not os.path.exists(exe):
            exe = sys.executable
        try:
            self.ui.face_grace = time.time() + 40      # the bar window is coming: never show the old pill meanwhile
            self.face = subprocess.Popen([exe, os.path.join(here, "skyglow_ui", "face.py")], cwd=here)
            config.log("face started pid", self.face.pid)
        except Exception as e:
            config.log("face failed to start", e)

    def pretty_key(self):
        return PRETTY.get(self.hot, self.hot.upper() if len(self.hot) <= 3 else self.hot.capitalize())

    # ---------- keyboard ----------
    def quiet(self):
        """Close the answer panel and stop talking."""
        try:
            if getattr(self.ui, "showing", False) or getattr(self.ui, "sticky", False):
                self.ui.hide()
        except Exception:
            pass
        sp = self.core.speaker
        if sp is not None:
            try:
                sp.stop()
            except Exception:
                pass

    def on_key(self, e):
        from vc import keys
        name = (e.name or "").lower()
        is_down = e.event_type == "down"
        is_hot = name in self.hot_names
        if not is_hot and keys.injecting():     # keys Skyglow itself is pressing (games, shortcuts): not for us
            return
        is_esc = name in ESC_NAMES or e.scan_code == 1
        if self.confirm_evt is not None and (is_hot or is_esc):
            if is_down:
                self.confirm_ans = is_hot
                self.confirm_evt.set()
            return
        if is_esc and is_down:
            now = time.time()
            if now - self.last_esc < 1.0 and self.handsfree:
                self.handsfree_stop()           # Esc twice also switches "always listening" off
            if self.listening:                  # Esc while listening: forget what was said
                self.listening = False
                self.rec.stop()
                self.ui.hide()
                return
            self.quiet()
            if now - self.last_esc < 1.0:       # Esc twice: stop everything and wipe the drawings
                self.core.interrupted, self.core.resume = False, None
                self.core.cancel.set()
                self.core.clear_draw()
                self.ui.stopped()
            self.last_esc = now
            return
        if is_hot and self.cfg.get("listen_mode") == "always":
            if is_down and not self.down:       # always-listening mode: the key only switches it on and off
                self.down, self.t_down, self.cancelled = True, time.time(), False
            elif not is_down and self.down:
                self.down = False
                if not self.cancelled:
                    threading.Thread(target=self.handsfree_toggle, daemon=True).start()
            return
        if is_hot:
            if is_down and not self.down:
                self.down, self.t_down, self.cancelled = True, time.time(), False
                if self.listening:
                    self.down_mode = "stop"                 # second tap: stop listening on release
                elif self.busy.locked():
                    self.down_mode = "busy"                 # tap = close the bar, hold = correct it
                    threading.Thread(target=self.busy_hold_watch, daemon=True).start()
                else:
                    self.down_mode = "listen"
                    threading.Thread(target=self.begin, daemon=True).start()
            elif not is_down and self.down:
                self.down = False
                held = time.time() - self.t_down
                threading.Thread(target=self.release, args=(held,), daemon=True).start()
        elif is_down and self.down:
            self.cancelled = True       # the key is being used for a normal shortcut

    def busy_hold_watch(self):
        time.sleep(TAP_MAX)
        if self.down and self.down_mode == "busy" and not self.cancelled:
            self.down_mode = "listen"                       # held while it works: correct it
            self.begin()

    def release(self, held):
        mode = self.down_mode
        self.down_mode = None
        if self.cancelled:
            if mode == "listen":
                self.listening = False
                self.rec.stop()
                self.ui.hide()
            return
        if mode == "stop":
            self.listening = False
            self.end()
        elif mode == "busy":
            self.ui.hub.send({"type": "collapse", "toggle": True})   # tap while working: bar <-> cursor
        elif mode == "listen":
            if held < TAP_MAX:
                self.listening = True                   # tap: keep listening until the next tap
            else:
                self.listening = False                  # walkie-talkie: done when the key is let go
                self.end()

    # ---------- always listening ----------
    def handsfree_toggle(self):
        if self.handsfree:
            self.handsfree_stop()
        elif self.ready:
            self.handsfree = True
            self.ui.post("info", "Ti ascolto sempre. Ripremi il tasto per smettere.", 2500)
            threading.Thread(target=self.handsfree_loop, daemon=True).start()

    def handsfree_stop(self):
        if self.handsfree:
            self.handsfree = False
            self.ui.post("info", "Smetto di ascoltare.", 1500)

    def handsfree_loop(self):
        """Listen all the time: every sentence (ended by ~0.9 s of silence) is a command. Audio stays in memory.
        While Skyglow is talking it does not listen, so it never hears itself."""
        noise = 0.002
        while self.handsfree:
            try:
                self.rec.start()
            except Exception as e:
                config.log("mic error", e)
                self.ui.post("error", "Non riesco a usare il microfono.", 3000)
                self.handsfree = False
                return
            speech, t0, t_speech, last_voice = False, time.time(), 0.0, 0.0
            while self.handsfree:
                time.sleep(0.05)
                now = time.time()
                sp = self.core.speaker
                if sp is not None and getattr(sp, "speaking", False):
                    self.hf_quiet_until = now + 0.7
                if now < self.hf_quiet_until:         # it is talking (or just stopped): drop what was heard
                    if not speech:
                        self.rec.stop(); self.rec.start(); t0 = now
                    continue
                lvl = self.rec.level()
                # the threshold follows the room's noise, so quiet headset mics work too;
                # once you are talking, softer sounds still count (pauses between words don't end the sentence)
                thr = max(0.004, noise * 3.0)
                if lvl > (thr * 0.5 if speech else thr):
                    if not speech:
                        speech, t_speech = True, now
                        self.ui.post("listen", "Ti ascolto...")
                    last_voice = now
                elif not speech:
                    noise = 0.95 * noise + 0.05 * lvl      # learns the room's background noise
                if speech and (now - last_voice > 1.0 or now - t_speech > 30):
                    break
                if not speech and now - t0 > 8:          # nothing said: keep only a fresh, short buffer
                    self.rec.stop(); self.rec.start(); t0 = now
            audio = self.rec.stop()
            if self.handsfree and speech and last_voice - t_speech > 0.3:
                threading.Thread(target=self.handsfree_run, args=(audio,), daemon=True).start()

    def handsfree_run(self, audio):
        try:
            with self.stt_lock:
                text = self.stt.transcribe(audio) if self.stt else ""
            config.log("heard (always on): %s" % text)
        except Exception as e:
            config.log("stt error", repr(e))
            text = ""
        if not text:
            if not self.busy.locked():
                self.ui.hide()
            return
        self.run_text(text)

    def interrupt(self):
        """You talk (or type) while a job runs: pause it; what you say next is added to that job."""
        if self.busy.locked():
            self.core.interrupted = True
            self.core.cancel.set()
            self.ui.stopped()           # the old item in History closes here, before the new one starts

    def begin(self):
        if not self.ready:
            return
        self.interrupt()
        sp = self.core.speaker
        if sp is not None:
            try:
                sp.stop()               # it never talks over you
            except Exception:
                pass
        try:
            self.rec.start()
        except Exception as e:
            config.log("mic error", e)
            self.ui.post("error", "Non riesco a usare il microfono.", 3000)
            return
        self.snap_box = box = {}
        threading.Thread(target=lambda: box.update(snap=self.core.snapshot()), daemon=True).start()
        self.ui.post("listen", "Ti ascolto...")

    def end(self):
        audio = self.rec.stop()
        if not self.ready or len(audio) < 16000 * 0.3:
            config.log("too short or not ready: %.2fs" % (len(audio) / 16000))
            self.ui.hide()
            return
        shot_box = {}                               # look at the screen as it is when you stop talking
        threading.Thread(target=lambda: shot_box.update(shot=self.core.look()), daemon=True).start()
        try:
            t0 = time.time()
            text = self.stt.transcribe(audio) if self.stt else ""
            config.log("heard (%.0f ms, %.1fs audio): %s" % ((time.time() - t0) * 1000, len(audio) / 16000, text))
        except Exception as e:
            config.log("stt error", repr(e))
            text = ""
        if not text:
            peak = float(abs(audio).max()) if len(audio) else 0.0
            config.log("nothing heard: stt=%s peak=%.4f" % (self.stt is not None, peak))
            if self.stt is None:
                self.ui.post("error", "La voce non è pronta: il modello non si è scaricato. Controlla internet e riavvia Skyglow.", 6000)
            elif peak < 0.002:
                self.ui.post("error", "Il microfono non manda suono. In Windows: Impostazioni > Sistema > Audio > Input, scegli il microfono giusto.", 7000)
            else:
                self.ui.post("info", "Non ho sentito niente.", 1500)
            return
        self.run_text(text, self.snap_box, shot_box)

    def run_text(self, text, snap_box=None, shot_box=None):
        """Run a command, spoken or typed in the app."""
        self.interrupt()                            # typed while it works: also added to the job
        self.ui._phase = "listening"
        self.ui.post("think", text)
        if not self.busy.acquire(timeout=10):       # the previous job is being stopped
            self.ui.post("info", "Sto ancora finendo la cosa di prima, riprova tra un attimo.", 2500)
            return
        try:
            if snap_box is None:
                snap_box = {}
                threading.Thread(target=lambda: snap_box.update(snap=self.core.snapshot()), daemon=True).start()
            if shot_box is None:
                shot_box = {}
                threading.Thread(target=lambda: shot_box.update(shot=self.core.look()), daemon=True).start()

            def wait_for(b, k, tries):              # only fetched when Claude or a recipe is involved
                for _ in range(tries):
                    if k in b:
                        break
                    time.sleep(0.05)
                return b.get(k)
            self.core.handle(text, lambda: wait_for(snap_box, "snap", 14), lambda: wait_for(shot_box, "shot", 30))
            if self.ui.job is not None:             # ended without a done/error: close the history item
                self.ui._finish("done", self.ui.text or i18n.tr("Fatto"))
        except Exception as e:
            config.log("error", repr(e))
            self.ui.post("error", "Errore: %s" % str(e)[:90], 4000)
        finally:
            self.busy.release()

    # ---------- confirmations ----------
    def confirm(self, question):
        self.confirm_evt = threading.Event()
        self.confirm_ans = False
        self.ui.post("confirm", question)
        evt = self.confirm_evt
        got = evt.wait(30)
        time.sleep(0.25)              # let the key be released before listening for it again
        self.confirm_evt = None
        return bool(got and self.confirm_ans)

    def quit(self):
        try:
            self.ui.hub.send({"type": "quit"})
        except Exception:
            pass
        self.rec.close()
        self.core.stop_brains()
        if self.face is not None:
            try:
                self.face.terminate()
            except Exception:
                pass
        self.server.stop()
        self.ui.quit()

    def run(self):
        self.server.start()
        self.start_face()
        threading.Thread(target=self.boot, daemon=True).start()
        self.ui.run()


def single_instance():
    ctypes.windll.kernel32.CreateMutexW(None, False, "SkyglowSingleInstance")
    return ctypes.windll.kernel32.GetLastError() != 183


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--text", action="append", help="run this command as if it was spoken (repeatable)")
    ap.add_argument("--dry", action="store_true", help="do not act, only show what would happen")
    ap.add_argument("--yes", action="store_true", help="answer yes to confirmations (text mode)")
    args = ap.parse_args()
    cfg = config.load()
    i18n.set_lang(cfg.get("lang", "it"))
    if args.text:
        actions.DRY = args.dry
        actions.load_apps()
        found = actions.find_projects()
        found.update(cfg.get("projects") or {})
        cfg["projects"] = found
        core = Core(cfg)
        core.confirm_fn = lambda q: (config.log("CONFIRM?", q) or args.yes)
        for t in args.text:
            config.log(">>>", t)
            config.log("=>", core.handle(t))
        core.stop_brains()
        return
    if not single_instance():
        # Skyglow is already on: clicking the icon again just brings its window up
        try:
            import urllib.request
            urllib.request.urlopen(urllib.request.Request(
                "http://127.0.0.1:47811/api/show", data=b"{}", method="POST", headers={"X-Skyglow": "1"}), timeout=3)
        except Exception:
            pass
        return
    if os.environ.get("VOCE_DRY") == "1":
        actions.DRY = True            # test mode: hears and plans, but touches nothing
    with open(os.path.join(config.DATA, "pid"), "w") as f:
        f.write(str(os.getpid()))
    VoiceApp(cfg).run()


if __name__ == "__main__":
    main()
