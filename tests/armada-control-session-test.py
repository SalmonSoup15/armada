#!/usr/bin/env python3
"""armada-control session socket: the settings the session user may change."""
import configparser
import json
import re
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
    for action in ("set_ssh_enabled", "write_config", "set_bottom_screen_enabled", "restart_game_mode"):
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

print("armada-control session test passed")
