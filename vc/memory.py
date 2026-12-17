"""What the app learns: recipes (command -> steps that worked) and notes (things you told it to remember)."""
import json, os, time, threading
from . import config

_lock = threading.Lock()
RECIPES = os.path.join(config.DATA, "recipes.json")
NOTES = os.path.join(config.DATA, "notes.json")


def _load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _save(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def find_recipe(key, process=""):
    """Exact match on the normalized command; a recipe tied to an app only fires in that app."""
    with _lock:
        r = _load(RECIPES, {}).get(key)
    if not r:
        return None
    if r.get("process") and r["process"].lower() != (process or "").lower():
        return None
    return r


def save_recipe(key, steps, label, process=""):
    with _lock:
        data = _load(RECIPES, {})
        old = data.get(key, {})
        data[key] = {"steps": steps, "label": label, "process": process,
                     "uses": old.get("uses", 0), "saved": time.strftime("%Y-%m-%d %H:%M")}
        _save(RECIPES, data)


def used(key):
    with _lock:
        data = _load(RECIPES, {})
        if key in data:
            data[key]["uses"] = data[key].get("uses", 0) + 1
            _save(RECIPES, data)


def forget(key):
    with _lock:
        data = _load(RECIPES, {})
        if key in data:
            del data[key]
            _save(RECIPES, data)
            return True
    return False


def count():
    with _lock:
        return len(_load(RECIPES, {}))


def notes():
    with _lock:
        return _load(NOTES, [])


def add_note(text):
    with _lock:
        data = _load(NOTES, [])
        if text not in data:
            data.append(text)
            _save(NOTES, data[-60:])
