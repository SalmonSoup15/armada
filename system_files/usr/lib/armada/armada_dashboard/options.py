"""The choices Armada Control offers, from the same files and helpers, so the
dashboard shows the same lists. Paths go through `path` so tests can use a fake root."""
import configparser
import json
import os
import re

FEX_PROFILES = "/usr/share/armada/fex-profiles.json"
FEX_SWITCHES = (
    ("TSOEnabled", "TSO"),
    ("X87ReducedPrecision", "Reduced x87 precision"),
    ("Multiblock", "Multiblock"),
    ("VectorTSOEnabled", "Vector TSO"),
    ("MemcpySetTSOEnabled", "memcpy/memset TSO"),
    ("HalfBarrierTSOEnabled", "Half-barrier TSO"),
)
CONTROLLER_TYPES = (
    ("deck-uhid", "Steam Deck"),
    ("xbox-series", "Xbox Series"),
    ("xb360", "Xbox 360"),
    ("ds5", "DualSense"),
)
SCHEDULERS = (("eevdf", "EEVDF"), ("cosmos", "COSMOS"), ("lavd", "LAVD"))
POWER_FILES = ("/usr/share/armada/power-profiles.conf", "/etc/armada/power-profiles.conf")
TWEAK_FILES = ("/usr/share/armada/game-tweaks.json", "/etc/armada/game-tweaks.json")


def _read(path, name):
    try:
        with open(path(name), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def _numbers(text):
    out = []
    for word in text.split():
        try:
            out.append(int(word))
        except ValueError:
            pass
    return sorted(set(out))


def _cpus(text):
    cpus = set()
    for part in re.split(r"[\s,]+", text.strip()):
        if "-" in part:
            low, _, high = part.partition("-")
            if low.isdigit() and high.isdigit():
                cpus.update(range(int(low), int(high) + 1))
        elif part.isdigit():
            cpus.add(int(part))
    return cpus


def fex_profiles(path):
    try:
        profiles = json.loads(_read(path, FEX_PROFILES)).get("profiles")
    except (ValueError, AttributeError):
        profiles = None
    if not isinstance(profiles, dict):
        profiles = {"default": {"label": "Default", "config": {}}}
    return [{"id": name, "label": str(p.get("label") or name.title()), "config": p.get("config") or {}}
            for name, p in profiles.items() if isinstance(p, dict)]


def power(path, env, glob):
    policies = []
    little = _cpus(env.get("ARMADA_LITTLE_CORES", ""))
    prime = _cpus(env.get("ARMADA_PRIME_CORES", ""))
    for policy in glob("/sys/devices/system/cpu/cpufreq/policy*"):
        steps = _numbers(_read(path, policy + "/scaling_available_frequencies"))
        if not steps:
            continue
        cpus = _cpus(_read(path, policy + "/related_cpus"))
        role = "Little" if cpus and cpus <= little else "Prime" if cpus and cpus <= prime else "Big"
        cpu_text = f"{min(cpus)}-{max(cpus)}" if len(cpus) > 1 else str(min(cpus)) if cpus else "?"
        policies.append({"id": policy.rsplit("policy", 1)[1], "label": f"{role} (CPU {cpu_text})", "khz": steps})
    policies.sort(key=lambda p: int(p["id"]))
    gpu = []
    for devfreq in glob("/sys/class/devfreq/*.gpu"):
        gpu = sorted({hz // 1_000_000 for hz in _numbers(_read(path, devfreq + "/available_frequencies"))})
        if gpu:
            break
    governors = [g for g in _read(path, "/sys/devices/system/cpu/cpufreq/policy0/scaling_available_governors").split()
                 if g != "userspace"]
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str
    for name in POWER_FILES:
        try:
            parser.read_string(_read(path, name))
        except configparser.Error:
            pass
    soc = env.get("ARMADA_SOC_CLASS", "")
    underclocks = {}
    for section in parser.sections():
        parts = section.split(".")
        if len(parts) == 3 and parts[0] == "underclock" and parts[1] == soc:
            underclocks[parts[2]] = {k: int(v) for k, v in parser.items(section)
                                     if k.startswith("cpu_max_policy") and v.strip().isdigit()}
    stock = str(env.get("ARMADA_GPU_STOCK_MAX_MHZ", "")).strip()
    stock_mhz = max([mhz for mhz in gpu if stock.isdigit() and mhz <= int(stock)] or gpu[-1:] or [0])
    return {"cpuPolicies": policies, "gpuMhz": gpu, "gpuStockMhz": stock_mhz, "governors": governors,
            "underclocks": underclocks, "maxPwm": parser.getint("fan", "max_pwm", fallback=255)}


def options(path, env, glob, home):
    presets = ["all"] + [name for name in ("big", "prime", "little")
                         if env.get(f"ARMADA_{name.upper()}_CORES", "").strip()]
    targets = [t.strip() for t in env.get("ARMADA_IP_TARGETS", "").split(",") if t.strip()]
    controllers = [{"id": k, "label": v} for k, v in CONTROLLER_TYPES if not targets or k in targets]
    schedulers = [{"id": k, "label": v} for k, v in SCHEDULERS
                  if k == "eevdf" or os.path.exists(path(f"/usr/bin/scx_{k}"))]
    sleep = ["fake"] + (["s2idle"] if "s2idle" in _read(path, "/sys/power/mem_sleep") else [])
    try:
        hdr = int(env.get("ARMADA_HDR_NITS", "0")) > 0
    except ValueError:
        hdr = False
    try:
        import armada_turnip
        turnip = [{"id": d["id"], "label": d["label"]} for d in armada_turnip.list_drivers(home)]
    except Exception:
        turnip = []
    return {
        "fexProfiles": fex_profiles(path),
        "fexSwitches": [{"id": k, "label": v} for k, v in FEX_SWITCHES],
        "corePresets": presets,
        "schedulers": schedulers,
        "hdrSupported": hdr,
        "turnipDrivers": turnip,
        "controllerTypes": controllers,
        "sleepModes": sleep,
        "power": power(path, env, glob),
    }


def _shortcut(home, appid):
    """The name and launch options of a non-Steam game, such as an Epic one, from Steam's binary shortcuts.vdf."""
    import glob
    if not str(appid).isdigit() or int(appid) >= 1 << 32:
        return "", ""
    entry = re.compile(rb"\x02appid\x00" + re.escape(int(appid).to_bytes(4, "little"))
                       + rb"\x01appname\x00([^\x00]*)\x00", re.IGNORECASE)
    for name in glob.glob(os.path.join(home, ".local/share/Steam/userdata/*/config/shortcuts.vdf")):
        try:
            with open(name, "rb") as f:
                data = f.read()
        except OSError:
            continue
        match = entry.search(data)
        if match:
            # The next game's entry starts with its own appid.
            rest = re.split(rb"\x02appid\x00", data[match.end():], maxsplit=1, flags=re.IGNORECASE)[0]
            launch = re.search(rb"\x01launchoptions\x00([^\x00]*)\x00", rest, re.IGNORECASE)
            return tuple(m.group(1).decode("utf-8", "replace") if m else "" for m in (match, launch))
    return "", ""


def shortcut_name(home, appid):
    return _shortcut(home, appid)[0]


def epic_anti_cheat(home, appid):
    """Whether a non-Steam game is an Epic game with Easy Anti-Cheat, launched by armada-epic-launch."""
    import armada_epic
    return armada_epic.uses_eac(_shortcut(home, appid)[1].split(), home)


def game_tweaks(path):
    """What armada-game-launch applies: armada_game_tweaks.load, plus the factory globals."""
    import pathlib
    import armada_game_tweaks
    defaults = pathlib.Path(path(TWEAK_FILES[0]))
    data = armada_game_tweaks.load(defaults, pathlib.Path(path(TWEAK_FILES[1])))
    data["factory"] = armada_game_tweaks.load_defaults(defaults)["global"]
    return data
