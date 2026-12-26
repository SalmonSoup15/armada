#!/usr/bin/env python3
"""Check that the device backend follows changes made elsewhere and that its
own changes land where Steam and Armada Control read them.

Settings that need root go through the real armada-control session handler,
and Steam's side through Armada Control's real bridge module; only hardware
access is stubbed.

Run inside a private session bus:
  dbus-run-session -- python3 tools/dashboard/sync_test.py
The system Python must have PyGObject for the fake powerd.
"""
import importlib.machinery
import importlib.util
import json
import re
import socket
import threading
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[1]
ROOT = pathlib.Path(tempfile.mkdtemp(prefix="armada-dash-"))
os.environ["ARMADA_DASH_BUS"] = "session"
os.environ["ARMADA_DASH_ROOT"] = str(ROOT)
os.environ["ARMADA_SESSION_SOCKET"] = str(ROOT / "run/armada/session.sock")
sys.path.insert(0, str(REPO / "system_files/usr/lib/armada"))

from PySide6.QtCore import QPoint, QPointF  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQuick import QQuickWindow  # noqa: E402
from PySide6.QtQml import QQmlApplicationEngine  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
import shiboken6  # noqa: E402

from armada_dashboard.__main__ import load  # noqa: E402

failures = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f" ({detail})" if detail else ""), flush=True)
    if not ok:
        failures.append(name)


def put(path, text):
    real = ROOT / path.lstrip("/")
    real.parent.mkdir(parents=True, exist_ok=True)
    tmp = real.with_name("." + real.name + ".tmp")
    tmp.write_text(text)
    os.replace(tmp, real)


def gdbus(*args):
    return subprocess.run(["gdbus", "call", "--session", "--dest", "org.armada.Power",
                           "--object-path", "/org/armada/Power", *args],
                          capture_output=True, text=True, timeout=5).stdout.strip()


STEAM_PROFILE = "com.steampowered.SteamOSManager1.PerformanceProfile1"


def external_set(prop, sig, value, iface="org.armada.Power1"):
    gdbus("--method", "org.freedesktop.DBus.Properties.Set", iface, prop, f"<{value!r}>"
          if sig == "s" else f"<uint32 {value}>")


def wait_for(backend, prop, want, timeout=3000):
    waited = 0
    while waited < timeout:
        if backend.property(prop) == want:
            return True
        QTest.qWait(50)
        waited += 50
    return False


def load_script(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


CONTROL = {}


def start_session_daemon():
    control = load_script("armada_control_service", REPO / "system_files/usr/libexec/armada/armada-control")
    CONTROL["module"] = control
    control.armada_overclock.STATE_FILE = ROOT / "var/lib/armada/overclock.json"
    # tmpfiles creates it on a device, and the dashboard only watches existing directories.
    (ROOT / "var/lib/armada").mkdir(parents=True, exist_ok=True)
    control.armada_overclock.LOCK_FILE = ROOT / "run/armada/overclock-tune.lock"
    etc = ROOT / "etc/armada"
    control.CONFIG_PATHS["power"] = etc / "power-profiles.conf"
    control.POWER_FACTORY_PATH = ROOT / "usr/share/armada/power-profiles.conf"
    control.BOTTOM_SCREEN_BRIGHTNESS_PATH = etc / "bottom-screen-brightness"
    control.BOTTOM_SCREEN_BRIGHTNESS_SYNC_PATH = etc / "bottom-screen-brightness-sync"
    control.replay_steam_backlight_request = lambda: None
    control.restore_bottom_screen_brightness = lambda path=None: None
    control.secondary_backlight = lambda env=None: ROOT
    control.BOTTOM_SHELL_PATH = etc / "bottom-shell"
    control.STEAM_REQUESTS_PATH = ROOT / "run/armada/steam-requests.json"
    control.STEAM_KEYBOARD_PATH = ROOT / "run/armada/steam-keyboard.json"
    control.VELA_REQUESTS_PATH = ROOT / "run/armada/vela-requests.json"
    control.RECORDING_REQUESTS_PATH = ROOT / "run/armada/recording-requests.json"
    control.armada_buttons.SETTINGS = etc / "buttons.json"
    control.armada_buttons.DEFAULT_PROFILE = ROOT / "default.yaml"
    control.device_env = lambda: {"ARMADA_DEVICE_ID": "ayn-thor", "ARMADA_SOC_CLASS": "SM8550"}
    control.armada_game_tweaks.DEFAULTS_CONFIG = ROOT / "usr/share/armada/game-tweaks.json"
    control.armada_game_tweaks.OVERRIDES_CONFIG = etc / "game-tweaks.json"
    control.CONFIG_PATHS["tweaks"] = etc / "game-tweaks.json"
    control.FEX_PROFILES_PATH = ROOT / "usr/share/armada/fex-profiles.json"
    control.CPUFREQ_ROOT = ROOT / "sys/devices/system/cpu/cpufreq"
    control.DEVFREQ_ROOT = ROOT / "sys/class/devfreq"
    control.GYRO_CONFIG = etc / "gyro.conf"
    control.RUMBLE_CONFIG = etc / "rumble.conf"
    control.rumble_supported = lambda: True
    control.unit_active = lambda unit: False
    control.SSC_DATA = ROOT / "usr/share/armada/ssc"
    control.armada_perf.online_cpus = lambda: list(range(8))
    control.armada_perf.device_env = lambda: {"ARMADA_BIG_CORES": "3-6", "ARMADA_PRIME_CORES": "7"}
    control.PERF = type("Perf", (), {"refresh": lambda self, keep_override=False: None,
                                     "reapply": lambda self: {"ok": True}})()
    control.apply_bottom_screen_brightness = lambda value: value
    control.rgb_supported = lambda: True
    control.run = lambda command, timeout=20: None
    control.session_systemctl = lambda *args, **kwargs: subprocess.CompletedProcess(args, 1)

    def run_rgb(command):
        # What armada-rgb saves for "set --key value ...".
        saved = json.loads((etc / "rgb.json").read_text())
        names = {"enabled": "enabled", "link-brightness": "linkBrightness", "max-brightness": "maxBrightness",
                 "color": "color", "saturation": "saturation", "brightness": "brightness"}
        for flag, value in zip(command[1::2], command[2::2]):
            key = names[flag.lstrip("-")]
            saved[key] = value == "true" if value in ("true", "false") else value if key == "color" else int(value)
        put("/etc/armada/rgb.json", json.dumps(saved))
        return saved

    control.run_rgb = run_rgb
    profiles = {"/org/shadowblip/InputPlumber/CompositeDevice0": "Default"}

    def busctl(*args, check=True):
        if args[:2] == ("--list", "tree"):
            return "\n".join(profiles) + "\n"
        if args[0] == "get-property":
            return f's "{profiles[args[2]]}"\n'
        if args[0] == "call":
            profiles[args[2]] = (re.search(r"^name: (.*)$", args[6], re.M).group(1)
                                 if args[4] == "LoadProfileFromYaml" else "Default")
        return ""

    control.busctl = busctl
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(os.environ["ARMADA_SESSION_SOCKET"])
    server.listen(8)

    def serve():
        while True:
            conn, _ = server.accept()
            control.serve_client(conn, control.handle_session)

    threading.Thread(target=serve, daemon=True).start()
    return profiles


def main():
    (ROOT / "usr/share/armada").mkdir(parents=True)
    shutil.copy(REPO / "system_files/usr/share/armada/power-profiles.conf",
                ROOT / "usr/share/armada/power-profiles.conf")
    put("/etc/armada/rgb.json", json.dumps({"version": 1, "enabled": False, "brightness": 25,
                                            "color": "FFFFFF", "saturation": 100}))
    put("/etc/armada/bottom-screen-brightness", "55\n")
    put("/run/armada/perf-state.json", "{}")
    put("/default.yaml", "version: 1\nkind: DeviceProfile\nname: Default\nmapping: []\n")
    steam = load_script("armada_steam_bridge", REPO / "decky/armada-control/py_modules/armada_control/steam_bridge.py")
    steam.STATE_PATH = ROOT / "run/armada/steam-state.json"
    steam.REQUESTS_PATH = ROOT / "run/armada/steam-requests.json"
    steam.supported = lambda: True
    steam.KEYBOARD_PATH = ROOT / "run/armada/steam-keyboard.json"
    steam.VELA_REQUESTS_PATH = ROOT / "run/armada/vela-requests.json"
    steam.VELA_STATE_PATH = ROOT / "run/armada/vela-state.json"
    steam.RECORDING_REQUESTS_PATH = ROOT / "run/armada/recording-requests.json"
    steam.RECORDING_STATE_PATH = ROOT / "run/armada/recording-state.json"
    steam.exchange(70)
    inputplumber = start_session_daemon()
    steps = [220, 285, 350, 401, 492, 545, 599, 615, 680]
    for policy, cpus, khz in (("0", "0 1 2", "307200 1555200 2016000"), ("3", "3 4 5 6", "499200 2054400 2803200"),
                              ("7", "7", "595200 2496000 3187200")):
        put(f"/sys/devices/system/cpu/cpufreq/policy{policy}/scaling_available_frequencies", khz + "\n")
        put(f"/sys/devices/system/cpu/cpufreq/policy{policy}/related_cpus", cpus + "\n")
        put(f"/sys/devices/system/cpu/cpufreq/policy{policy}/scaling_cur_freq", khz.split()[1] + "\n")
    put("/sys/devices/system/cpu/cpufreq/policy0/scaling_available_governors", "userspace schedutil performance powersave\n")
    for name in ("game-tweaks.json", "fex-profiles.json"):
        shutil.copy(REPO / "system_files/usr/share/armada" / name, ROOT / "usr/share/armada" / name)
    (ROOT / "usr/share/armada/ssc/ayn-thor").mkdir(parents=True)
    put("/sys/class/devfreq/3d00000.gpu/available_frequencies", " ".join(str(m * 1000000) for m in steps) + "\n")
    put("/sys/class/devfreq/3d00000.gpu/cur_freq", "492000000\n")
    stub = ROOT / "device-env"
    stub.write_text("#!/bin/sh\necho ARMADA_DEVICE_NAME=\"'AYN Thor'\"\necho ARMADA_SOC_CLASS=SM8550\n"
                    "echo ARMADA_LITTLE_CORES=0-2\necho ARMADA_BIG_CORES=3-6\necho ARMADA_PRIME_CORES=7\n"
                    "echo ARMADA_DEVICE_TAGS=ayn,ayn-thor,SM8550,dual-screen,rgb\n")
    stub.chmod(0o755)
    os.environ["ARMADA_DEVICE_ENV"] = str(stub)

    powerd = subprocess.Popen(["/usr/bin/python3", str(HERE / "fake_powerd.py"),
                               str(REPO / "system_files/usr/libexec/armada/armada-powerd")],
                              stdout=subprocess.PIPE, text=True)
    powerd.stdout.readline()

    app = QGuiApplication(sys.argv[:1])
    engine = QQmlApplicationEngine()
    _root, backend = load(engine, mock=False)
    win = shiboken6.wrapInstance(shiboken6.getCppPointer(_root)[0], QQuickWindow)
    if not isinstance(win, QQuickWindow):
        ptr = shiboken6.getCppPointer(_root)[0]
        shiboken6.invalidate(_root)
        win = shiboken6.wrapInstance(ptr, QQuickWindow)
    win.show()
    QTest.qWaitForWindowExposed(win)
    touch = QTest.createTouchDevice()
    QTest.qWait(300)

    def item(name):
        # Dialogs keep hidden copies of some controls.
        hidden = None
        stack = [win.contentItem()]
        while stack:
            it = stack.pop()
            if it.objectName() == name:
                if it.isVisible():
                    return it
                hidden = hidden or it
            stack.extend(it.childItems())
        if hidden is None:
            raise LookupError(name)
        return hidden

    def at(it, fx, fy=0.5):
        p = it.mapToScene(QPointF(it.width() * fx, it.height() * fy))
        return QPoint(round(p.x()), round(p.y()))

    def drag(a, b, steps=10):
        QTest.touchEvent(win, touch).press(0, a).commit()
        QTest.qWait(20)
        for i in range(1, steps + 1):
            QTest.touchEvent(win, touch).move(0, QPoint(a.x() + (b.x() - a.x()) * i // steps, a.y())).commit()
            QTest.qWait(16)
        QTest.touchEvent(win, touch).release(0, b).commit()
        QTest.qWait(500)

    check("reads device-env", backend.property("deviceName") == "AYN Thor"
          and backend.property("socName") == "Snapdragon 8 Gen 2", backend.property("socName"))
    check("reads profile from powerd", backend.property("profile") == "balanced")
    curves = backend.property("fanCurves")
    curves = curves.toVariant() if hasattr(curves, "toVariant") else curves
    check("reads fan curves from power-profiles.conf", sorted(curves) == ["aggressive", "moderate", "relaxed"],
          ",".join(sorted(curves)))
    check("profile's fan curve", backend.property("fanCurve") == "moderate")

    win.setProperty("currentIndex", 1)
    QTest.qWait(500)
    external_set("PerformanceProfile", "s", "Performance", STEAM_PROFILE)
    check("follows a profile set through steamos-manager's interface", wait_for(backend, "profile", "performance"))
    check("fan curve follows the profile", backend.property("fanCurve") == "aggressive")
    check("the profile switcher on screen moves too", item("segments-profile").property("currentIndex") == 2)

    external_set("CpuScalingGovernor", "s", "schedutil")
    check("follows a governor change", wait_for(backend, "cpuGovernor", "schedutil"))

    backend.setProfile("eco")
    check("dashboard profile change reaches powerd", "'Eco'" in gdbus(
        "--method", "org.freedesktop.DBus.Properties.Get", "org.armada.Power1", "Profile"))
    check("and comes back to the dashboard", wait_for(backend, "profile", "eco"))

    backend.setGpuLevel("manual")
    check("dashboard GPU level reaches powerd", wait_for(backend, "gpuLevel", "manual"))
    QTest.qWait(500)

    gpu = item("slider-gpu")
    flick = gpu.parentItem()
    while flick is not None and "Flickable" not in flick.metaObject().className():
        flick = flick.parentItem()
    flick.setProperty("contentY", max(0, flick.property("contentHeight") - flick.height()))
    QTest.qWait(300)
    slider = next(c for c in gpu.childItems() if c.property("pressed") is not None)
    start = slider.property("value")
    drag(at(slider, 0.97), at(slider, 0.6))
    check("GPU clock slider drag reaches powerd", backend.property("manualGpuClock") in (492, 545, 599)
          and abs(slider.property("value") - steps.index(backend.property("manualGpuClock"))) < 0.01,
          f"{backend.property('manualGpuClock')} MHz, handle {start} -> {slider.property('value')}")
    drag(at(slider, 0.6), at(slider, 0.01))
    clock = backend.property("manualGpuClock")
    check("after refused clocks the slider shows what powerd holds", clock >= 300
          and abs(slider.property("value") - steps.index(clock)) < 0.01,
          f"powerd {clock} MHz, handle {slider.property('value')}")

    start = backend.property("temperature")
    QTest.qWait(2200)
    check("follows powerd fan telemetry", backend.property("temperature") > start,
          f"{start} -> {backend.property('temperature')}")

    put("/etc/armada/rgb.json", json.dumps({"version": 1, "enabled": True, "brightness": 60,
                                            "color": "ff8a00", "saturation": 90}))
    check("follows lighting saved by Armada Control", wait_for(backend, "ledColor", "FF8A00")
          and backend.property("ledEnabled") and backend.property("ledBrightness") == 60)

    put("/etc/armada/bottom-screen-brightness", "30\n")
    check("follows bottom brightness saved by Armada Control", wait_for(backend, "bottomBrightness", 30))

    put("/etc/armada/power-profiles.conf", "[profile.eco]\nfan_curve=aggressive\n")
    check("follows a fan curve edit in Armada Control", wait_for(backend, "fanCurve", "aggressive"))

    game = subprocess.Popen(["sleep", "30"])
    put(os.path.expanduser("~") + "/.local/share/Steam/steamapps/appmanifest_252950.acf",
        '"AppState"\n{\n\t"appid"\t\t"252950"\n\t"name"\t\t"Rocket League"\n}\n')
    put("/run/armada/perf-state.json", json.dumps({"override": {"appid": 252950, "pid": game.pid}}))
    check("shows the game the session daemon recorded", wait_for(backend, "gameName", "Rocket League"))
    game.kill()
    game.wait()
    check("clears it when the game exits", wait_for(backend, "gameName", "", timeout=4000))

    check("root-owned controls are writable through the session socket", backend.property("ledWritable")
          and backend.property("fanCurveWritable") and backend.property("bottomBrightnessWritable"))

    backend.setLed({"color": "34C759", "brightness": 45})
    check("dashboard lighting lands in Armada Control's file", wait_for(backend, "ledColor", "34C759")
          and json.loads((ROOT / "etc/armada/rgb.json").read_text())["brightness"] == 45)

    backend.setBottomBrightness(42)
    check("dashboard bottom brightness is saved for Armada Control", wait_for(backend, "bottomBrightness", 42)
          and (ROOT / "etc/armada/bottom-screen-brightness").read_text() == "42\n")

    current = backend.property("profile")
    backend.setFanCurve("relaxed")
    check("dashboard fan curve lands in power-profiles.conf", wait_for(backend, "fanCurve", "relaxed")
          and f"[profile.{current}]" in (ROOT / "etc/armada/power-profiles.conf").read_text())

    put("/etc/armada/power-profiles.conf", f"[profile.{current}]\nfan_curve = 92:255,70:120,0:51\n")
    check("shows a profile's own inline fan curve", wait_for(backend, "fanCurve", f"custom-{current}"))

    check("shows Steam's top screen brightness", backend.property("brightnessAvailable")
          and backend.property("brightness") == 70)
    backend.setBrightness(35)
    request = None
    for _ in range(60):
        QTest.qWait(50)
        request = steam.exchange(70)["brightness"]
        if request is not None:
            break
    check("dashboard top brightness reaches Steam", request == 35, f"request {request}")
    steam.exchange(35)
    check("and Steam's new value comes back", wait_for(backend, "brightness", 35))
    steam.exchange(80)
    check("follows a brightness change made in Steam", wait_for(backend, "brightness", 80))

    check("button remap is offered for the Thor", wait_for(backend, "buttonsAvailable", True))
    win.setProperty("currentIndex", 6)
    QTest.qWait(700)

    def tap(it):
        point = at(it, 0.5)
        QTest.touchEvent(win, touch).press(0, point).commit()
        QTest.qWait(30)
        QTest.touchEvent(win, touch).release(0, point).commit()
        QTest.qWait(600)

    tap(item("category-screens"))
    tap(item("corner-bottomRight"))
    tap(item("action-Screenshot"))
    for _ in range(60):
        mapping = backend.property("buttonMapping")
        mapping = mapping.toVariant() if hasattr(mapping, "toVariant") else mapping
        if mapping.get("bottomRight") == "Screenshot":
            break
        QTest.qWait(50)
    saved = json.loads((ROOT / "etc/armada/buttons.json").read_text())
    check("remapping a corner on screen loads it into InputPlumber", mapping.get("bottomRight") == "Screenshot"
          and saved["bottomRight"] == "Screenshot"
          and all(v.startswith("Armada Buttons") for v in inputplumber.values()), str(mapping))
    backend.resetButtons()
    for _ in range(60):
        QTest.qWait(50)
        if set(inputplumber.values()) == {"Default"}:
            break
    check("reset puts InputPlumber's default profile back", set(inputplumber.values()) == {"Default"})

    backend.setBottomShell("plasma")
    check("bottom screen app choice is saved", wait_for(backend, "bottomShell", "plasma")
          and (ROOT / "etc/armada/bottom-shell").read_text() == "plasma\n")

    # Everything else Armada Control sets, through the same files and daemon actions.
    def var(name):
        value = backend.property(name)
        return value.toVariant() if hasattr(value, "toVariant") else value

    info = var("profileInfo")
    check("a profile's CPU limit is its underclock cap", info["performance"]["cpuMax"] == 1
          and info["balanced"]["cpuMax"] < 1 and info["eco"]["cpuMax"] <= info["balanced"]["cpuMax"],
          str({k: v["cpuMax"] for k, v in info.items()}))

    def wait_var(name, test, timeout=3000):
        waited = 0
        while waited < timeout:
            try:
                if test(var(name)):
                    return True
            except (KeyError, TypeError, AttributeError):
                pass
            QTest.qWait(50)
            waited += 50
        return False

    def wait_file(path, text, timeout=3000):
        waited = 0
        while waited < timeout:
            if path.exists() and text in path.read_text():
                return True
            QTest.qWait(50)
            waited += 50
        return False

    opts = var("options")
    check("offers Armada Control's FEX presets, core sets and frequency steps",
          [p["id"] for p in opts["fexProfiles"]] == ["default", "fast", "compatible"]
          and opts["corePresets"] == ["all", "big", "prime", "little"]
          and [p["label"] for p in opts["power"]["cpuPolicies"]] == ["Little (CPU 0-2)", "Big (CPU 3-6)", "Prime (CPU 7)"]
          and opts["power"]["gpuMhz"] == steps and "userspace" not in opts["power"]["governors"],
          json.dumps({k: opts[k] for k in ("fexProfiles", "power")})[:900])

    tweaks_file = ROOT / "etc/armada/game-tweaks.json"
    backend.setTweak("global", "fexProfile", "fast")
    backend.setTweak("252950", "cores", "big")
    check("dashboard game settings land in game-tweaks.json",
          wait_var("tweaks", lambda t: t["global"]["fexProfile"] == "fast" and t["games"]["252950"]["cores"] == "big")
          and json.loads(tweaks_file.read_text())["games"]["252950"]["cores"] == "big")
    put("/etc/armada/game-tweaks.json", json.dumps({"global": {}, "games": {"252950": {"fexProfile": "compatible"}}}))
    check("follows game settings changed in Armada Control",
          wait_var("tweaks", lambda t: t["games"]["252950"].get("fexProfile") == "compatible"
                   and t["global"]["fexProfile"] == "default"))
    backend.clearTweak("252950", "fexProfile")
    check("Inherit removes the game's own value",
          wait_var("tweaks", lambda t: "fexProfile" not in t["games"].get("252950", {})))

    power_file = ROOT / "etc/armada/power-profiles.conf"
    backend.setProfileLimits("balanced", {"gpuMaxMhz": 401, "cpuMaxKhz": {"3": 2054400}})
    check("dashboard profile limits land in power-profiles.conf",
          wait_var("powerLimits", lambda l: l["balanced"]["gpuMaxMhz"] == 401 and l["balanced"]["cpuMaxKhz"]["3"] == 2054400
                   and l["balanced"]["underclock"] == "custom")
          and "gpu_max_mhz = 401" in power_file.read_text())
    backend.setChargingFan(25)
    check("charging fan minimum is saved", wait_file(power_file, "charging_pwm = 64")
          and wait_var("chargingFanPercent", lambda v: v == 25), power_file.read_text())

    check("reads the gyro through the daemon", wait_var("system", lambda s: s["gyroSupported"] is True))
    backend.setSystem("gyro", False)
    gyro_file = ROOT / "etc/armada/gyro.conf"
    check("dashboard gyro switch writes gyro.conf",
          wait_file(gyro_file, "ARMADA_GYRO=0") and wait_var("system", lambda s: s["gyro"] is False))
    put("/etc/armada/gyro.conf", "ARMADA_GYRO=1\n")
    check("follows the gyro switched in Armada Control", wait_var("system", lambda s: s["gyro"] is True))

    check("reads vibration strength through the daemon",
          wait_var("system", lambda s: s.get("rumbleSupported") is True and s.get("rumble") == 100))
    backend.setSystem("rumble", 40)
    rumble_file = ROOT / "etc/armada/rumble.conf"
    check("dashboard vibration slider writes rumble.conf",
          wait_file(rumble_file, "INPUTPLUMBER_FF_INTENSITY=0.4") and wait_var("system", lambda s: s["rumble"] == 40))
    put("/etc/armada/rumble.conf", "INPUTPLUMBER_FF_INTENSITY=0.75\n")
    check("follows vibration strength changed in Armada Control", wait_var("system", lambda s: s["rumble"] == 75))

    win.setProperty("currentIndex", 6)
    QTest.qWait(700)
    tap(item("category-profiles"))
    check("settings categories switch by touch", item("settings-page").property("category") == "profiles")

    # Overclock tuning: offered where the device opts in, started through the daemon,
    # and followed through the state file the tuner writes.
    control = CONTROL["module"]
    env = control.device_env()
    control.device_env = lambda: dict(env, ARMADA_OVERCLOCK="1", ARMADA_GPU_STOCK_MAX_MHZ="615",
                                      ARMADA_GPU_CLOCK_LIMIT_MHZ="680")
    backend.loadOverclock()
    check("overclock tuning is offered, with the daemon's reason it cannot start",
          wait_var("overclock", lambda o: o["offered"] is True and "not installed" in o["blocked"]))
    started = []
    control.armada_overclock.Tuner.check = lambda self: ""
    control.run = lambda command, timeout=20: started.append(command)
    backend.startOverclockTune()
    waited = 0
    while not started and waited < 3000:
        QTest.qWait(50)
        waited += 50
    check("dashboard starts the tuning service", started[:1] == [["/usr/bin/systemctl", "start", "--no-block",
                                                                 "armada-overclock-tune.service"]], str(started))
    put("/var/lib/armada/overclock.json", json.dumps({"status": "passed", "stockGpuMhz": 615, "message": "GPU 680 MHz",
                                                      "gpu": [{"mhz": 680, "result": "pass", "detail": ""}],
                                                      "clockLimit": {"mhz": 680, "result": "blocked"},
                                                      "voltage": {"available": True, "mhz": 680, "stockLevel": 224,
                                                                  "steps": [{"level": 192, "result": "pass", "detail": ""}]},
                                                      "gain": {"gpu": 1.8, "cpu": None},
                                                      "result": {"gpuMaxMhz": 680, "gpuLevel": 192, "voltageSteps": 1,
                                                                 "cpuBoost": False}}))
    check("follows the tuner's results", wait_var("overclock", lambda o: o["status"] == "passed"
                                                  and o["result"]["gpuMaxMhz"] == 680 and o["gain"]["gpu"] == 1.8
                                                  and o["voltage"]["steps"][0]["level"] == 192), str(var("overclock")))
    control.run = lambda command, timeout=20: None

    prefs = ROOT / backend.property("prefsFile").lstrip("/")
    prefs.parent.mkdir(parents=True, exist_ok=True)
    prefs.write_text(json.dumps({"dimSeconds": 60, "clock24": True}))
    check("dashboard follows its own settings when Steam changes them", wait_for(backend, "dimSeconds", 60)
          and wait_for(backend, "clock24", True))
    prefs.unlink()

    check("brightness sync is on by default, as in Armada Control", backend.property("brightnessSync"))
    sync_file = ROOT / "etc/armada/bottom-screen-brightness-sync"
    backend.setBrightnessSync(False)
    check("dashboard turns brightness sync off through the daemon", wait_file(sync_file, "0")
          and wait_for(backend, "brightnessSync", False))
    put("/etc/armada/bottom-screen-brightness-sync", "1\n")
    check("follows brightness sync switched in Armada Control", wait_for(backend, "brightnessSync", True))

    # Steam's keyboard, through Armada Control's bridge and the session daemon
    def steam_reply(keyboard, want, timeout=3000):
        reply, waited = None, 0
        while waited < timeout:
            reply = steam.exchange(80, keyboard)
            if want(reply["keyboard"]):
                return True
            QTest.qWait(50)
            waited += 50
        return False

    sent = []
    engine_bridge = engine.bridge.input
    engine_bridge.available = lambda: True
    engine_bridge.open = lambda: None
    engine_bridge.key = lambda code, down: sent.append((code, down))
    win.setProperty("currentIndex", 1)
    backend.setProperty("inputAvailable", True)
    check("dashboard claims Steam's keyboard", steam_reply(False, lambda k: k["claimed"]))
    steam.exchange(80, True)
    check("a text field in Steam opens the keyboard tab", wait_for(win, "currentIndex", 5))
    QTest.qWait(500)
    tap(item("key-h"))
    check("keys reach the virtual keyboard", sent == [(35, True), (35, False)], str(sent))
    tap(item("key-enter"))
    check("Enter is handed to Steam once", steam_reply(True, lambda k: k["command"] == "enter")
          and steam.exchange(80, True)["keyboard"]["command"] is None)
    tap(item("key-hide"))
    check("the hide key asks Steam to close", steam_reply(True, lambda k: k["command"] == "close"))
    steam.exchange(80, False)
    check("closing returns to the earlier tab", wait_for(win, "currentIndex", 1))
    backend.setPref("autoKeyboard", False)
    check("switching it off gives Steam its keyboard back", steam_reply(False, lambda k: not k["claimed"]))
    backend.setPref("autoKeyboard", True)
    steam_reply(False, lambda k: k["claimed"])
    proc, steam.PROC = steam.PROC, ROOT / "no-proc"
    check("a claim ends with its process", not steam.exchange(80, False)["keyboard"]["claimed"])

    # Vela, through the same bridge: only it knows and changes its settings
    vela = backend.property("vela")

    def vela_asked(want, timeout=3000):
        waited = 0
        while waited < timeout:
            asked = steam.exchange(80, False, True)["vela"]
            if want(asked):
                return asked
            QTest.qWait(50)
            waited += 50
        return None

    def vela_says(handled, error=None, **framegen):
        steam.vela_state({"appid": "252950", "handled": handled, "error": error, "blocked": "", "paused": False, "restart": False,
                          "framegen": {"on": False, "mult": 2, "target": 0, "cap": 0, "quality": "quality", "ready": True,
                                       "installed": True, "state": "", "steamLimit": 0, **framegen},
                          "upscale": {"profile": "off", "builtin": True, "ready": True}})

    def shown():
        game = vela.property("game")
        return game.toVariant() if hasattr(game, "toVariant") else game

    def wait_shown(want, timeout=2000):
        waited = 0
        while waited < timeout and not (shown() and want(shown())):
            QTest.qWait(50)
            waited += 50
        return bool(shown()) and want(shown())

    steam.PROC = proc
    game = subprocess.Popen(["sleep", "60"])
    put("/run/armada/perf-state.json", json.dumps({"override": {"appid": 252950, "pid": game.pid}}))
    check("no Vela controls before Vela is installed", wait_for(backend, "gameAppid", "252950") and not item("vela-framegen").isVisible())
    check("Vela is asked about the game on show", vela_asked(lambda v: v["watch"] == "252950"))
    vela_says(0)
    check("the dashboard shows Vela's state", wait_shown(lambda g: g["framegen"]["on"] is False) and item("vela-framegen").isVisible())
    segments = item("vela-framegen")
    flick = segments.parentItem()
    while not flick.inherits("QQuickFlickable"):
        flick = flick.parentItem()
    point = at(segments, 5.5 / 6)
    QTest.touchEvent(win, touch).press(0, point).commit()
    QTest.touchEvent(win, touch).release(0, point).commit()
    vela_says(0)
    QTest.qWait(300)
    check("an older report does not undo a tap", shown()["framegen"]["on"] is True)
    asked = vela_asked(lambda v: v["changes"])
    check("a tap reaches Vela as one change", asked and [c.get("framegen") for c in asked["changes"]] == [{"on": True, "target": 60, "cap": 0}], str(asked))
    check("a change is handed over once", steam.exchange(80, False, True)["vela"]["changes"] == [])
    seq = asked["changes"][0]["seq"]
    vela_says(seq, on=True, target=60, state="active", realFps=40, shownFps=60)
    check("Vela's answer is shown", wait_shown(lambda g: g["framegen"].get("shownFps") == 60))
    vela.setFramegen("252950", {"mult": 4, "target": 0})
    seq = vela_asked(lambda v: v["changes"])["changes"][0]["seq"]
    vela_says(seq, {"seq": seq, "message": "refused"}, on=True, target=60)
    check("a refused change goes back and says why", wait_shown(lambda g: g["framegen"]["target"] == 60) and wait_for(vela, "error", "refused"))
    vela_says(seq, on=True, mult=3)
    check("follows a change made in Vela's panel", wait_shown(lambda g: g["framegen"]["mult"] == 3))
    win.setProperty("currentIndex", 2)
    check("Vela is left alone when its controls are hidden", vela_asked(lambda v: v["watch"] is None))
    game.kill()
    game.wait()

    # Flashback, through Steam's Game Recording
    link = backend.property("recorder")
    win.setProperty("currentIndex", 4)
    thumb = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="

    def steam_records(handled=0, error="", **values):
        steam.recording_state({"available": True, "handled": handled, "error": error, "flashback": False, "seconds": 30, "fps": 30,
                               "quality": "medium", "game": "Rocket League", "since": 0, "saving": False, "saved": 0, "loading": False,
                               "clips": [{"id": "clip_1", "name": "Rocket League", "seconds": 30, "date": 1, "thumb": thumb}], **values})

    def recording_asked():
        for _ in range(60):
            if asked := steam.exchange(80)["recording"]:
                return [{k: v for k, v in c.items() if k != "seq"} for c in asked], asked[-1]["seq"]
            QTest.qWait(50)
        return None, 0

    check("recording waits for Steam", item("flashback-label").property("text") == "Waiting for Steam")
    steam_records()
    check("the page follows Steam", wait_for(link, "available", True) and wait_for(item("flashback-label"), "text", "Flashback is off"))
    check("a clip shows its thumbnail", wait_for(item("thumb-0"), "implicitWidth", 1))
    link.set({"flashback": True})
    QTest.qWait(100)
    steam_records()
    QTest.qWait(200)
    check("an older report does not switch Flashback back off", item("flashback-toggle").property("checked") is True)
    asked, seq = recording_asked()
    check("switching Flashback on reaches Steam", asked == [{"set": {"flashback": True}}], str(asked))
    check("each request is handed over once", steam.exchange(80)["recording"] == [])
    steam_records(seq, flashback=True)
    check("Flashback offers the chosen length", wait_for(item("flashback-label"), "text", "Save last 30 s"))
    QTest.qWait(200)
    QTest.touchEvent(win, touch).press(0, at(item("flashback-save"), 0.5)).commit()
    QTest.touchEvent(win, touch).release(0, at(item("flashback-save"), 0.5)).commit()
    asked, seq = recording_asked()
    check("the big button saves", asked == [{"save": True}], str(asked))
    steam_records(seq, flashback=True, saving=True)
    check("saving shows", wait_for(item("flashback-label"), "text", "Saving..."))
    steam_records(seq, flashback=True, saved=5)
    check("then saved", wait_for(item("flashback-label"), "text", "Saved"))
    steam_records(seq, "Nothing has been recorded yet", flashback=True, saved=5)
    check("a failure says why", wait_for(item("recording-error"), "text", "Nothing has been recorded yet"))
    CONTROL["module"].queue_recording({"save": True})
    check("a screen button saves too", recording_asked()[0] == [{"save": True}])

    battery = "/sys/class/power_supply/battery/"
    for name, value in {"type": "Battery", "capacity": 80, "status": "Discharging", "power_now": 30000000,
                        "current_now": -1100000, "voltage_now": 3900000, "charge_now": 4400000}.items():
        put(battery + name, f"{value}\n")
    check("power draw is what leaves the battery, not the firmware's figure",
          wait_for(backend, "powerDraw", 4.29) and backend.property("batteryMinutesLeft") == 240,
          f'{backend.property("powerDraw")} W, {backend.property("batteryMinutesLeft")} min')

    win.setProperty("blanked", True)
    QTest.qWait(300)
    before = backend.property("tick")
    QTest.qWait(2500)
    asleep = backend.property("tick") - before
    win.setProperty("blanked", False)
    QTest.qWait(300)
    check("nothing is polled behind a dark screen, and waking refreshes at once",
          asleep == 0 and backend.property("tick") > before, f"{asleep} samples while dark")

    grab_dir = os.environ.get("SYNC_GRAB")
    if grab_dir:
        for page in (0, 1, 2):
            win.setProperty("currentIndex", page)
            QTest.qWait(1200)
            win.grabWindow().save(f"{grab_dir}/device-{page}.png")

    powerd.kill()
    shutil.rmtree(ROOT, ignore_errors=True)
    print(f"{len(failures)} failed", flush=True)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
