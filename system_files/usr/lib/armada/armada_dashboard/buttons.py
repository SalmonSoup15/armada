"""Remapping of the buttons around the bottom screen through InputPlumber.

The remap is an InputPlumber device profile: InputPlumber's default profile
with one mapping per changed button appended, so everything else keeps its
default behavior. InputPlumber only lets root load profiles, so armada-control
saves the choice and loads the profile into every composite device, again
whenever InputPlumber recreates one.
"""
import hashlib
import json
import pathlib
import re

PROFILE_NAME = "Armada Buttons"
DEFAULT_PROFILE = pathlib.Path("/usr/share/inputplumber/profiles/default.yaml")
SETTINGS = pathlib.Path("/etc/armada/buttons.json")

# InputPlumber gamepad buttons each corner reports by default, per device.
# Positions are as seen facing the bottom screen.
LAYOUTS = {
    "ayn-thor": {
        "topLeft": {"label": "Select", "source": "Select"},
        "topRight": {"label": "Start", "source": "Start"},
        "bottomLeft": {"label": "Home", "source": "Guide"},
        "bottomRight": {"label": "Back", "source": "QuickAccess"},
    },
}

FLASHBACK = "armada_flashback"

# What a button can do. Several buttons in one action are pressed together. A signal
# is announced on D-Bus by InputPlumber, for armada-control, and presses nothing.
ACTIONS = {
    "Guide": {"label": "Steam", "buttons": ["Guide"]},
    "QuickAccess": {"label": "Quick Access", "buttons": ["QuickAccess"]},
    "Select": {"label": "View", "buttons": ["Select"]},
    "Start": {"label": "Menu", "buttons": ["Start"]},
    "Screenshot": {"label": "Screenshot", "buttons": ["Guide", "RightBumper"]},
    "Flashback": {"label": "Save Flashback", "buttons": [], "signal": FLASHBACK},
    "LeftPaddle1": {"label": "L4", "buttons": ["LeftPaddle1"]},
    "RightPaddle1": {"label": "R4", "buttons": ["RightPaddle1"]},
    "LeftPaddle2": {"label": "L5", "buttons": ["LeftPaddle2"]},
    "RightPaddle2": {"label": "R5", "buttons": ["RightPaddle2"]},
    "None": {"label": "Nothing", "buttons": []},
}


def layout(device_id):
    return LAYOUTS.get(device_id, {})


def load(path=SETTINGS):
    try:
        data = json.loads(pathlib.Path(path).read_text())
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in data.items() if isinstance(k, str) and v in ACTIONS} if isinstance(data, dict) else {}


def validate(device_id, mapping):
    corners = layout(device_id)
    if not isinstance(mapping, dict):
        raise ValueError("invalid button mapping")
    for corner, action in mapping.items():
        if corner not in corners or action not in ACTIONS:
            raise ValueError("invalid button mapping")
    return {corner: mapping.get(corner, info["source"]) for corner, info in corners.items()}


def changes(device_id, mapping):
    """(source button, action) for each corner that does not do its default."""
    out = []
    for corner, info in layout(device_id).items():
        action = mapping.get(corner, info["source"])
        if action in ACTIONS and action != info["source"]:
            out.append((info["source"], action))
    return out


def signals(device_id, mapping):
    """Whether any corner announces a signal."""
    return any("signal" in ACTIONS[action] for _, action in changes(device_id, mapping))


def profile_name(device_id, mapping):
    """Names the remap, so a loaded profile shows whether it is current."""
    remaps = changes(device_id, mapping)
    if not remaps:
        return None
    digest = hashlib.sha1(json.dumps(sorted(remaps)).encode()).hexdigest()[:8]
    return f"{PROFILE_NAME} {digest}"


def is_ours(name):
    return isinstance(name, str) and name.startswith(PROFILE_NAME)


def profile_yaml(device_id, mapping, default_text=None):
    """The profile to load, or None when every corner does its default."""
    remaps = changes(device_id, mapping)
    if not remaps:
        return None
    if default_text is None:
        try:
            default_text = DEFAULT_PROFILE.read_text()
        except OSError:
            default_text = "version: 1\nkind: DeviceProfile\nname: Default\nmapping:\n"
    remapped = {source for source, _ in remaps}
    text = re.sub(r"^name:.*$", f"name: {profile_name(device_id, mapping)}", default_text, count=1, flags=re.M)
    text = _drop_mappings(text, remapped)
    if not re.search(r"^mapping:", text, re.M):
        text += "\nmapping:\n"
    elif re.search(r"^mapping:\s*\[\]\s*$", text, re.M):
        text = re.sub(r"^mapping:\s*\[\]\s*$", "mapping:", text, flags=re.M)
    lines = [text.rstrip("\n")]
    for source, action in remaps:
        lines += [
            f"  - name: Armada {source}",
            "    source_event:",
            "      gamepad:",
            f"        button: {source}",
        ]
        buttons = ACTIONS[action]["buttons"]
        if "signal" in ACTIONS[action]:
            lines += ["    target_events:", f"      - dbus: {ACTIONS[action]['signal']}"]
            continue
        if not buttons:
            lines.append("    target_events: []")
            continue
        lines.append("    target_events:")
        for button in buttons:
            lines += ["      - gamepad:", f"          button: {button}"]
    return "\n".join(lines) + "\n"


def _drop_mappings(text, sources):
    """Remove default mapping entries whose source button is being remapped."""
    out, entry, keep = [], [], True

    def flush():
        if entry and keep:
            out.extend(entry)

    in_mapping = False
    for line in text.splitlines():
        if re.match(r"^mapping:", line):
            in_mapping = True
            out.append(line)
            continue
        if in_mapping and re.match(r"^\S", line):
            flush()
            entry, keep, in_mapping = [], True, False
            out.append(line)
            continue
        if not in_mapping:
            out.append(line)
            continue
        if re.match(r"^\s*- ", line) and not re.match(r"^\s{4,}- ", line):
            flush()
            entry, keep = [line], True
            continue
        if entry:
            entry.append(line)
            m = re.match(r"^\s+button:\s*(\S+)", line)
            if m and len(entry) <= 4 and m.group(1) in sources and any("source_event" in e for e in entry):
                keep = False
        else:
            out.append(line)
    flush()
    return "\n".join(out) + "\n"
