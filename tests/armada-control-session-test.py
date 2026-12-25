#!/usr/bin/env python3
"""armada-control session socket: the settings the session user may change."""
import configparser
import json
import re
import selectors
import importlib.machinery
import importlib.util
import struct
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "system_files/usr/lib/armada"))
control_path = root / "system_files/usr/libexec/armada/armada-control"
loader = importlib.machinery.SourceFileLoader("armada_control_service", str(control_path))
spec = importlib.util.spec_from_loader("armada_control_service", loader)
control = importlib.util.module_from_spec(spec)
loader.exec_module(control)


class Conn:
    def __init__(self, uid):
        self.uid = uid

    def getsockopt(self, *_args):
        return struct.pack("3i", 4242, self.uid, self.uid)


def refused(request, uid=1000):
    try:
        control.handle_session(request, Conn(uid))
    except ValueError as error:
        return str(error)
    raise AssertionError(f"accepted {request}")


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    factory = tmp / "factory.conf"
    factory.write_text((root / "system_files/usr/share/armada/power-profiles.conf").read_text())
    local = tmp / "etc/power-profiles.conf"
    local.parent.mkdir()
    local.write_text("[profile.eco]\nlabel = Eco\ncpu_max = 0.5\n\n[fan_curve.quiet]\ncurve = 90:255,0:51\n")
    control.POWER_FACTORY_PATH = factory
    control.CONFIG_PATHS["power"] = local
    commands = []
    control.run = lambda command, timeout=20: commands.append(command)
    rgb_calls = []
    control.run_rgb = lambda command: rgb_calls.append(command) or {"ok": True}
    control.rgb_supported = lambda: True
    applied = []
    control.apply_bottom_screen_brightness = lambda value: applied.append(value) or value
    control.BOTTOM_SCREEN_BRIGHTNESS_PATH = tmp / "etc/bottom-screen-brightness"

    # Root and actions outside the allowlist stay on the root socket.
    assert "session user" in refused({"action": "set_rgb"}, uid=0)
    for action in ("set_ssh_enabled", "write_config", "set_companion_locked", "inputplumber_intercept",
                   "reload_input_ranges"):
        assert refused({"action": action}) == "unknown action", action

    # Lighting goes through the same validated handler as Armada Control.
    control.handle_session({"action": "set_rgb", "enabled": True, "color": "FF8A00", "brightness": 40}, Conn(1000))
    assert rgb_calls[-1][:3] == ["set", "--enabled", "true"], rgb_calls
    assert "unknown" not in refused({"action": "set_rgb", "enabled": True, "color": "nope", "brightness": 40})

    # Bottom-screen brightness is validated and saved for the restore loop.
    control.handle_session({"action": "set_bottom_screen_brightness", "brightness": 35}, Conn(1000))
    assert applied == [35]
    assert control.BOTTOM_SCREEN_BRIGHTNESS_PATH.read_text() == "35\n"
    refused({"action": "set_bottom_screen_brightness", "brightness": 101})

    # A profile's fan curve changes only that key, to a curve that exists.
    result = control.handle_session({"action": "set_profile_fan_curve", "profile": "eco", "curve": "quiet"}, Conn(1000))
    assert result == {"profile": "eco", "curve": "quiet"}
    saved = configparser.ConfigParser(interpolation=None)
    saved.read(local)
    assert saved["profile.eco"]["fan_curve"] == "quiet"
    assert saved["profile.eco"]["cpu_max"] == "0.5"
    assert saved["fan_curve.quiet"]["curve"] == "90:255,0:51"
    assert commands[-1] == ["/usr/bin/armada-power", "reload"]

    control.handle_session({"action": "set_profile_fan_curve", "profile": "performance", "curve": "relaxed"}, Conn(1000))
    saved.read(local)
    assert saved["profile.performance"]["fan_curve"] == "relaxed"

    assert "unknown fan curve" in refused({"action": "set_profile_fan_curve", "profile": "eco", "curve": "missing"})
    assert "unknown fan curve" in refused({"action": "set_profile_fan_curve", "profile": "eco", "curve": "../x"})
    assert "invalid power profile" in refused({"action": "set_profile_fan_curve", "profile": "turbo", "curve": "quiet"})
    assert len(commands) == 2

    # The bottom-screen app choice restarts the unit only if it is running.
    control.BOTTOM_SHELL_PATH = tmp / "etc/bottom-shell"
    restarts = []
    control.session_systemctl = lambda *args, **kwargs: restarts.append(args)
    assert control.handle_session({"action": "get_bottom_shell"}, Conn(1000)) == {"shell": "dashboard"}
    control.handle_session({"action": "set_bottom_shell", "shell": "plasma"}, Conn(1000))
    assert control.BOTTOM_SHELL_PATH.read_text() == "plasma\n"
    assert restarts == [("try-restart", control.BOTTOM_SCREEN_SERVICE)]
    control.handle_session({"action": "set_bottom_shell", "shell": "plasma"}, Conn(1000))
    assert len(restarts) == 1
    refused({"action": "set_bottom_shell", "shell": "xterm"})

    # Steam brightness requests are queued for Armada Control's frontend.
    control.STEAM_REQUESTS_PATH = tmp / "run/steam-requests.json"
    control.STEAM_REQUESTS_PATH.parent.mkdir()
    control.handle_session({"action": "request_steam_brightness", "brightness": 64}, Conn(1000))
    queued = json.loads(control.STEAM_REQUESTS_PATH.read_text())
    assert queued["brightness"] == 64 and isinstance(queued["seq"], int)
    refused({"action": "request_steam_brightness", "brightness": True})

    control.BOTTOM_SCREEN_BRIGHTNESS_SYNC_PATH = tmp / "etc/bottom-screen-brightness-sync"
    control.secondary_backlight = lambda env=None: tmp
    control.restore_bottom_screen_brightness = lambda path=None: None
    assert control.handle_session({"action": "set_bottom_screen_brightness_sync", "enabled": False}, Conn(1000)) == {"enabled": False}
    assert not control.bottom_screen_brightness_sync()
    refused({"action": "set_bottom_screen_brightness_sync", "enabled": 1})

    # The dashboard's keyboard claim carries the caller's pid, not one it names.
    control.STEAM_KEYBOARD_PATH = tmp / "run/steam-keyboard.json"
    control.handle_session({"action": "steam_keyboard", "claimed": True, "pid": 1}, Conn(1000))
    claim = json.loads(control.STEAM_KEYBOARD_PATH.read_text())
    assert claim == {"claimed": True, "pid": 4242}, claim
    control.handle_session({"action": "steam_keyboard", "claimed": True, "command": "enter"}, Conn(1000))
    claim = json.loads(control.STEAM_KEYBOARD_PATH.read_text())
    assert claim["command"] == "enter" and isinstance(claim["seq"], int)
    refused({"action": "steam_keyboard", "claimed": "yes"})
    refused({"action": "steam_keyboard", "claimed": True, "command": "a"})

    # Vela changes are checked key by key, and queued for Armada Control's frontend.
    control.VELA_REQUESTS_PATH = tmp / "run/vela-requests.json"
    vela = {"action": "vela", "watch": "620"}
    assert control.handle_session({**vela, "pid": 1}, Conn(1000)) == {"seq": None}
    assert json.loads(control.VELA_REQUESTS_PATH.read_text()) == {"pid": 4242, "watch": "620", "changes": []}
    framegen = {"on": True, "mult": "auto", "target": 60, "cap": 0, "quality": "fast"}
    first = control.handle_session({**vela, "change": {"appid": "620", "framegen": framegen}}, Conn(1000))["seq"]
    second = control.handle_session({**vela, "change": {"appid": "620", "upscale": "light"}}, Conn(1000))["seq"]
    assert first < second < 2 ** 53
    changes = json.loads(control.VELA_REQUESTS_PATH.read_text())["changes"]
    assert changes == [{"seq": first, "appid": "620", "framegen": framegen}, {"seq": second, "appid": "620", "upscale": "light"}]
    for change in ({"appid": "620"}, {"appid": 620, "upscale": "off"}, {"appid": "0", "upscale": "off"},
                   {"appid": "4294967296", "upscale": "off"}, {"appid": "620", "upscale": "custom"},
                   {"appid": "620", "upscale": ["off"]}, {"appid": "620", "upscale": "off", "framegen": {"on": True}},
                   {"appid": "620", "framegen": {"mult": 2}}, {"appid": "620", "framegen": {"on": 1}},
                   {"appid": "620", "framegen": {"on": True, "mult": 5}}, {"appid": "620", "framegen": {"on": True, "target": False}},
                   {"appid": "620", "framegen": {"on": True, "anti_cheat": True}}):
        refused({**vela, "change": change})
    refused({"action": "vela", "watch": "../x"})
    for _ in range(20):
        control.handle_session({**vela, "change": {"appid": "620", "upscale": "off"}}, Conn(1000))
    assert len(json.loads(control.VELA_REQUESTS_PATH.read_text())["changes"]) == control.REQUESTS_KEPT

    # Recording requests carry one checked thing each, and are queued the same way.
    control.RECORDING_REQUESTS_PATH = tmp / "run/recording-requests.json"
    first = control.handle_session({"action": "recording", "save": True}, Conn(1000))["seq"]
    second = control.handle_session({"action": "recording", "set": {"flashback": True, "seconds": 30}}, Conn(1000))["seq"]
    assert first < second
    assert json.loads(control.RECORDING_REQUESTS_PATH.read_text()) == {
        "changes": [{"seq": first, "save": True}, {"seq": second, "set": {"flashback": True, "seconds": 30}}]}
    for bad in ({}, {"save": False}, {"save": 1}, {"record": 1}, {"open": "../x"}, {"open": 3}, {"set": {}}, {"set": {"seconds": 31}},
                {"set": {"seconds": True}}, {"set": {"flashback": 1}}, {"set": {"path": "/etc"}}, {"save": True, "record": True}):
        refused({"action": "recording", **bad})

    # A screen button set to Flashback is heard on D-Bus, once per press.
    selector = selectors.DefaultSelector()
    signals = control.ButtonSignals(selector)
    line = '{"type":"signal","member":"InputEvent","payload":{"type":"sd","data":["%s",%s]}}'
    signals.COMMAND = ["/bin/printf", "%s\\n", "garbage", line % ("ui_guide", "1.0"), line % ("armada_flashback", "1.0"),
                       line % ("armada_flashback", "0.0")]
    signals.follow(False)
    assert signals.process is None
    before = len(json.loads(control.RECORDING_REQUESTS_PATH.read_text())["changes"])
    signals.follow(True)
    while signals.process:
        for key, _ in selector.select(5):
            key.data()
    changes = json.loads(control.RECORDING_REQUESTS_PATH.read_text())["changes"]
    assert len(changes) == before + 1 and changes[-1]["save"] is True, changes
    assert not selector.get_map(), "a listener that ends is dropped, for the next check to restart"

    # Button remaps are validated, saved, and loaded into InputPlumber as root.
    control.device_env = lambda: {"ARMADA_DEVICE_ID": "ayn-thor"}
    control.armada_buttons.SETTINGS = tmp / "etc/buttons.json"
    default = tmp / "default.yaml"
    default.write_text("version: 1\nkind: DeviceProfile\nname: Default\nmapping:\n"
                       "  - name: LeftTop\n    source_event:\n      gamepad:\n        button: LeftTop\n"
                       "    target_events:\n      - gamepad:\n          button: LeftPaddle1\n")
    control.armada_buttons.DEFAULT_PROFILE = default
    profiles = {"/org/shadowblip/InputPlumber/CompositeDevice0": "Default"}
    calls = []

    def busctl(*args, check=True):
        calls.append(args)
        if args[:2] == ("--list", "tree"):
            return "/org/shadowblip/InputPlumber\n" + "\n".join(profiles) + "\n/org/shadowblip/InputPlumber/devices\n"
        if args[0] == "get-property":
            return f's "{profiles[args[2]]}"\n'
        if args[0] == "call" and args[4] == "LoadProfileFromYaml":
            profiles[args[2]] = re.search(r"^name: (.*)$", args[6], re.M).group(1)
        if args[0] == "call" and args[4] == "LoadProfilePath":
            profiles[args[2]] = "Default"
        return ""

    control.busctl = busctl
    state = control.handle_session({"action": "get_buttons"}, Conn(1000))
    assert state["mapping"] == {"topLeft": "Select", "topRight": "Start", "bottomLeft": "Guide", "bottomRight": "QuickAccess"}
    assert state["actions"]["Screenshot"] == "Screenshot"
    control.handle_session({"action": "set_buttons", "mapping": {"bottomRight": "Screenshot"}}, Conn(1000))
    assert json.loads(control.armada_buttons.SETTINGS.read_text())["bottomRight"] == "Screenshot"
    loaded = [c for c in calls if c[0] == "call"]
    assert len(loaded) == 1 and loaded[0][4] == "LoadProfileFromYaml"
    assert "button: QuickAccess" in loaded[0][6] and "button: RightBumper" in loaded[0][6]
    assert "LeftPaddle1" in loaded[0][6]
    control.ensure_buttons()
    assert len([c for c in calls if c[0] == "call"]) == 1
    profiles["/org/shadowblip/InputPlumber/CompositeDevice0"] = "Default"
    control.ensure_buttons()
    assert len([c for c in calls if c[0] == "call"]) == 2
    # A second remap replaces the first.
    control.handle_session({"action": "set_buttons", "mapping": {"bottomRight": "Screenshot", "topLeft": "Guide"}}, Conn(1000))
    loaded = [c for c in calls if c[0] == "call"]
    assert len(loaded) == 3 and "button: Select" in loaded[-1][6].split("Armada Select")[1]
    control.handle_session({"action": "set_buttons", "mapping": {}}, Conn(1000))
    assert [c for c in calls if c[0] == "call"][-1][4] == "LoadProfilePath"
    assert "invalid" in refused({"action": "set_buttons", "mapping": {"bottomRight": "rm -rf"}})
    assert "invalid" in refused({"action": "set_buttons", "mapping": {"middle": "Guide"}})

    # Game settings: whitelisted keys with checked values, written like Armada Control's.
    tweaks_factory = tmp / "share/game-tweaks.json"
    tweaks_factory.parent.mkdir()
    tweaks_factory.write_text(json.dumps({"global": {"fexProfile": "default", "nice": 0}}))
    control.armada_game_tweaks.DEFAULTS_CONFIG = tweaks_factory
    control.armada_game_tweaks.OVERRIDES_CONFIG = tmp / "etc/game-tweaks.json"
    control.CONFIG_PATHS["tweaks"] = control.armada_game_tweaks.OVERRIDES_CONFIG
    fex = tmp / "share/fex-profiles.json"
    fex.write_text(json.dumps({"profiles": {"default": {"config": {}}, "fast": {"config": {}}}}))
    control.FEX_PROFILES_PATH = fex
    refreshed = []
    control.PERF = type("Perf", (), {"refresh": lambda self, keep_override=False: refreshed.append(keep_override)})()
    control.armada_perf.online_cpus = lambda: list(range(8))
    control.armada_perf.device_env = lambda: {"ARMADA_BIG_CORES": "3-7"}

    def tweak(*changes):
        return control.handle_session({"action": "patch_tweaks", "changes": list(changes)}, Conn(1000))

    tweak({"path": ["global", "fexProfile"], "value": "fast"},
          {"path": ["games", "252950", "name"], "value": "Rocket League"},
          {"path": ["games", "252950", "fexConfig"], "value": {"TSOEnabled": "0", "Multiblock": "1"}},
          {"path": ["games", "252950", "cores"], "value": "big"},
          {"path": ["games", "252950", "nice"], "value": -5},
          {"path": ["games", "252950", "thunks"], "value": {"Vulkan": True, "GL": False}},
          {"path": ["games", "252950", "env"], "value": {"DXVK_HUD": "fps", "MANGOHUD": None}})
    stored = json.loads(control.CONFIG_PATHS["tweaks"].read_text())
    assert stored["global"] == {"fexProfile": "fast"}, stored
    assert stored["games"]["252950"]["cores"] == "big" and stored["games"]["252950"]["nice"] == -5
    assert refreshed == [True]
    # Back to the factory value: removed from /etc, not stored.
    tweak({"path": ["global", "fexProfile"], "value": "default"}, {"path": ["games", "252950", "nice"], "remove": True})
    stored = json.loads(control.CONFIG_PATHS["tweaks"].read_text())
    assert stored["global"] == {} and "nice" not in stored["games"]["252950"], stored
    tweak({"path": ["games", "252950"], "remove": True})
    assert json.loads(control.CONFIG_PATHS["tweaks"].read_text())["games"] == {}
    before = control.CONFIG_PATHS["tweaks"].read_text()
    for bad in ({"path": ["global", "fexProfile"], "value": "turbo"},
                {"path": ["global", "steamCompatTool"], "value": "proton"},
                {"path": ["global", "enabled"], "value": False},
                {"path": ["games", "1", "gamescopeVulkanRealtime"], "value": True},
                {"path": ["games", "x", "nice"], "value": 1},
                {"path": ["games", "1", "nice"], "value": -21},
                {"path": ["games", "1", "nice"], "value": True},
                {"path": ["games", "1", "cores"], "value": "99"},
                {"path": ["games", "1", "scheduler"], "value": "bfs"},
                {"path": ["games", "1", "fexConfig"], "value": {"TSOEnabled": "yes"}},
                {"path": ["games", "1", "env"], "value": {"BAD NAME": "1"}},
                {"path": ["games", "1", "turnipDriver"], "value": "../../lib"},
                {"path": ["global"], "value": {}}):
        refused({"action": "patch_tweaks", "changes": [{"path": ["games", "1", "nice"], "value": 3}, bad]})
    assert control.CONFIG_PATHS["tweaks"].read_text() == before, "a refused patch wrote part of itself"
    refused({"action": "patch_tweaks", "changes": []})

    # Profile limits: only steps the hardware has, then powerd reloads the file.
    cpufreq = tmp / "cpufreq"
    for policy, steps in (("0", "300000 1000000 2000000"), ("3", "500000 2000000 2800000")):
        (cpufreq / f"policy{policy}").mkdir(parents=True)
        (cpufreq / f"policy{policy}/scaling_available_frequencies").write_text(steps + "\n")
    (cpufreq / "policy0/scaling_available_governors").write_text("userspace schedutil performance\n")
    devfreq = tmp / "devfreq/3d00000.gpu"
    devfreq.mkdir(parents=True)
    (devfreq / "available_frequencies").write_text("680000000 220000000 401000000\n")
    control.CPUFREQ_ROOT = cpufreq
    control.DEVFREQ_ROOT = tmp / "devfreq"
    control.device_env = lambda: {"ARMADA_DEVICE_ID": "ayn-thor", "ARMADA_SOC_CLASS": "SM8550"}
    reloads = len(commands)
    control.handle_session({"action": "set_profile_limits", "profile": "balanced", "governor": "performance",
                            "cpuMaxKhz": {"0": 1000000, "3": 2000000}, "gpuMaxMhz": 401, "gpuMinMhz": 220}, Conn(1000))
    saved = configparser.ConfigParser(interpolation=None)
    saved.read(local)
    section = saved["profile.balanced"]
    assert section["cpu_governor"] == "performance" and section["cpu_underclock"] == "custom"
    assert section["cpu_max_policy0"] == "1000000" and section["cpu_max_policy3"] == "2000000"
    assert section["gpu_max_mhz"] == "401" and "gpu_max" not in section and "cpu_max" not in section
    assert len(commands) == reloads + 1
    control.handle_session({"action": "set_profile_limits", "profile": "balanced", "underclock": "small"}, Conn(1000))
    saved = configparser.ConfigParser(interpolation=None)
    saved.read(local)
    assert saved["profile.balanced"]["cpu_underclock"] == "small"
    assert not [k for k in saved["profile.balanced"] if k.startswith("cpu_max_policy")]
    for bad in ({"governor": "userspace"}, {"cpuMaxKhz": {"0": 1234}}, {"cpuMaxKhz": {"9": 300000}},
                {"gpuMaxMhz": 500}, {"underclock": "huge"}, {"gpuMinMhz": 680, "gpuMaxMhz": 220}):
        refused(dict({"action": "set_profile_limits", "profile": "balanced"}, **bad))
    refused({"action": "set_profile_limits", "profile": "turbo", "governor": "performance"})
    # A file powerd refuses is put back.
    good = local.read_text()

    def failing_reload(command, timeout=20):
        raise RuntimeError("powerd refused")
    control.run = failing_reload
    try:
        control.handle_session({"action": "set_profile_limits", "profile": "eco", "gpuMaxMhz": 680}, Conn(1000))
        raise AssertionError("reload failure ignored")
    except RuntimeError:
        pass
    assert local.read_text() == good
    control.run = lambda command, timeout=20: commands.append(command)

    control.handle_session({"action": "set_charging_fan_pwm", "pwm": 64}, Conn(1000))
    saved = configparser.ConfigParser(interpolation=None)
    saved.read(local)
    assert saved["fan"]["charging_pwm"] == "64"
    refused({"action": "set_charging_fan_pwm", "pwm": 999})
    refused({"action": "set_charging_fan_pwm", "pwm": True})

    # Overclocking: clocks above stock only in the Overclocked profile, and only where offered.
    (devfreq / "available_frequencies").write_text("680000000 220000000 401000000 719000000 794000000\n")
    stock_env = {"ARMADA_DEVICE_ID": "ayn-thor", "ARMADA_SOC_CLASS": "SM8550", "ARMADA_GPU_STOCK_MAX_MHZ": "680"}
    control.device_env = lambda: dict(stock_env)
    assert "invalid power profile" in refused({"action": "set_profile_limits", "profile": "overclock", "gpuMaxMhz": 719})
    assert control.handle_session({"action": "get_overclock_tune"}, Conn(1000))["offered"] is False
    assert "no overclock" in refused({"action": "start_overclock_tune"})
    control.device_env = lambda: dict(stock_env, ARMADA_OVERCLOCK="1", ARMADA_GPU_CLOCK_LIMIT_MHZ="692")
    assert "invalid GPU limit" in refused({"action": "set_profile_limits", "profile": "performance", "gpuMaxMhz": 719})
    control.handle_session({"action": "set_profile_limits", "profile": "overclock", "gpuMaxMhz": 794}, Conn(1000))
    saved = configparser.ConfigParser(interpolation=None)
    saved.read(local)
    assert saved["profile.overclock"]["gpu_max_mhz"] == "794"
    control.armada_overclock.STATE_FILE = tmp / "var/overclock.json"
    control.armada_overclock.LOCK_FILE = tmp / "run/overclock-tune.lock"
    starts = []
    control.armada_overclock.Tuner.check = lambda self: "Close the game first."
    state = control.handle_session({"action": "get_overclock_tune"}, Conn(1000))
    assert state["offered"] is True and state["blocked"] == "Close the game first." and state["running"] is False
    assert state["clockLimit"] == {"mhz": 692, "result": "untested"} and state["gain"] is None
    assert "Close the game" in refused({"action": "start_overclock_tune"})
    control.armada_overclock.Tuner.check = lambda self: ""
    control.run = lambda command, timeout=20: starts.append(command)
    control.handle_session({"action": "start_overclock_tune"}, Conn(1000))
    assert starts[-1] == ["/usr/bin/systemctl", "start", "--no-block", "armada-overclock-tune.service"], starts
    control.handle_session({"action": "cancel_overclock_tune"}, Conn(1000))
    assert starts[-1][1:3] == ["stop", "--no-block"]
    control.handle_session({"action": "reset_overclock_tune"}, Conn(1000))
    saved = configparser.ConfigParser(interpolation=None)
    saved.read(local)
    assert "gpu_max_mhz" not in saved["profile.overclock"] if saved.has_section("profile.overclock") else True
    assert starts[-1] == ["/usr/bin/armada-power", "reload"]
    control.run = lambda command, timeout=20: commands.append(command)

    # System toggles reuse the root handlers, with strict types.
    for action in ("set_mtp_enabled", "set_swipe_gestures_enabled", "set_gyro_enabled", "set_bottom_screen_enabled"):
        assert "true or false" in refused({"action": action, "enabled": "yes"}), action
    assert "unknown" not in refused({"action": "set_gyro_orientation", "orientation": "sideways"})
    assert "whole number" in refused({"action": "set_rumble_strength", "strength": "loud"})
    assert "unknown" not in refused({"action": "set_controller_type", "value": "n64"})
    assert "unknown" not in refused({"action": "set_desktop_mode", "value": "kde"})

print("armada-control session test passed")
