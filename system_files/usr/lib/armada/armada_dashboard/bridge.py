"""System access for DeviceBackend.qml: D-Bus, files and live telemetry.

The dashboard keeps no settings of its own. Each value is read from the
place Steam's Quick Access Menu or Armada Control also writes, and every
change is written back there, so all three stay in step.
"""
import glob
import itertools
import json
import os
import queue
import shlex
import socket
import subprocess
import sys
import threading
import time

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

from PySide6.QtCore import QAbstractEventDispatcher, QFileSystemWatcher, QObject, QTimer, Signal, Slot  # noqa: E402

from . import options  # noqa: E402
from .virtual_input import VirtualInput  # noqa: E402

POWER_NAME = "org.armada.Power"
POWER_PATH = "/org/armada/Power"
POWER_IFACE = "org.armada.Power1"
POWER_SIGNATURES = {
    "Profile": "s",
    "GpuPerformanceLevel": "s",
    "CpuScalingGovernor": "s",
    "ManualGpuClock": "u",
}
PROPS_IFACE = "org.freedesktop.DBus.Properties"


def _bus(kind):
    if os.environ.get("ARMADA_DASH_BUS") == "session":
        kind = "session"
    return Gio.bus_get_sync(Gio.BusType.SESSION if kind == "session" else Gio.BusType.SYSTEM, None)


def _plain(value):
    return value.unpack() if isinstance(value, GLib.Variant) else value


SESSION_SOCKET = os.environ.get("ARMADA_SESSION_SOCKET", "/run/armada/session.sock")


def _integral(value):
    # QML numbers arrive as floats; armada-control validates integers.
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, dict):
        return {k: _integral(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_integral(v) for v in value]
    return value


def session_request(action, payload, timeout=30):
    """One request to armada-control's session socket; returns its result."""
    request = dict(_integral(payload or {}), action=action)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(timeout)
        sock.connect(SESSION_SOCKET)
        sock.sendall((json.dumps(request, separators=(",", ":")) + "\n").encode("utf-8"))
        data = b""
        while b"\n" not in data:
            chunk = sock.recv(65536)
            if not chunk:
                break
            data += chunk
    response = json.loads(data.decode("utf-8") or "{}")
    if not response.get("ok"):
        raise RuntimeError(response.get("error") or "request failed")
    return response.get("result")


class Bridge(QObject):
    powerChanged = Signal("QVariantMap")
    sessionDone = Signal(str, bool, "QVariant")
    dbusChanged = Signal(str, str, str, "QVariantMap")
    fileChanged = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.root = os.environ.get("ARMADA_DASH_ROOT", "")
        self.buses = {}
        self.watcher = QFileSystemWatcher(self)
        self.watcher.directoryChanged.connect(self._dir_changed)
        self.watcher.fileChanged.connect(self._file_changed)
        self.watched = {}
        self.mtimes = {}
        self.cpu_prev = None
        self.gpu_prev = None
        self.gpu_fds = []
        self.gpu_scan_at = 0.0
        self.gpu_scanning = False
        self.session_queue = None
        self.input = VirtualInput()
        # Gio delivers D-Bus signals on the GLib main context. Qt runs that
        # context itself only with its GLib event dispatcher.
        dispatcher = QAbstractEventDispatcher.instance()
        if dispatcher is None or "Glib" not in dispatcher.metaObject().className():
            self.pump = QTimer(self)
            self.pump.setInterval(20)
            self.pump.timeout.connect(lambda: GLib.MainContext.default().iteration(False))
            self.pump.start()
        self._subscribe_power()

    def path(self, p):
        return self.root + p if self.root and p.startswith("/") and not p.startswith("/proc") else p

    def bus(self, kind="system"):
        if kind not in self.buses:
            try:
                self.buses[kind] = _bus(kind)
            except GLib.Error:
                self.buses[kind] = None
        return self.buses[kind]

    # armada-powerd, which Steam's performance controls reach through steamos-manager

    def _subscribe_power(self):
        bus = self.bus()
        if bus is None:
            return

        def on_changed(_conn, _sender, _path, _iface, _signal, params):
            iface, changed, _invalidated = params.unpack()
            if iface == POWER_IFACE:
                self.powerChanged.emit({k: _plain(v) for k, v in changed.items()})

        bus.signal_subscribe(POWER_NAME, PROPS_IFACE, "PropertiesChanged", POWER_PATH,
                             POWER_IFACE, Gio.DBusSignalFlags.NONE, on_changed)

    def _call(self, bus, name, path, iface, method, args, reply):
        if bus is None:
            raise RuntimeError("bus unavailable")
        result = bus.call_sync(name, path, iface, method, args, GLib.VariantType(reply) if reply else None,
                               Gio.DBusCallFlags.NONE, 3000, None)
        return result.unpack() if result is not None else None

    @Slot(result="QVariantMap")
    def powerProperties(self):
        try:
            return self._call(self.bus(), POWER_NAME, POWER_PATH, PROPS_IFACE, "GetAll",
                              GLib.Variant("(s)", (POWER_IFACE,)), "(a{sv})")[0]
        except (GLib.Error, RuntimeError):
            return {}

    @Slot(result="QVariantMap")
    def powerStatus(self):
        try:
            return self._call(self.bus(), POWER_NAME, POWER_PATH, POWER_IFACE, "GetStatus",
                              None, "(a{sv})")[0]
        except (GLib.Error, RuntimeError):
            return {}

    @Slot(str, "QVariant", result=str)
    def setPower(self, prop, value):
        sig = POWER_SIGNATURES.get(prop)
        if sig is None:
            return f"unknown property {prop}"
        return self._set(self.bus(), POWER_NAME, POWER_PATH, POWER_IFACE, prop, sig, value)

    # Other system services (NetworkManager, BlueZ)

    def _set(self, bus, name, path, iface, prop, sig, value):
        try:
            if sig == "u":
                value = int(value)
            elif sig == "b":
                value = bool(value)
            self._call(bus, name, path, PROPS_IFACE, "Set",
                       GLib.Variant("(ssv)", (iface, prop, GLib.Variant(sig, value))), None)
            return ""
        except (GLib.Error, RuntimeError, TypeError, ValueError) as e:
            return str(e)

    @Slot(str, str, str, str, str, result="QVariant")
    def dbusGet(self, kind, name, path, iface, prop):
        try:
            return self._call(self.bus(kind), name, path, PROPS_IFACE, "Get",
                              GLib.Variant("(ss)", (iface, prop)), "(v)")[0]
        except (GLib.Error, RuntimeError):
            return None

    @Slot(str, str, str, str, str, str, "QVariant", result=str)
    def dbusSet(self, kind, name, path, iface, prop, sig, value):
        return self._set(self.bus(kind), name, path, iface, prop, sig, value)

    @Slot(str, str, str, str)
    def dbusWatch(self, kind, name, path, iface):
        bus = self.bus(kind)
        if bus is None:
            return

        def on_changed(_conn, _sender, obj_path, _iface, _signal, params):
            changed_iface, changed, _invalidated = params.unpack()
            self.dbusChanged.emit(name, obj_path, changed_iface, {k: _plain(v) for k, v in changed.items()})

        bus.signal_subscribe(name, PROPS_IFACE, "PropertiesChanged", path, iface,
                             Gio.DBusSignalFlags.NONE, on_changed)

    # Files written by Armada Control and the session daemon. Writers replace
    # files by rename, so the directory is watched as well as the file.

    @Slot(str, result=str)
    def readText(self, p):
        try:
            with open(self.path(p), encoding="utf-8") as f:
                return f.read()
        except OSError:
            return ""

    @Slot(str, result=list)
    def glob(self, pattern):
        prefix = len(self.root) if self.root and pattern.startswith("/") else 0
        return sorted(p[prefix:] for p in glob.glob(self.path(pattern)))

    @Slot(str)
    def watch(self, p):
        real = self.path(p)
        self.watched[real] = p
        self.mtimes[real] = self._stamp(real)
        directory = os.path.dirname(real)
        if os.path.isdir(directory) and directory not in self.watcher.directories():
            self.watcher.addPath(directory)
        if os.path.exists(real) and real not in self.watcher.files():
            self.watcher.addPath(real)

    def _stamp(self, real):
        try:
            st = os.stat(real)
            return (st.st_ino, st.st_mtime_ns, st.st_size)
        except OSError:
            return None

    def _dir_changed(self, directory):
        for real, p in self.watched.items():
            if os.path.dirname(real) != directory:
                continue
            stamp = self._stamp(real)
            if stamp != self.mtimes.get(real):
                self.mtimes[real] = stamp
                if stamp is not None and real not in self.watcher.files():
                    self.watcher.addPath(real)
                self.fileChanged.emit(p)

    def _file_changed(self, real):
        if real in self.watched:
            self.mtimes[real] = self._stamp(real)
            if os.path.exists(real) and real not in self.watcher.files():
                self.watcher.addPath(real)
            self.fileChanged.emit(self.watched[real])

    # Commands (PipeWire)

    @Slot(list, result="QVariantMap")
    def run(self, argv):
        try:
            done = subprocess.run([str(a) for a in argv], capture_output=True, text=True, timeout=3)
            return {"code": done.returncode, "out": done.stdout}
        except (OSError, subprocess.TimeoutExpired) as e:
            return {"code": -1, "out": str(e)}

    # Telemetry that is too costly to gather from QML

    @Slot(float, result="QVariantMap")
    def sample(self, interval):
        out = {}
        try:
            with open("/proc/stat") as f:
                fields = [int(x) for x in f.readline().split()[1:]]
            idle, total = fields[3] + fields[4], sum(fields)
            if self.cpu_prev:
                dt = total - self.cpu_prev[1]
                out["cpuLoad"] = 100.0 * (1 - (idle - self.cpu_prev[0]) / dt) if dt > 0 else 0.0
            self.cpu_prev = (idle, total)
        except (OSError, ValueError, IndexError):
            pass

        busy = self._gpu_busy_ns()
        if busy is not None:
            if self.gpu_prev is not None and interval > 0:
                out["gpuLoad"] = max(0.0, min(100.0, (busy - self.gpu_prev) / (interval * 1e7)))
            self.gpu_prev = busy

        temps = {}
        for zone in glob.glob(self.path("/sys/class/thermal/thermal_zone*")):
            kind = self._first_line(zone + "/type")
            value = self._first_line(zone + "/temp")
            if kind and value.lstrip("-").isdigit():
                group = "cpu" if kind.startswith("cpu") else "gpu" if kind.startswith("gpu") else None
                if group:
                    temps[group] = max(temps.get(group, -273), int(value) / 1000)
        out.update({k + "Temp": v for k, v in temps.items()})

        for supply in glob.glob(self.path("/sys/class/power_supply/*")):
            if self._first_line(supply + "/type") != "Battery":
                continue
            cap = self._first_line(supply + "/capacity")
            if cap.isdigit():
                out["batteryPercent"] = int(cap)
            out["charging"] = self._first_line(supply + "/status") in ("Charging", "Full")
            power = self._first_line(supply + "/power_now")
            if power.lstrip("-").isdigit():
                out["powerDraw"] = abs(int(power)) / 1e6
            else:
                cur, volt = self._first_line(supply + "/current_now"), self._first_line(supply + "/voltage_now")
                if cur.lstrip("-").isdigit() and volt.isdigit():
                    out["powerDraw"] = abs(int(cur)) * int(volt) / 1e12
            energy = self._first_line(supply + "/energy_now")
            charge = self._first_line(supply + "/charge_now")
            cur = self._first_line(supply + "/current_now")
            minutes = -1
            if not out["charging"]:
                if energy.isdigit() and power.lstrip("-").isdigit() and int(power):
                    minutes = int(int(energy) / abs(int(power)) * 60)
                elif charge.isdigit() and cur.lstrip("-").isdigit() and int(cur):
                    minutes = int(int(charge) / abs(int(cur)) * 60)
            out["batteryMinutesLeft"] = minutes
            temp = self._first_line(supply + "/temp")
            if temp.lstrip("-").isdigit():
                out["batteryTemp"] = int(temp) / 10
            break

        try:
            mem = {}
            with open("/proc/meminfo") as f:
                for line in f:
                    key, _, rest = line.partition(":")
                    mem[key] = int(rest.split()[0])
            out["memTotalGb"] = mem["MemTotal"] / 1048576
            out["memUsedGb"] = (mem["MemTotal"] - mem["MemAvailable"]) / 1048576
        except (OSError, KeyError, ValueError, IndexError):
            pass
        return out

    def _first_line(self, p):
        try:
            with open(p) as f:
                return f.readline().strip()
        except OSError:
            return ""

    def _scan_gpu_fds(self):
        found = []
        for info in glob.glob("/proc/[0-9]*/fdinfo/*"):
            try:
                with open(info) as f:
                    if "drm-driver:\tmsm" in f.read(256):
                        found.append(info)
            except OSError:
                pass
        self.gpu_fds = found
        self.gpu_scanning = False

    def _gpu_busy_ns(self):
        # msm reports per-client GPU time in DRM fdinfo; sum it over clients.
        # Several fds can share one client, so count each drm-client-id once.
        # Walking every fdinfo is slow, so the msm ones are found off the UI
        # thread every few seconds.
        now = time.monotonic()
        if now - self.gpu_scan_at > 5 and not self.gpu_scanning:
            self.gpu_scan_at = now
            self.gpu_scanning = True
            threading.Thread(target=self._scan_gpu_fds, daemon=True).start()
        clients = {}
        for info in self.gpu_fds:
            try:
                with open(info) as f:
                    text = f.read()
            except OSError:
                continue
            if "drm-driver:\tmsm" not in text:
                continue
            client, busy = None, None
            for line in text.splitlines():
                key, _, value = line.partition(":")
                if key == "drm-client-id":
                    client = value.strip()
                elif key == "drm-engine-gpu":
                    try:
                        busy = int(value.split()[0])
                    except (IndexError, ValueError):
                        pass
            if client is not None and busy is not None:
                clients[client] = busy
        return sum(clients.values()) if clients else None

    # armada-control's session socket, for settings the session user may change.
    # Calls run off the UI thread: some, like a power reload, take seconds.

    @Slot(result=bool)
    def sessionAvailable(self):
        return os.path.exists(SESSION_SOCKET)

    @Slot(str, "QVariantMap", str)
    def sessionCall(self, action, payload, tag):
        # One worker keeps changes in order; they go ahead of waiting reads, which can take seconds.
        if self.session_queue is None:
            self.session_queue = queue.PriorityQueue()
            self.session_order = itertools.count()
            self.session_reads = set()
            threading.Thread(target=self._session_worker, daemon=True).start()
        read = action.startswith("get_")
        if read:
            if tag in self.session_reads:
                return
            self.session_reads.add(tag)
        self.session_queue.put((read, next(self.session_order), action, payload, tag))

    def _session_worker(self):
        while True:
            read, _order, action, payload, tag = self.session_queue.get()
            if read:
                self.session_reads.discard(tag)
            try:
                self.sessionDone.emit(tag, True, session_request(action, payload))
            except (OSError, ValueError, RuntimeError) as e:
                self.sessionDone.emit(tag, False, str(e))

    # Typing and pointing on the top screen

    @Slot(result=bool)
    def inputAvailable(self):
        return self.input.available()

    def _input(self, action, *args):
        try:
            getattr(self.input, action)(*args)
        except OSError as e:
            print(f"armada-dashboard: virtual input failed: {e}", file=sys.stderr)

    @Slot()
    def inputOpen(self):
        self._input("open")

    @Slot(int, bool)
    def inputKey(self, code, down):
        self._input("key", code, down)

    @Slot(float, float)
    def inputMove(self, dx, dy):
        self._input("move", dx, dy)

    @Slot(float, float)
    def inputScroll(self, dx, dy):
        self._input("scroll", dx, dy)

    @Slot()
    def inputRelease(self):
        self._input("release_all")

    @Slot(str, "QVariantMap", result=bool)
    def writeJson(self, p, value):
        real = self.path(p)
        try:
            os.makedirs(os.path.dirname(real), exist_ok=True)
            tmp = real + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(value, f, indent=1, sort_keys=True)
                f.write("\n")
            os.replace(tmp, real)
            return True
        except OSError:
            return False

    @Slot(result="QVariantMap")
    def deviceEnv(self):
        out = self.run([os.environ.get("ARMADA_DEVICE_ENV", "/usr/libexec/armada/device-env")])
        env = {}
        if out["code"] == 0:
            for line in out["out"].splitlines():
                key, sep, value = line.partition("=")
                if sep:
                    try:
                        parts = shlex.split(value)
                    except ValueError:
                        continue
                    env[key] = parts[0] if parts else ""
        return env

    @Slot(result=str)
    def home(self):
        return os.path.expanduser("~")

    @Slot(int, result=float)
    def processStart(self, pid):
        """Epoch seconds when pid started, or 0 if it is gone."""
        try:
            with open(f"/proc/{pid}/stat") as f:
                ticks = int(f.read().rsplit(")", 1)[1].split()[19])
            with open("/proc/stat") as f:
                boot = next(int(line.split()[1]) for line in f if line.startswith("btime"))
            return boot + ticks / os.sysconf("SC_CLK_TCK")
        except (OSError, ValueError, IndexError, StopIteration):
            return 0.0

    @Slot("QVariantMap", result="QVariantMap")
    def armadaOptions(self, env):
        return options.options(self.path, dict(env), self.glob, self.home())

    @Slot(str, result=str)
    def shortcutName(self, appid):
        return options.shortcut_name(self.home(), appid)

    @Slot(str, result=bool)
    def epicAntiCheat(self, appid):
        return options.epic_anti_cheat(self.home(), appid)

    @Slot(result="QVariantMap")
    def gameTweaks(self):
        try:
            return options.game_tweaks(self.path)
        except Exception as e:
            print(f"armada-dashboard: game settings unreadable: {e}", file=sys.stderr)
            return {"global": {}, "factory": {}, "games": {}}

    @Slot(str, result="QVariantMap")
    def readJson(self, p):
        try:
            value = json.loads(self.readText(p) or "{}")
        except ValueError:
            return {}
        return value if isinstance(value, dict) else {}
