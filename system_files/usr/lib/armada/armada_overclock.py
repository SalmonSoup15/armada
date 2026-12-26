"""Tunes the Overclocked profile: the fastest GPU clock the chip really runs, then the
lowest voltage it holds there, then CPU boost.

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
PROBE_SECONDS = 20
CPU_SECONDS = 60
CONFIRM_SECONDS = 180
MEASURE_SECONDS = 60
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
# Seconds at a clock before its cycles count, so a pass begun at another clock is left out.
SETTLE_SECONDS = 3
# The cycle counter must read this close to the stock clock to be believed.
METER_TOLERANCE = 0.03
# RPMh LOW_SVS, the level of the 401 MHz step; no clock near stock runs below it.
MIN_LEVEL = 64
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
        "clockLimit": {"mhz": 0, "result": "untested"},
        "voltage": {"available": False, "mhz": 0, "stockLevel": 0, "steps": []},
        "cpuBoost": {"available": False, "result": "untested"},
        "gain": None,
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


def clock_ceiling(env, path=None):
    """The known firmware clock limit in MHz, or 0 once tuning has shown this chip passes it."""
    limit = str(env.get("ARMADA_GPU_CLOCK_LIMIT_MHZ", "")).strip()
    if not limit.isdigit() or load_state(path)["clockLimit"].get("result") == "open":
        return 0
    return int(limit)


def public_state(path=None, lock=None):
    state = load_state(path)
    running = tuning_pid(lock) != 0
    if state["status"] == "running" and not running:
        state["status"] = "interrupted"
    state["running"] = running
    state["active"] = state.pop("testing", None) if running else None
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
        kind = testing.get("kind")
        step = next((step for step in state["gpu"] if step["mhz"] == testing.get("mhz")), None)
        level = next((entry for entry in state["voltage"]["steps"] if entry["level"] == testing.get("level")), None)
        if kind == "cpu-boost":
            state["cpuBoost"].update(result="fail")
        elif level:
            level.update(result="fail", detail=detail)
        elif step:
            step.update(result="fail", detail=detail)
            if kind == "limit":
                state["clockLimit"].update(result="blocked")
        elif kind == "confirm":
            # Without this the next run would reach the same check and hang again.
            state["cpuBoost"].update(result="fail")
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
    kind = testing.get("kind")
    if kind == "voltage":
        return f"a lower GPU voltage at {testing.get('mhz')} MHz"
    if kind in ("gpu", "limit"):
        return f"the GPU at {testing.get('mhz')} MHz"
    if kind == "cpu-boost":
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


def level_cap_file(gpu):
    return Path(gpu) / "device/gpu_level_cap"


def level_cap(gpu):
    """The highest voltage level the GPU may use, 0 for no limit, or None without kernel support."""
    value = read_text(level_cap_file(gpu))
    return int(value) if value.isdigit() else None


def set_level_cap(gpu, level):
    """Writing it power-cycles the GPU, so an unchanged value is left alone. False if it did not take."""
    current = level_cap(gpu)
    if current is None:
        return level == 0
    if current != level:
        try:
            level_cap_file(gpu).write_text(str(level))
        except OSError:
            return False
    return level_cap(gpu) == level


def opp_level(gpu, hz):
    for line in read_text(Path(gpu) / "device/gpu_opp_levels").splitlines():
        freq, _, level = line.partition(" ")
        if freq == str(hz) and level.strip().isdigit():
            return int(level)
    return 0


def lower_levels(gpu, hz):
    """The voltage levels below the one the table gives this clock, highest first."""
    top = opp_level(gpu, hz)
    levels = {int(v) for v in read_text(Path(gpu) / "device/gpu_levels").split() if v.isdigit()}
    return sorted((level for level in levels if MIN_LEVEL <= level < top), reverse=True)


def parse_undervolt(text):
    """"692:144" is level 144, tuned at 692 MHz. (0, 0) when unset or malformed."""
    mhz, _, level = str(text or "").strip().partition(":")
    return (int(mhz), int(level)) if mhz.isdigit() and level.isdigit() else (0, 0)


def undervolt_for(text, max_hz):
    """The level cap to use up to max_hz: none above the clock it was tuned at."""
    mhz, level = parse_undervolt(text)
    return level if level and max_hz // 1_000_000 <= mhz else 0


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
                 clock=time.time, reload=None, timings=None, meter=None):
        self.env = env
        self.sys = Path(sys_root)
        self.state_path = Path(state_path)
        self.lock = Path(lock)
        self.config = Path(config)
        self.stress = Path(stress)
        self.perf_state = Path(perf_state)
        self.runner = runner or self.run_stress
        self.kernel_log = kernel_log or self.read_kernel_log
        self.meter = meter or self.read_meter
        self.sleep = sleep
        self.clock = clock
        self.reload = reload or (lambda: subprocess.run(["/usr/bin/armada-power", "reload"], timeout=20, check=False))
        self.timings = {
            "gpu": GPU_STEP_SECONDS, "stock": STOCK_CHECK_SECONDS, "cpu": CPU_SECONDS,
            "probe": PROBE_SECONDS, "confirm": CONFIRM_SECONDS, "measure": MEASURE_SECONDS, "cool": COOL_WAIT_SECONDS, **(timings or {}),
        }
        self.cancelled = False
        self.child = None
        self.blame = ""
        self.rates = {}
        self.real_mhz = 0.0
        self.steady = False
        self.meter_scale = 0.0
        self.stock_rate = 0.0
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

    def clock_limit(self):
        limit = str(self.env.get("ARMADA_GPU_CLOCK_LIMIT_MHZ", "")).strip()
        return int(limit) if limit.isdigit() else 0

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

    def read_meter(self):
        """GPU cycles and nanoseconds the load has used, as the kernel counts them.

        The devfreq clock is only the one asked for; the firmware can run a lower one.
        """
        if self.child is None:
            return None
        cycles = busy = 0
        for path in Path(f"/proc/{self.child.pid}/fdinfo").glob("*"):
            fields = dict(line.split(":", 1) for line in read_text(path).splitlines() if ":" in line)
            try:
                cycles = max(cycles, int(fields.get("drm-cycles-gpu", "0").split()[0]))
                busy = max(busy, int(fields.get("drm-engine-gpu", "0").split()[0]))
            except (ValueError, IndexError):
                continue
        return (cycles, busy) if cycles and busy else None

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
            self.rates = {part: parts[part].get("rate") or 0.0 for part in ("gpu", "cpu") if part in parts}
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
        cycles = busy = 0
        self.real_mhz, self.steady = 0.0, False
        for burst in range(MAX_BURSTS):
            if burst:
                self.cool_down(COOL_BETWEEN_C)
            samples = held = slow = 0
            stopped = False
            run = 0
            mark = None

            def tick():
                nonlocal samples, held, slow, stopped, run, mark, cycles, busy
                samples += 1
                if gpu is not None:
                    fast = self.gpu_clock(gpu) >= hz
                    held += fast
                    slow = 0 if fast else slow + 1
                    run = run + 1 if fast else 0
                    now = self.meter() if run >= SETTLE_SECONDS else None
                    if now and mark:
                        cycles += now[0] - mark[0]
                        busy += now[1] - mark[1]
                    mark = now
                stopped = self.cancelled or self.temperature() >= HOT_LIMIT_C or slow >= THROTTLED_SECONDS
                return not stopped

            self.blame = ""
            self.rates = {}
            status = self.runner(mode, seconds, tick)
            self.real_mhz = cycles * 1000 / busy if busy > 0 else 0.0
            self.steady = not stopped and held == samples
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

    def calibrate(self, stock):
        """Takes the stock run as the yardstick for the runs after it."""
        self.stock_rate = self.rates.get("gpu", 0.0) if self.steady else 0.0
        ratio = self.real_mhz * 1_000_000 / stock
        self.meter_scale = 1 / ratio if ratio and abs(ratio - 1) <= METER_TOLERANCE else 0.0

    def reached(self, hz, below, stock):
        """Whether the last run was really faster than the clock below. Returns (yes, detail)."""
        middle = (hz + below) / 2
        if self.meter_scale and self.real_mhz:
            real = self.real_mhz * self.meter_scale
            return real * 1_000_000 >= middle, f"the GPU really ran at {real:.0f} MHz"
        rate = self.rates.get("gpu", 0.0)
        if self.stock_rate and rate and self.steady:
            return rate / self.stock_rate >= middle / stock, "the load did not run any faster"
        return False, "the real clock could not be measured"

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
        if (not gpu_steps_above(freqs, stock) and not self.boost_available()
                and not lower_levels(gpu, stock)):
            raise Refused("This device offers no clocks above stock.")
        if self.game_running():
            raise Refused("Close the game first.")
        if not self.power_ok():
            raise Refused(f"Plug in the charger or charge above {MIN_BATTERY}% first.")
        return gpu, freqs, stock

    def run(self):
        gpu, freqs, stock = self.preflight()
        atomic_write(self.lock, f"{os.getpid()}\n")
        steps = gpu_steps_above(freqs, stock)
        boost_failed = self.state["cpuBoost"].get("result") == "fail"
        known = {step["mhz"]: step for step in self.state.get("gpu", []) if step.get("result") == "fail"}
        old = self.state["voltage"]
        self.known_levels = {(old["mhz"], step["level"]): step for step in old["steps"] if step["result"] == "fail"}
        self.state = default_state() | {"fallbackAt": self.state.get("fallbackAt", 0)}
        self.save(status="running", phase="stock", startedAt=int(self.clock()),
                  stockGpuMhz=stock // 1_000_000, message="Checking stock clocks",
                  gpu=[known.get(hz // 1_000_000, {"mhz": hz // 1_000_000, "result": "untested", "detail": ""})
                       for hz in steps],
                  voltage=old | {"steps": [step if step["result"] == "fail" else step | {"result": "untested"}
                                           for step in old["steps"]]},
                  clockLimit={"mhz": self.clock_limit(), "result": "untested"},
                  cpuBoost={"available": self.boost_available(), "result": "fail" if boost_failed else "untested"})
        try:
            self.pin_gpu(gpu, freqs, stock)
            set_level_cap(gpu, 0)
            set_gpu_trips(True, self.sys)
            if self.temperature() > COOL_START_C:
                self.save(message="Letting the device cool down")
                self.cool_down(COOL_START_C)
                self.save(message="Checking stock clocks")
            self.open_cpu()
            best = self.search(gpu, freqs, stock, steps, known)
            if best is None:
                return self.state
            level = self.tune_voltage(gpu, freqs, best)
            boost = self.tune_boost()
            while True:
                best, level, boost = self.confirm(gpu, freqs, stock, steps, best, level, boost)
                gain = self.measure(gpu, freqs, stock, best, level, boost)
                if gain is not False:
                    break
                best, level, boost = self.back_off(gpu, freqs, stock, steps, best, level, boost,
                                                   "failed while measuring the gain")
            self.write_profile(best, level, boost)
            lower = self.levels_down(level)
            mhz = best // 1_000_000
            parts = [f"GPU {mhz} MHz" if best > stock else "GPU at its stock clock"]
            if lower:
                parts.append(f"{lower} voltage step{'s' if lower > 1 else ''} lower")
            if boost:
                parts.append("CPU boost on")
            self.save(status="passed", phase="", progress=1.0, finishedAt=int(self.clock()), testing=None,
                      gain=gain, message=", ".join(parts),
                      result={"gpuMaxMhz": mhz, "gpuLevel": level, "voltageSteps": lower, "cpuBoost": boost})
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
                set_level_cap(gpu, 0)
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

    def find_limit(self, gpu, freqs, stock, steps, known):
        """Whether the firmware keeps the GPU at the known clock limit. Returns the steps worth testing."""
        limit = self.clock_limit()
        above = [hz for hz in steps if hz // 1_000_000 > limit]
        if not limit or not above:
            return steps
        hz = above[0]
        mhz = hz // 1_000_000
        entry = self.state["gpu"][steps.index(hz)]
        if mhz in known:
            entry.update(result="fail", detail=known[mhz].get("detail") or "failed in an earlier run")
            blocked = True
        else:
            self.cool_down(COOL_BETWEEN_C)
            self.save(phase="limit", message=f"Checking for a clock limit at {limit} MHz")
            self.journal({"kind": "limit", "mhz": mhz})
            self.pin_gpu(gpu, freqs, hz)
            result, detail = self.test("gpu", self.timings["probe"], gpu, hz)
            self.journal(None)
            if result == "unavailable":
                raise RuntimeError(detail)
            fast, real = self.reached(hz, limit * 1_000_000, stock) if result == "pass" else (False, detail)
            blocked = not fast
            if blocked:
                entry.update(result="fail" if result == "fail" else "blocked", detail=real)
            self.pin_gpu(gpu, freqs, stock)
        self.state["clockLimit"].update(result="blocked" if blocked else "open")
        self.save()
        return [hz for hz in steps if hz // 1_000_000 <= limit] if blocked else steps

    def search(self, gpu, freqs, stock, steps, known):
        total = len(steps) + 3
        self.pin_gpu(gpu, freqs, stock)
        result, detail = self.test("gpu", self.timings["stock"], gpu, stock)
        if result != "pass":
            self.save(status="failed", phase="", finishedAt=int(self.clock()),
                      message=("The load test does not pass at stock clocks, so the results would not "
                               f"mean anything: {detail or result}"))
            return None
        self.calibrate(stock)
        best = stock
        for index, hz in enumerate(self.find_limit(gpu, freqs, stock, steps, known)):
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
            if result == "pass":
                fast, real = self.reached(hz, best, stock)
                if not fast:
                    result, detail = "blocked", real
            entry.update(result="untested" if result == "hot" else result, detail=detail)
            self.save()
            if result != "pass":
                self.mark_untested(index + 1)
                break
            best = hz
        # Leave the GPU at the last good step for the tests that follow.
        self.pin_gpu(gpu, freqs, best)
        return best

    def levels_down(self, level):
        levels = [step["level"] for step in self.state["voltage"]["steps"]]
        return levels.index(level) + 1 if level in levels else 0

    def tune_voltage(self, gpu, freqs, hz):
        """Lowers the voltage a level at a time at this clock. Returns the lowest that passes, 0 for stock."""
        levels = lower_levels(gpu, hz) if level_cap(gpu) is not None else []
        mhz = hz // 1_000_000
        steps = [{"level": level, "result": "untested", "detail": ""} for level in levels]
        self.save(voltage={"available": bool(levels), "mhz": mhz, "stockLevel": opp_level(gpu, hz), "steps": steps})
        self.pin_gpu(gpu, freqs, hz)
        best = 0
        for index, step in enumerate(steps):
            level = step["level"]
            if (mhz, level) in self.known_levels:
                step.update(result="fail", detail=self.known_levels[(mhz, level)]["detail"])
                self.save()
                break
            self.cool_down(COOL_BETWEEN_C)
            self.save(phase="voltage", message=f"Testing {mhz} MHz, {index + 1} voltage step{'s' if index else ''} lower")
            self.progress(3 + index, len(steps) + 6)
            self.journal({"kind": "voltage", "mhz": mhz, "level": level})
            if set_level_cap(gpu, level):
                result, detail = self.test("gpu", self.timings["gpu"], gpu, hz)
            else:
                result, detail = "unset", "the kernel did not accept this voltage"
            self.journal(None)
            if result == "unavailable":
                raise RuntimeError(detail)
            step.update(result=result if result in ("pass", "fail") else "untested", detail=detail)
            self.save()
            if result != "pass":
                break
            best = level
        if not set_level_cap(gpu, best):
            raise RuntimeError("the GPU voltage could not be set back")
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

    def fail_level(self, gpu, level, detail):
        """Marks this level unstable and returns the next one up, 0 for stock."""
        steps = self.state["voltage"]["steps"]
        index = self.levels_down(level) - 1
        steps[index].update(result="fail", detail=detail)
        mhz = self.state["voltage"]["mhz"]
        self.known_levels[(mhz, level)] = steps[index]
        level = steps[index - 1]["level"] if index > 0 else 0
        if not set_level_cap(gpu, level):
            raise RuntimeError("the GPU voltage could not be set back")
        return level

    def back_off(self, gpu, freqs, stock, steps, best, level, boost, detail):
        """Gives up the least likely gain after a failure under full load."""
        if boost and (self.blame == "cpu" or (best == stock and not level)):
            boost = False
            self.state["cpuBoost"].update(result="fail")
        elif level:
            level = self.fail_level(gpu, level, detail)
        elif best > stock:
            index = steps.index(best)
            self.state["gpu"][index].update(result="fail", detail=detail)
            best = steps[index - 1] if index > 0 else stock
            level = self.tune_voltage(gpu, freqs, best)
        self.save()
        return best, level, boost

    def confirm(self, gpu, freqs, stock, steps, best, level, boost):
        """A longer run with the CPU and GPU loaded together; backs off on failure."""
        while best > stock or level or boost:
            self.cool_down(COOL_BETWEEN_C)
            mhz = best // 1_000_000
            self.save(phase="confirm", message=f"Confirming {mhz} MHz under full load", progress=0.8)
            self.journal({"kind": "confirm", "mhz": mhz, "level": level})
            self.pin_gpu(gpu, freqs, best)
            self.set_boost(boost)
            self.open_cpu()
            result, detail = self.test("both", self.timings["confirm"], gpu, best)
            self.journal(None)
            if result == "pass":
                break
            if result == "unavailable":
                raise RuntimeError(detail)
            if result == "hot" and best == stock:
                break
            if result == "hot":
                # Too hot is not unstable, so only the clock comes down.
                best = steps[steps.index(best) - 1] if steps.index(best) else stock
                level = self.tune_voltage(gpu, freqs, best)
                continue
            best, level, boost = self.back_off(gpu, freqs, stock, steps, best, level, boost,
                                               f"failed under full load: {detail}")
        return best, level, boost

    def load_rates(self, message, progress):
        """Passes per second of the CPU and GPU together from a cooled start, or None if the run failed."""
        self.cool_down(COOL_BETWEEN_C)
        self.save(phase="measure", message=message, progress=progress)
        started = self.clock()
        self.blame = ""
        self.rates = {}
        status = self.runner("both", self.timings["measure"],
                             lambda: not self.cancelled and self.temperature() < HOT_LIMIT_C)
        if self.cancelled:
            raise Cancelled()
        if status in (1, 3) or self.kernel_log(started):
            return None
        return dict(self.rates)

    def measure(self, gpu, freqs, stock, best, level, boost):
        """How much faster than stock the result is, in percent; False if the tuned run failed."""
        if best == stock and not level and not boost:
            return None
        set_gpu_trips(False, self.sys)
        self.pin_gpu(gpu, freqs, stock)
        if not set_level_cap(gpu, 0):
            return None
        self.set_boost(False)
        self.open_cpu()
        before = self.load_rates("Measuring stock speed", 0.9)
        set_gpu_trips(True, self.sys)
        mhz = best // 1_000_000
        self.journal({"kind": "confirm", "mhz": mhz, "level": level})
        if not set_level_cap(gpu, level):
            raise RuntimeError("the GPU voltage could not be set")
        self.pin_gpu(gpu, freqs, best)
        self.set_boost(boost)
        self.open_cpu()
        after = self.load_rates("Measuring tuned speed", 0.95)
        self.journal(None)
        if after is None:
            return False
        if not before:
            return None

        def percent(part):
            if not before.get(part) or not after.get(part):
                return None
            return round((after[part] / before[part] - 1) * 100, 1)

        return {"gpu": percent("gpu"), "cpu": percent("cpu") if boost else None}

    def write_profile(self, best, level, boost):
        parser = configparser.ConfigParser(interpolation=None)
        parser.read(self.config)
        section = f"profile.{PROFILE}"
        if not parser.has_section(section):
            parser.add_section(section)
        parser.remove_option(section, "gpu_overclock_steps")
        parser.remove_option(section, "gpu_max")
        parser.set(section, "gpu_max_mhz", str(best // 1_000_000))
        parser.set(section, "cpu_boost", "1" if boost else "0")
        if level:
            parser.set(section, "gpu_undervolt", f"{best // 1_000_000}:{level}")
        else:
            parser.remove_option(section, "gpu_undervolt")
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
        for key in ("gpu_max_mhz", "gpu_undervolt", "cpu_boost"):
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
