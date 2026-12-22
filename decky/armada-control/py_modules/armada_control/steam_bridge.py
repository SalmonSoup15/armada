"""Steam state for the bottom-screen dashboard, and its requests back to Steam.

Steam owns the top screen's brightness slider and knows when a text field wants
a keyboard, so the dashboard reads both from here and asks the frontend to act
through Steam itself.
"""
import json
import os
import tempfile
from pathlib import Path

STATE_PATH = Path("/run/armada/steam-state.json")
REQUESTS_PATH = Path("/run/armada/steam-requests.json")
KEYBOARD_PATH = Path("/run/armada/steam-keyboard.json")
PROC = Path("/proc")

_state = {}
_written = {"state": None}
_handled = {}
_supported = None


def supported():
    global _supported
    if _supported is None:
        from .system import device_env
        env = device_env()
        if not env:
            return True
        _supported = bool(env.get("ARMADA_SECONDARY_CONNECTOR") and env.get("ARMADA_SECONDARY_TOUCHSCREEN"))
    return _supported


def _write_state(state):
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{STATE_PATH.name}.", dir=STATE_PATH.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(state, f)
            f.write("\n")
        os.chmod(tmp, 0o644)
        os.replace(tmp, STATE_PATH)
    finally:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass


def _read(path):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def _is_new(name, seq):
    """Whether seq was not handled yet. One already waiting at startup is stale."""
    primed = name in _handled
    fresh = primed and seq is not None and seq != _handled[name]
    if fresh or not primed:
        _handled[name] = seq
    return fresh


def exchange(brightness, keyboard=False):
    """Record Steam's brightness (0-100) and whether it wants a keyboard; return the dashboard's requests.

    None means the device has no bottom screen, so there is nothing to bridge.
    """
    if not supported():
        return None
    if isinstance(brightness, (int, float)) and not isinstance(brightness, bool):
        _state["brightness"] = max(0, min(100, round(brightness)))
    _state["keyboard"] = keyboard is True
    if _state != _written["state"]:
        _write_state(_state)
        _written["state"] = dict(_state)

    reply = {"brightness": None, "keyboard": {"claimed": False, "command": None}}
    request = _read(REQUESTS_PATH)
    value = request.get("brightness")
    if _is_new("brightness", request.get("seq")) and type(value) is int and 0 <= value <= 100:
        reply["brightness"] = value
    request = _read(KEYBOARD_PATH)
    pid = request.get("pid")
    reply["keyboard"]["claimed"] = (request.get("claimed") is True and type(pid) is int
                                    and (PROC / str(pid)).exists())
    if _is_new("keyboard", request.get("seq")):
        command = request.get("command")
        reply["keyboard"]["command"] = command if command in ("enter", "close") else None
    return reply
