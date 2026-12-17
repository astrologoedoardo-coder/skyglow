"""Download the two voice models during setup, so Skyglow works as soon as the installer ends.
Speech-to-text: Parakeet v3 (int8, about 670 MB, Hugging Face cache). Voice: Supertonic 3 (about 380 MB, models/tts).
Run by install.ps1. Safe to run again: files already on the PC are skipped."""
import os
import sys

os.environ["HF_HUB_OFFLINE"] = "0"
ROOT = os.path.dirname(os.path.abspath(__file__))
TTS_DIR = os.path.join(ROOT, "models", "tts", "supertonic-3")


def stt():
    import onnx_asr
    onnx_asr.load_model("nemo-parakeet-tdt-0.6b-v3", quantization="int8")


def tts():
    if os.path.isdir(os.path.join(TTS_DIR, "onnx")):
        return
    os.makedirs(os.path.dirname(TTS_DIR), exist_ok=True)
    from supertonic.loader import load_model
    load_model(TTS_DIR, True, 1, 1, "supertonic-3")


if __name__ == "__main__":
    for name, fn in (("speech-to-text", stt), ("voice", tts)):
        for attempt in range(3):
            try:
                fn()
                print("ok", name, flush=True)
                break
            except Exception as e:
                print("retry", name, attempt + 1, repr(e)[:300], flush=True)
        else:
            print("FAILED", name, flush=True)
            sys.exit(1)
