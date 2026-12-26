"""The bottom-screen dashboard's own settings, for Steam's settings pages.

The dashboard keeps its preferences in the user's home and follows changes to
them; the buttons around its screen are remapped by armada-control.
"""
import json
import os
import tempfile
from pathlib import Path

from .privileged import call
from .steam_bridge import supported as has_bottom_screen

USER_HOME = Path("/var/home/armada")
PREFS = USER_HOME / ".config/armada/dashboard.json"
DIM_SECONDS = (0, 30, 60, 300)
PAGES = 7
DEFAULTS = {"dimSeconds": 0, "startPage": 0, "clock24": False, "fahrenheit": False, "autoKeyboard": True}


def _read(path):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def _valid(key, value):
    if key == "dimSeconds":
        return type(value) is int and value in DIM_SECONDS
    if key == "startPage":
        return type(value) is int and 0 <= value < PAGES
    return key in DEFAULTS and isinstance(value, bool)


def preferences():
    saved = _read(PREFS)
    return {key: saved[key] if _valid(key, saved.get(key)) else default for key, default in DEFAULTS.items()}


def set_preference(key, value):
    if not _valid(key, value):
        raise ValueError("invalid dashboard preference")
    owner = USER_HOME.stat()
    for folder in (PREFS.parent.parent, PREFS.parent):
        if not folder.exists():
            folder.mkdir()
            os.chown(folder, owner.st_uid, owner.st_gid)
    fd, tmp = tempfile.mkstemp(prefix=f".{PREFS.name}.", dir=PREFS.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(_read(PREFS) | {key: value}, f, indent=1, sort_keys=True)
            f.write("\n")
            os.fchmod(f.fileno(), 0o644)
            os.fchown(f.fileno(), owner.st_uid, owner.st_gid)
        os.replace(tmp, PREFS)
    finally:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
    return preferences()


def options():
    supported = has_bottom_screen()
    buttons = call("get_buttons") if supported else {}
    return {
        "supported": supported,
        "preferences": preferences(),
        "corners": buttons.get("corners", {}),
        "actions": buttons.get("actions", {}),
        "mapping": buttons.get("mapping", {}),
    }


def set_buttons(mapping):
    return call("set_buttons", mapping=mapping)["mapping"]
