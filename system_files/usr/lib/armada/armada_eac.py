"""Swaps Armada's EAC-capable FEX (packages/fex-eac) into Steam's FEX tool and back.
Only the files that build installs are replaced; Valve's are backed up first."""
import json
import os
import shutil
import sys
from pathlib import Path

PATCHED_DIR = Path(os.environ.get("ARMADA_FEX_EAC_DIR", "/usr/lib/armada/fex-eac"))
FEX_TOOL_APPID = "3127680"
EAC_RUNTIME_APPID = "1826330"
FEX_TOOL_DIRNAME = "FEX-Emu"
EAC_RUNTIME_DIRNAME = "Proton EasyAntiCheat Runtime"
BINS = ("FEX", "FEXBash", "FEXGetConfig", "FEXOfflineCompiler", "FEXServer", "FEXServerManager", "FEXpidof")
FILES = ("FEXCompatTool", "VERSIONS.txt", "ConfigTemplate.json")
SWAPPED = tuple(f"usr/bin/{name}" for name in BINS) + FILES


def home():
    return Path(os.environ.get("HOME") or Path.home())


def steam_root():
    return Path(os.environ.get("ARMADA_STEAM_ROOT") or home() / ".local/share/Steam")


def state_dir():
    return Path(os.environ.get("ARMADA_EAC_STATE") or home() / ".local/share/armada/eac")


def steamapps_dirs():
    root = steam_root()
    dirs = [root / "steamapps"]
    for library_file in (root / "steamapps/libraryfolders.vdf", root / "config/libraryfolders.vdf"):
        try:
            lines = library_file.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for line in lines:
            parts = line.strip().split('"')
            if len(parts) >= 4 and parts[1] == "path":
                path = Path(parts[3]) / "steamapps"
                if path not in dirs:
                    dirs.append(path)
    return dirs


def _installdir(steamapps, appid):
    try:
        lines = (steamapps / f"appmanifest_{appid}.acf").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None
    for line in lines:
        parts = line.strip().split('"')
        if len(parts) >= 4 and parts[1] == "installdir" and parts[3] not in ("", ".", "..") and "/" not in parts[3]:
            return parts[3]
    return None


def find_tool(appid, dirname):
    for steamapps in steamapps_dirs():
        name = _installdir(steamapps, appid) or dirname
        path = steamapps / "common" / name
        if path.is_dir():
            return path
    return None


def fex_tool():
    return find_tool(FEX_TOOL_APPID, FEX_TOOL_DIRNAME)


def eac_runtime():
    return find_tool(EAC_RUNTIME_APPID, EAC_RUNTIME_DIRNAME)


def describe(tree):
    try:
        for line in (tree / "VERSIONS.txt").read_text(encoding="utf-8", errors="replace").splitlines():
            key, _, value = line.partition("\t")
            if key == "FEX describe":
                return value.strip()
    except OSError:
        pass
    return ""


def _complete(tree):
    return all((tree / name).is_file() and (tree / name).stat().st_size > 0 for name in SWAPPED)


def _same(a, b):
    try:
        if a.stat().st_size != b.stat().st_size:
            return False
        with a.open("rb") as fa, b.open("rb") as fb:
            while True:
                chunk = fa.read(1 << 20)
                if chunk != fb.read(1 << 20):
                    return False
                if not chunk:
                    return True
    except OSError:
        return False


def installed(tool=None):
    tool = tool or fex_tool()
    return bool(tool) and PATCHED_DIR.is_dir() and all(_same(PATCHED_DIR / n, tool / n) for n in SWAPPED)


def touched(tool):
    """Any file of the EAC build in the tool, as after a swap cut short."""
    return PATCHED_DIR.is_dir() and any(_same(PATCHED_DIR / n, tool / n) for n in SWAPPED)


def backup_dir():
    return state_dir() / "valve-fex"


def wanted():
    return (state_dir() / "enabled").is_file()


def fexserver_running():
    for entry in Path("/proc").iterdir():
        if not entry.name.isdecimal():
            continue
        try:
            if (entry / "comm").read_text().strip() == "FEXServer" and entry.stat().st_uid == os.getuid():
                return True
        except OSError:
            continue
    return False


def status():
    tool = fex_tool()
    runtime = eac_runtime()
    available = PATCHED_DIR.is_dir() and _complete(PATCHED_DIR)
    if not tool:
        state = "no-tool"
    elif installed(tool):
        state = "installed"
    else:
        state = "valve"
    return {
        "available": available,
        "enabled": wanted(),
        "state": state,
        "tool": str(tool) if tool else "",
        "toolVersion": describe(tool) if tool else "",
        "patchedVersion": describe(PATCHED_DIR) if available else "",
        "backupVersion": describe(backup_dir()),
        "runtime": str(runtime) if runtime else "",
    }


def _copy_over(src, dest):
    tmp = dest.with_name(f".{dest.name}.armada-new")
    shutil.copy2(src, tmp)
    os.replace(tmp, dest)


class Busy(RuntimeError):
    pass


def install():
    """Swap the EAC build in. Returns the status; raises when it cannot."""
    tool = fex_tool()
    if not tool:
        raise RuntimeError("Steam's FEX tool is not installed; start any x86 game once so Steam downloads it")
    if not PATCHED_DIR.is_dir() or not _complete(PATCHED_DIR):
        raise RuntimeError(f"this image has no EAC build of FEX in {PATCHED_DIR}")
    if installed(tool):
        return status()
    if not _complete(tool):
        raise RuntimeError(f"{tool} is missing files; let Steam verify the FEX tool")
    # FEXServer holds the old binaries open and a mixed FEX misbehaves.
    if fexserver_running():
        raise Busy("an x86 game is still running; quit it first")
    backup = backup_dir()
    # Back up while Valve's build is in place, and again after a Steam update brings a new one.
    current = describe(tool)
    # A tool already stamped with the EAC build is a swap cut short, not Valve's files.
    if current and current == describe(PATCHED_DIR) and not _complete(backup):
        raise RuntimeError(f"{tool} holds a partial swap and no backup; let Steam verify the FEX tool")
    if current != describe(PATCHED_DIR) and (current != describe(backup) or not _complete(backup)):
        staging = backup.with_name(backup.name + ".tmp")
        shutil.rmtree(staging, ignore_errors=True)
        for name in SWAPPED:
            (staging / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(tool / name, staging / name)
        shutil.rmtree(backup, ignore_errors=True)
        os.replace(staging, backup)
    for name in SWAPPED:
        _copy_over(PATCHED_DIR / name, tool / name)
    if not installed(tool):
        raise RuntimeError(f"the swap into {tool} did not complete")
    return status()


def restore():
    tool = fex_tool()
    backup = backup_dir()
    if not tool or not touched(tool):
        return status()
    if not _complete(backup):
        raise RuntimeError("no backup of Valve's FEX; let Steam verify the FEX tool to restore it")
    if fexserver_running():
        raise Busy("an x86 game is still running; quit it first")
    for name in SWAPPED:
        _copy_over(backup / name, tool / name)
    return status()


def enable():
    result = install()
    state_dir().mkdir(parents=True, exist_ok=True)
    (state_dir() / "enabled").write_text("1\n")
    return dict(result, enabled=True)


def disable():
    result = restore()
    (state_dir() / "enabled").unlink(missing_ok=True)
    return dict(result, enabled=False)


def ensure():
    """At game launch: put the EAC build back if Steam replaced it. Returns a problem or ''."""
    if not wanted():
        return "anti-cheat support is off in Armada Store"
    try:
        install()
    except (RuntimeError, OSError) as error:
        return str(error)
    return ""


def main(argv):
    actions = {"status": status, "enable": enable, "disable": disable}
    if len(argv) != 2 or argv[1] not in actions:
        print("usage: armada-eac status|enable|disable", file=sys.stderr)
        return 2
    try:
        print(json.dumps(actions[argv[1]](), indent=2))
    except (RuntimeError, OSError) as error:
        print(f"armada-eac: {error}", file=sys.stderr)
        return 1
    return 0
