"""Tunes the Overclocked profile to the highest GPU step and CPU boost this chip passes.

Each step is journaled before it runs, so one that hangs the system is marked failed at the next boot.
"""
import configparser
import json
import os
import re
import signal
import subprocess
import time
from pathlib import Path

PROFILE = "overclock"
STATE_FILE = Path("/var/lib/armada/overclock.json")
LOCK_FILE = Path("/run/armada/overclock-tune.lock")
ARMED_FILE = Path("/var/lib/armada/overclock-armed")
CONFIG_FILE = Path("/etc/armada/power-profiles.conf")
STRESS = Path("/usr/libexec/armada/armada-stress")
PERF_STATE = Path("/run/armada/perf-state.json")
SYS = Path("/sys")
BOOT_ID = Path("/proc/sys/kernel/random/boot_id")

GPU_STEP_SECONDS = 60
STOCK_CHECK_SECONDS = 20
CPU_SECONDS = 60
CONFIRM_SECONDS = 180
COOL_START_C = 65
COOL_BETWEEN_C = 70
COOL_WAIT_SECONDS = 90
# The kernel slows the GPU at its passive trip and shuts down at 110 C.
HOT_LIMIT_C = 105
# Qualcomm's Android trip for this GPU; mainline starts throttling 10 C sooner.
GPU_TRIP_STOCK = 85000
GPU_TRIP_OVERCLOCK = 95000
MIN_BATTERY = 40
# A step is only trusted if the GPU actually ran at it for most of the test.
MIN_TIME_AT_CLOCK = 0.8
# A step too hot to hold is tested in bursts with cooling between them, until
# it has spent this share of the test at its clock.
MIN_BURST_TIME = 0.5
MAX_BURSTS = 5
THROTTLED_SECONDS = 10

# GPU faults and resets as the msm driver reports them. Its display messages
# (DPU, DSI, DP) share the driver name, so they are not matched.
GPU_FAULT = re.compile(
    r"hangcheck|gpu (fault|lockup|hang)|a[678]xx_(gmu|fault|recover)|gmu[^\n]*(timeout|timed out|fail|error)"
    r"|adreno[^\n]*(fault|timeout|error)|gpu (recovery|hung)",
    re.IGNORECASE,
)


def atomic_write(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    with open(tmp, "w", encoding="utf-8") as handle:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp, path)
    try:
        fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    except OSError:
        pass


def read_text(path, default=""):
    try:
        return Path(path).read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return default


def pid_alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def tuning_pid(lock=None):
    """The tuner's pid while it runs, else 0. A stale lock counts as none."""
    text = read_text(lock or LOCK_FILE)
    if not text.isdigit():
        return 0
    pid = int(text)
    return pid if pid_alive(pid) else 0


def default_state():
    return {
        "status": "idle",
        "phase": "",
        "message": "",
        "progress": 0.0,
        "startedAt": 0,
        "finishedAt": 0,
        "testing": None,
        "stockGpuMhz": 0,
        "gpu": [],
        "cpuBoost": {"available": False, "result": "untested"},
        "result": None,
        "fallbackAt": 0,
    }


def load_state(path=None):
    state = default_state()
    try:
        saved = json.loads(Path(path or STATE_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return state
    if isinstance(saved, dict):
        state.update({key: saved[key] for key in state if key in saved})
    return state


def save_state(state, path=None):
    atomic_write(path or STATE_FILE, json.dumps(state, indent=1, sort_keys=True) + "\n")


def public_state(path=None, lock=None):
    state = load_state(path)
    running = tuning_pid(lock) != 0
    if state["status"] == "running" and not running:
        state["status"] = "interrupted"
    state["running"] = running
    state.pop("testing", None)
    return state


# ---------------------------------------------------------------- powerd side

def recover(state_path=None, lock=None, armed=None, boot_id=None):
    """Called once at boot by armada-powerd, before it applies a profile.

    Returns True if the last session ended uncleanly while overclocked, in
    which case powerd starts in Performance instead.
    """
    state_path = state_path or STATE_FILE
    armed = Path(armed or ARMED_FILE)
    state = load_state(state_path)
    changed = False
    if state.get("testing") and not tuning_pid(lock):
        testing = state["testing"]
        detail = "the system hung or restarted during this test"
        if testing.get("kind") == "gpu":
            for step in state["gpu"]:
                if step["mhz"] == testing.get("mhz"):
                    step.update(result="fail", detail=detail)
        elif testing.get("kind") == "cpu-boost":
            state["cpuBoost"].update(result="fail")
        elif testing.get("kind") == "confirm":
            # Without this the next run would reach the same check and hang again.
            step = next((step for step in state["gpu"] if step["mhz"] == testing.get("mhz")), None)
            (step or state["cpuBoost"]).update(result="fail")
            if step:
                step["detail"] = detail
        state.update(testing=None, status="interrupted", phase="", finishedAt=int(time.time()),
                     message=f"Stopped by a hang or restart while testing {describe(testing)}. "
                             "Run tuning again to continue from the last step that passed.")
        changed = True
    # Only a marker from an earlier boot means the system went down overclocked;
    # one from this boot is left by a powerd restart.
    fell_back = armed.exists() and read_text(armed) != read_text(boot_id or BOOT_ID)
    if fell_back:
        state["fallbackAt"] = int(time.time())
        changed = True
    if armed.exists() and fell_back:
        armed.unlink(missing_ok=True)
    if changed:
        save_state(state, state_path)
    return fell_back


def describe(testing):
    if testing.get("kind") == "gpu":
        return f"the GPU at {testing.get('mhz')} MHz"
    if testing.get("kind") == "cpu-boost":
        return "CPU boost"
    return "the final check"


def arm(armed=None, boot_id=None):
    path = Path(armed or ARMED_FILE)
    current = read_text(boot_id or BOOT_ID)
    if read_text(path) != current:
        atomic_write(path, current + "\n")


def disarm(armed=None):
    Path(armed or ARMED_FILE).unlink(missing_ok=True)


def gpu_steps_above(freqs, stock_hz):
    return [freq for freq in sorted(freqs) if freq > stock_hz]


def set_gpu_trips(raised, sys_root=SYS):
    """Moves the GPU's throttling point between mainline's 85 C and Qualcomm's 95 C."""
    old, new = (GPU_TRIP_STOCK, GPU_TRIP_OVERCLOCK) if raised else (GPU_TRIP_OVERCLOCK, GPU_TRIP_STOCK)
    for zone in (Path(sys_root) / "class/thermal").glob("thermal_zone*"):
        if not read_text(zone / "type").startswith("gpuss"):
            continue
        for trip in zone.glob("trip_point_*_temp"):
            kind = trip.with_name(trip.name.removesuffix("temp") + "type")
            if read_text(kind) == "passive" and read_text(trip) == str(old):
                try:
                    trip.write_text(str(new))
                except OSError:
                    pass


# ---------------------------------------------------------------- tuner

class Refused(Exception):
    """Tuning cannot start; the message says why."""


class Cancelled(Exception):
    pass


class Tuner:
    def __init__(self, env, sys_root=SYS, state_path=STATE_FILE, lock=LOCK_FILE, config=CONFIG_FILE,
                 stress=STRESS, perf_state=PERF_STATE, runner=None, kernel_log=None, sleep=time.sleep,
                 clock=time.time, reload=None, timings=None):
        self.env = env
        self.sys = Path(sys_root)
        self.state_path = Path(state_path)
        self.lock = Path(lock)
        self.config = Path(config)
        self.stress = Path(stress)
        self.perf_state = Path(perf_state)
        self.runner = runner or self.run_stress
        self.kernel_log = kernel_log or self.read_kernel_log
        self.sleep = sleep
        self.clock = clock
        self.reload = reload or (lambda: subprocess.run(["/usr/bin/armada-power", "reload"], timeout=20, check=False))
        self.timings = {
            "gpu": GPU_STEP_SECONDS, "stock": STOCK_CHECK_SECONDS, "cpu": CPU_SECONDS,
            "confirm": CONFIRM_SECONDS, "cool": COOL_WAIT_SECONDS, **(timings or {}),
        }
        self.cancelled = False
        self.child = None
        self.blame = ""
        self.state = load_state(self.state_path)

    # -- hardware

    def gpu(self):
        for path in sorted((self.sys / "class/devfreq").glob("*")):
            if "gpu" in path.name.lower() and (path / "available_frequencies").exists():
                return path
        return None

    def gpu_freqs(self, gpu):
        return sorted(int(v) for v in read_text(gpu / "available_frequencies").split() if v.isdigit())

    def stock_hz(self, freqs):
        stock = str(self.env.get("ARMADA_GPU_STOCK_MAX_MHZ", "")).strip()
        if not stock.isdigit():
            return freqs[-1]
        limit = int(stock) * 1_000_000 + 999_999
        below = [freq for freq in freqs if freq <= limit]
        return below[-1] if below else freqs[0]

    def cpufreq(self):
        return self.sys / "devices/system/cpu/cpufreq"

    def boost_available(self):
        root = self.cpufreq()
        if not (root / "boost").exists():
            return False
        return any(read_text(policy / "scaling_boost_frequencies").split()
                   for policy in root.glob("policy*"))

    def set_boost(self, on):
        path = self.cpufreq() / "boost"
        if path.exists():
            path.write_text("1" if on else "0")

    def open_cpu(self):
        """Lifts the active profile's CPU caps, so the load runs at the clocks being tested."""
        for policy in self.cpufreq().glob("policy*"):
            freqs = read_text(policy / "scaling_available_frequencies").split()
            if read_text(self.cpufreq() / "boost") == "1":
                freqs += read_text(policy / "scaling_boost_frequencies").split()
            try:
                (policy / "scaling_governor").write_text("performance")
                if freqs:
                    (policy / "scaling_max_freq").write_text(str(max(map(int, freqs))))
            except (OSError, ValueError):
                pass

    def temperature(self):
        hottest = 0
        for zone in (self.sys / "class/thermal").glob("thermal_zone*"):
            kind = read_text(zone / "type").lower()
            if not any(part in kind for part in ("cpu", "gpu")):
                continue
            value = read_text(zone / "temp")
            if value.lstrip("-").isdigit():
                hottest = max(hottest, int(value) // 1000)
        return hottest

    def power_ok(self):
        supplies = list((self.sys / "class/power_supply").glob("*"))
        for supply in supplies:
            if read_text(supply / "type") in ("Mains", "USB", "USB_PD") and read_text(supply / "online") == "1":
                return True
        for supply in supplies:
            if read_text(supply / "type") == "Battery":
                capacity = read_text(supply / "capacity")
                return capacity.isdigit() and int(capacity) >= MIN_BATTERY
        return True

    def game_running(self):
        try:
            override = json.loads(self.perf_state.read_text(encoding="utf-8")).get("override") or {}
        except (OSError, ValueError, AttributeError):
            return False
        pid = override.get("pid")
        return isinstance(pid, int) and pid > 0 and pid_alive(pid)

    def pin_gpu(self, gpu, freqs, hz):
        # min = max holds the clock under any governor; userspace only stops it from probing.
        try:
            (gpu / "governor").write_text("userspace")
        except OSError:
            pass
        (gpu / "min_freq").write_text(str(freqs[0]))
        (gpu / "max_freq").write_text(str(hz))
        (gpu / "min_freq").write_text(str(hz))

    def gpu_clock(self, gpu):
        value = read_text(gpu / "cur_freq")
        return int(value) if value.isdigit() else 0

    # -- load test

    def run_stress(self, mode, seconds, on_tick):
        """Runs armada-stress, calling on_tick about once a second. Returns its exit status."""
        if not self.stress.exists():
            return 2
        self.child = subprocess.Popen([str(self.stress), mode, "--seconds", str(seconds)],
                                      stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        try:
            while self.child.poll() is None:
                self.sleep(1)
                if not on_tick():
                    self.child.terminate()
                    break
            out, _ = self.child.communicate(timeout=30)
            try:
                parts = json.loads(out)
            except ValueError:
                parts = {}
            failed = [part for part in ("gpu", "cpu") if parts.get(part, {}).get("status") in ("mismatch", "hung")]
            self.blame = failed[0] if failed else ""
            return self.child.returncode
        finally:
            self.child = None

    def read_kernel_log(self, since):
        try:
            out = subprocess.run(["journalctl", "-k", "-o", "cat", "--no-pager", f"--since=@{int(since)}"],
                                 capture_output=True, text=True, timeout=20).stdout
        except (OSError, subprocess.SubprocessError):
            return []
        return [line for line in out.splitlines() if GPU_FAULT.search(line)]

    def test(self, mode, seconds, gpu=None, hz=0):
        """Returns (result, detail): pass, fail, hot (never held the clock long enough) or unavailable."""
        started = self.clock()
        at_clock = 0
        for burst in range(MAX_BURSTS):
            if burst:
                self.cool_down(COOL_BETWEEN_C)
            samples = held = slow = 0
            stopped = False

            def tick():
                nonlocal samples, held, slow, stopped
                samples += 1
                if gpu is not None:
                    fast = self.gpu_clock(gpu) >= hz
                    held += fast
                    slow = 0 if fast else slow + 1
                stopped = self.cancelled or self.temperature() >= HOT_LIMIT_C or slow >= THROTTLED_SECONDS
                return not stopped

            self.blame = ""
            status = self.runner(mode, seconds, tick)
            if self.cancelled:
                raise Cancelled()
            faults = self.kernel_log(started)
            if faults:
                self.blame = "gpu"
                return "fail", "the GPU driver reported a fault: " + faults[0][:120]
            if status == 2:
                return "unavailable", "the load test could not run"
            if status in (1, 3):
                return "fail", "wrong results" if status == 1 else "the GPU stopped responding"
            if status != 0 and not stopped:
                return "fail", f"the load test exited with {status}"
            at_clock += held if gpu is not None else samples
            if not stopped and (gpu is None or not samples or held / samples >= MIN_TIME_AT_CLOCK):
                return "pass", ""
            if at_clock >= seconds * MIN_BURST_TIME:
                return "pass", "tested in bursts; heat limits how long it holds"
        return "hot", "too hot to hold this clock long enough to test it"

    def cool_down(self, limit):
        waited = 0
        while self.temperature() > limit and waited < self.timings["cool"]:
            if self.cancelled:
                raise Cancelled()
            self.sleep(5)
            waited += 5

    # -- state

    def save(self, **changes):
        self.state.update(changes)
        save_state(self.state, self.state_path)

    def journal(self, testing):
        self.save(testing=testing)

    # -- run

    def check(self):
        """Why tuning cannot start now, or an empty string."""
        try:
            self.preflight()
        except Refused as exc:
            return str(exc)
        return ""

    def preflight(self):
        if tuning_pid(self.lock):
            raise Refused("Tuning is already running.")
        if not self.stress.exists():
            raise Refused("The load test is not installed.")
        gpu = self.gpu()
        if gpu is None:
            raise Refused("This device has no GPU clock control.")
        freqs = self.gpu_freqs(gpu)
        stock = self.stock_hz(freqs)
        if not gpu_steps_above(freqs, stock) and not self.boost_available():
            raise Refused("This device offers no clocks above stock.")
        if self.game_running():
            raise Refused("Close the game first.")
        if not self.power_ok():
            raise Refused(f"Plug in the charger or charge above {MIN_BATTERY}% first.")
        if self.temperature() >= COOL_START_C:
            raise Refused("The device is warm. Let it cool down first.")
        return gpu, freqs, stock

    def run(self):
        gpu, freqs, stock = self.preflight()
        atomic_write(self.lock, f"{os.getpid()}\n")
        steps = gpu_steps_above(freqs, stock)
        boost_failed = self.state["cpuBoost"].get("result") == "fail"
        known = {step["mhz"]: step for step in self.state.get("gpu", []) if step.get("result") == "fail"}
        self.state = default_state() | {"fallbackAt": self.state.get("fallbackAt", 0)}
        self.save(status="running", phase="stock", startedAt=int(self.clock()),
                  stockGpuMhz=stock // 1_000_000, message="Checking stock clocks",
                  gpu=[{"mhz": hz // 1_000_000, "result": "untested", "detail": ""} for hz in steps],
                  cpuBoost={"available": self.boost_available(), "result": "fail" if boost_failed else "untested"})
        try:
            set_gpu_trips(True, self.sys)
            self.open_cpu()
            best = self.search(gpu, freqs, stock, steps, known)
            if best is None:
                return self.state
            boost = self.tune_boost()
            best, boost = self.confirm(gpu, freqs, stock, steps, best, boost)
            self.write_profile(best, boost)
            gained = (best - stock) // 1_000_000
            self.save(status="passed", phase="", progress=1.0, finishedAt=int(self.clock()), testing=None,
                      result={"gpuMaxMhz": best // 1_000_000, "cpuBoost": boost},
                      message=(f"GPU {best // 1_000_000} MHz (+{gained} MHz over stock)" if gained else
                               "GPU stays at stock: no higher step passed") +
                              (", CPU boost on" if boost else ""))
        except Cancelled:
            self.save(status="cancelled", phase="", testing=None, finishedAt=int(self.clock()),
                      message="Cancelled. The Overclocked profile was not changed.")
        except Exception as exc:
            self.save(status="failed", phase="", testing=None, finishedAt=int(self.clock()),
                      message=f"Tuning stopped: {exc}")
        finally:
            # Back to the stock ceiling right away; powerd then applies the active profile.
            try:
                self.pin_gpu(gpu, freqs, stock)
                (gpu / "min_freq").write_text(str(freqs[0]))
                self.set_boost(False)
            except OSError:
                pass
            set_gpu_trips(False, self.sys)
            self.lock.unlink(missing_ok=True)
            self.reload()
        return self.state

    def progress(self, done, total):
        self.save(progress=round(min(0.99, done / max(1, total)), 3))

    def search(self, gpu, freqs, stock, steps, known):
        total = len(steps) + 3
        self.pin_gpu(gpu, freqs, stock)
        result, detail = self.test("gpu", self.timings["stock"], gpu, stock)
        if result != "pass":
            self.save(status="failed", phase="", finishedAt=int(self.clock()),
                      message=("The load test does not pass at stock clocks, so the results would not "
                               f"mean anything: {detail or result}"))
            return None
        best = stock
        for index, hz in enumerate(steps):
            mhz = hz // 1_000_000
            entry = self.state["gpu"][index]
            if mhz in known:
                entry.update(result="fail", detail=known[mhz].get("detail") or "failed in an earlier run")
                self.mark_untested(index + 1)
                break
            self.cool_down(COOL_BETWEEN_C)
            self.save(phase="gpu", message=f"Testing the GPU at {mhz} MHz")
            self.progress(index + 1, total)
            self.journal({"kind": "gpu", "mhz": mhz})
            self.pin_gpu(gpu, freqs, hz)
            result, detail = self.test("gpu", self.timings["gpu"], gpu, hz)
            self.journal(None)
            if result == "unavailable":
                raise RuntimeError(detail)
            entry.update(result="pass" if result == "pass" else "fail" if result == "fail" else "untested",
                         detail=detail)
            self.save()
            if result != "pass":
                self.mark_untested(index + 1)
                break
            best = hz
        # Leave the GPU at the last good step for the CPU test.
        self.pin_gpu(gpu, freqs, best)
        return best

    def mark_untested(self, start):
        for entry in self.state["gpu"][start:]:
            if entry["result"] != "fail":
                entry.update(result="untested", detail="")
        self.save()

    def tune_boost(self):
        if not self.state["cpuBoost"]["available"] or self.state["cpuBoost"]["result"] == "fail":
            return False
        self.cool_down(COOL_BETWEEN_C)
        self.save(phase="cpu", message="Testing CPU boost")
        self.journal({"kind": "cpu-boost"})
        self.set_boost(True)
        self.open_cpu()
        result, detail = self.test("cpu", self.timings["cpu"])
        self.journal(None)
        passed = result == "pass"
        self.set_boost(passed)
        self.state["cpuBoost"].update(result="pass" if passed else "fail" if result == "fail" else "untested")
        self.save()
        return passed

    def confirm(self, gpu, freqs, stock, steps, best, boost):
        """A longer run with the CPU and GPU loaded together; drops a step on failure."""
        while best > stock or boost:
            self.cool_down(COOL_BETWEEN_C)
            mhz = best // 1_000_000
            self.save(phase="confirm", message=f"Confirming {mhz} MHz under full load", progress=0.95)
            self.journal({"kind": "confirm", "mhz": mhz})
            self.pin_gpu(gpu, freqs, best)
            self.set_boost(boost)
            self.open_cpu()
            result, detail = self.test("both", self.timings["confirm"], gpu, best)
            self.journal(None)
            if result == "pass":
                return best, boost
            if result == "unavailable":
                raise RuntimeError(detail)
            if best > stock and not (boost and self.blame == "cpu"):
                index = steps.index(best)
                if result == "fail":
                    self.state["gpu"][index].update(result="fail", detail=f"failed under full load: {detail}")
                best = steps[index - 1] if index > 0 else stock
            else:
                boost = False
                self.state["cpuBoost"].update(result="fail")
            self.save()
        return best, boost

    def write_profile(self, best, boost):
        parser = configparser.ConfigParser(interpolation=None)
        parser.read(self.config)
        section = f"profile.{PROFILE}"
        if not parser.has_section(section):
            parser.add_section(section)
        parser.remove_option(section, "gpu_overclock_steps")
        parser.remove_option(section, "gpu_max")
        parser.set(section, "gpu_max_mhz", str(best // 1_000_000))
        parser.set(section, "cpu_boost", "1" if boost else "0")
        lines = []
        for name in parser.sections():
            lines.append(f"[{name}]")
            lines.extend(f"{key} = {value}" for key, value in parser.items(name, raw=True))
            lines.append("")
        atomic_write(self.config, "\n".join(lines) + "\n")

    def cancel(self, *_args):
        self.cancelled = True
        if self.child is not None:
            try:
                self.child.terminate()
            except OSError:
                pass


def reset(config=None, state_path=None, lock=None):
    """Puts the Overclocked profile back to the generic one."""
    config = Path(config or CONFIG_FILE)
    state_path = state_path or STATE_FILE
    if tuning_pid(lock):
        raise RuntimeError("tuning is running")
    parser = configparser.ConfigParser(interpolation=None)
    parser.read(config)
    section = f"profile.{PROFILE}"
    if parser.has_section(section):
        for key in ("gpu_max_mhz", "cpu_boost"):
            parser.remove_option(section, key)
        if not parser.items(section, raw=True):
            parser.remove_section(section)
        lines = []
        for name in parser.sections():
            lines.append(f"[{name}]")
            lines.extend(f"{key} = {value}" for key, value in parser.items(name, raw=True))
            lines.append("")
        atomic_write(config, "\n".join(lines) + "\n")
    state = load_state(state_path)
    fallback = state.get("fallbackAt", 0)
    save_state(default_state() | {"fallbackAt": fallback}, state_path)


def main(argv):
    import sys
    command = argv[1] if len(argv) > 1 else "status"
    if command == "status":
        print(json.dumps(public_state(), sort_keys=True))
        return 0
    if command == "run":
        env = device_env()
        tuner = Tuner(env)
        signal.signal(signal.SIGTERM, tuner.cancel)
        signal.signal(signal.SIGINT, tuner.cancel)
        try:
            state = tuner.run()
        except Refused as exc:
            print(str(exc), file=sys.stderr)
            return 1
        return 0 if state["status"] == "passed" else 1
    if command == "reset":
        reset()
        subprocess.run(["/usr/bin/armada-power", "reload"], timeout=20, check=False)
        return 0
    print("usage: armada-overclock-tune status|run|reset", file=sys.stderr)
    return 2


def device_env():
    env = {}
    try:
        out = subprocess.run(["/usr/libexec/armada/device-env"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return env
    import shlex
    for line in out.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            try:
                parts = shlex.split(value)
            except ValueError:
                continue
            env[key] = parts[0] if parts else ""
    return env
