"""Epic games installed with Heroic, as Steam shortcuts that launch through
armada-epic-launch, and the opt-in Easy Anti-Cheat support for them."""
import json
import os
import subprocess
from pathlib import Path

from armada_apps import paths
from armada_apps.catalog import LAUNCH_WRAPPER, COMMAND_TOKEN
from armada_apps.proc import clean_env

EPIC_LAUNCH = "/usr/libexec/armada/armada-epic-launch"
# The Store runs as root; the swap writes into the user's Steam library, so it runs as the user.
EAC_TOOL = os.environ.get("ARMADA_EAC_TOOL", "/usr/libexec/armada/armada-eac")
EAC_RUNTIME_APPID = 1826330
# x86-64 Proton: EAC's Linux runtime is an x86-64 library.
COMPAT_TOOL = "proton_experimental"
SHORTCUT_PREFIX = "epic:"


def legendary_config():
    configured = os.environ.get("LEGENDARY_CONFIG_PATH")
    if configured:
        return Path(configured)
    return paths.user_home() / ".config/heroic/legendaryConfig/legendary"


def _read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def has_eac(install_path):
    root = Path(install_path)
    for depth in ("", "*/", "*/*/", "*/*/*/"):
        for match in root.glob(depth + "*"):
            if match.is_dir() and match.name.lower() == "easyanticheat":
                return True
    return False


def _shortcut(app_name, title, install_path, executable):
    exe = str(Path(install_path) / executable.replace("\\", "/"))
    return {
        "name": title,
        "exe": exe,
        "startDir": str(Path(exe).parent),
        "launchOptions": f"{LAUNCH_WRAPPER} {EPIC_LAUNCH} {app_name} {COMMAND_TOKEN}",
        "compatTool": COMPAT_TOOL,
    }


def games():
    installed = _read_json(legendary_config() / "installed.json")
    if not isinstance(installed, dict):
        return []
    result = []
    for app_name, game in installed.items():
        if not isinstance(game, dict) or game.get("is_dlc"):
            continue
        install_path, executable = game.get("install_path"), game.get("executable")
        if not isinstance(install_path, str) or not isinstance(executable, str) or not executable:
            continue
        # Only Windows builds need Proton; app names go into launch options unquoted.
        if game.get("platform", "Windows") != "Windows" or not app_name.replace("_", "").replace("-", "").isalnum():
            continue
        title = game.get("title") if isinstance(game.get("title"), str) else app_name
        present = Path(install_path).is_dir()
        result.append({
            "id": SHORTCUT_PREFIX + app_name,
            "appName": app_name,
            "title": title,
            "installed": present,
            "eac": present and has_eac(install_path),
            "launch": _shortcut(app_name, title, install_path, executable),
        })
    return sorted(result, key=lambda game: game["title"].casefold())


def _eac(action):
    ids = paths.user_ids()
    kwargs = {}
    if ids and os.geteuid() == 0:
        kwargs = {"user": ids[0], "group": ids[1], "extra_groups": os.getgrouplist(paths.user_name(), ids[1])}
    try:
        result = subprocess.run([EAC_TOOL, action], capture_output=True, text=True, timeout=120,
                                stdin=subprocess.DEVNULL, cwd="/",
                                env=clean_env({"HOME": str(paths.user_home()), "USER": paths.user_name()}),
                                **kwargs)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ValueError(f"armada-eac failed: {error}") from None
    if result.returncode != 0:
        lines = (result.stderr or "").strip().splitlines()
        raise ValueError(lines[-1].removeprefix("armada-eac: ") if lines else f"armada-eac exited {result.returncode}")
    return json.loads(result.stdout)


def library():
    config = legendary_config()
    try:
        anti_cheat = _eac("status")
    except ValueError as error:
        anti_cheat = {"available": False, "error": str(error)}
    return {
        "signedIn": (config / "user.json").is_file(),
        "games": games(),
        "antiCheat": anti_cheat,
        "runtimeAppid": EAC_RUNTIME_APPID,
    }


def set_anti_cheat(enabled):
    return _eac("enable" if enabled else "disable")
