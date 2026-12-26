"""Steam state for the bottom-screen dashboard, and its requests back to Steam.

Steam owns the top screen's brightness slider and knows when a text field wants
a keyboard, so the dashboard reads both from here and asks the frontend to act
through Steam itself. Vela, when installed, is changed the same way: only the
frontend can call another plugin and set a game's launch options. So is Steam's
Game Recording, which also saves a Flashback when a screen button asks for one.
"""
import json
import os
import tempfile
from pathlib import Path

STATE_PATH = Path("/run/armada/steam-state.json")
REQUESTS_PATH = Path("/run/armada/steam-requests.json")
KEYBOARD_PATH = Path("/run/armada/steam-keyboard.json")
VELA_REQUESTS_PATH = Path("/run/armada/vela-requests.json")
VELA_STATE_PATH = Path("/run/armada/vela-state.json")
RECORDING_REQUESTS_PATH = Path("/run/armada/recording-requests.json")
RECORDING_STATE_PATH = Path("/run/armada/recording-state.json")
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


def _write_state(path, state):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(state, f)
            f.write("\n")
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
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


def _alive(pid):
    return type(pid) is int and (PROC / str(pid)).exists()


def _new_changes(name, request):
    """The queued changes not handed out yet. Those already waiting at startup are stale."""
    changes = [c for c in request.get("changes") or [] if isinstance(c, dict) and type(c.get("seq")) is int]
    last = max((c["seq"] for c in changes), default=0)
    handled = _handled.get(name, last)
    _handled[name] = max(handled, last)
    return [c for c in changes if c["seq"] > handled]


def _vela_requests():
    """The game whose Vela settings the dashboard shows, and its changes not handed out yet."""
    request = _read(VELA_REQUESTS_PATH)
    return {"watch": request.get("watch") if _alive(request.get("pid")) else None,
            "changes": _new_changes("vela", request)}


def recording_state(state):
    if not isinstance(state, dict):
        raise ValueError("invalid recording state")
    _write_state(RECORDING_STATE_PATH, state)


def vela_state(state):
    if not isinstance(state, dict):
        raise ValueError("invalid Vela state")
    _write_state(VELA_STATE_PATH, state)


def exchange(brightness, keyboard=False, vela=False):
    """Record Steam's brightness (0-100), whether it wants a keyboard and whether Vela is loaded; return
    the dashboard's requests.

    None means the device has no bottom screen, so there is nothing to bridge.
    """
    if not supported():
        return None
    if isinstance(brightness, (int, float)) and not isinstance(brightness, bool):
        _state["brightness"] = max(0, min(100, round(brightness)))
    _state["keyboard"] = keyboard is True
    _state["vela"] = vela is True
    if _state != _written["state"]:
        _write_state(STATE_PATH, _state)
        _written["state"] = dict(_state)

    reply = {"brightness": None, "keyboard": {"claimed": False, "command": None}}
    request = _read(REQUESTS_PATH)
    value = request.get("brightness")
    if _is_new("brightness", request.get("seq")) and type(value) is int and 0 <= value <= 100:
        reply["brightness"] = value
    request = _read(KEYBOARD_PATH)
    reply["keyboard"]["claimed"] = request.get("claimed") is True and _alive(request.get("pid"))
    if _is_new("keyboard", request.get("seq")):
        command = request.get("command")
        reply["keyboard"]["command"] = command if command in ("enter", "close") else None
    reply["vela"] = _vela_requests()
    reply["recording"] = _new_changes("recording", _read(RECORDING_REQUESTS_PATH))
    return reply
