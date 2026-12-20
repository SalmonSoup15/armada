"""Steam state for the bottom-screen dashboard, and its requests back to Steam.

Steam owns the top screen's brightness slider, so the dashboard reads it from
here and asks the frontend to change it through Steam itself.
"""
import json
import os
import tempfile
from pathlib import Path

STATE_PATH = Path("/run/armada/steam-state.json")
REQUESTS_PATH = Path("/run/armada/steam-requests.json")

_written = {"brightness": None}
_handled = {"primed": False, "seq": None}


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


def exchange(brightness):
    """Record Steam's brightness (0-100) and return a pending request, if any."""
    if isinstance(brightness, (int, float)) and not isinstance(brightness, bool):
        value = max(0, min(100, round(brightness)))
        if value != _written["brightness"]:
            _write_state({"brightness": value})
            _written["brightness"] = value
    try:
        request = json.loads(REQUESTS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        request = None
    if not isinstance(request, dict):
        request = {}
    seq = request.get("seq")
    # A request already waiting when the plugin starts is stale.
    if not _handled["primed"]:
        _handled["primed"] = True
        _handled["seq"] = seq
        return None
    if seq is None or seq == _handled["seq"]:
        return None
    _handled["seq"] = seq
    value = request.get("brightness")
    if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 100:
        return value
    return None
