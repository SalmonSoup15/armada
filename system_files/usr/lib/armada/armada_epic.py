"""Epic games installed with Heroic: where one is, and whether it uses Easy Anti-Cheat."""
import json
import os
from pathlib import Path

LAUNCHER = "armada-epic-launch"


def has_eac(game_directory):
    root = Path(game_directory or "")
    if not game_directory or not root.is_dir():
        return False
    for depth in ("", "*/", "*/*/", "*/*/*/"):
        for match in root.glob(depth + "*"):
            if match.is_dir() and match.name.lower() == "easyanticheat":
                return True
    return False


def app_name(command):
    """The Epic app that a launch command starts through armada-epic-launch, or None."""
    for word, following in zip(command, command[1:]):
        if os.path.basename(word) == LAUNCHER:
            return following
    return None


def uses_eac(command, home):
    """Whether a launch command starts an Epic game with Easy Anti-Cheat."""
    app = app_name(command)
    if app is None:
        return False
    config = Path(os.environ.get("LEGENDARY_CONFIG_PATH") or Path(home) / ".config/heroic/legendaryConfig/legendary")
    try:
        game = json.loads((config / "installed.json").read_text(encoding="utf-8"))[app]
        return has_eac(game["install_path"])
    except (OSError, ValueError, KeyError, TypeError):
        return False
