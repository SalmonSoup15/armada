#!/usr/bin/env python3
"""Overclocked profile: the tuner's search, its crash journal, and powerd's handling."""
import configparser
import importlib.machinery
import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "system_files/usr/lib/armada"))
import armada_overclock as oc  # noqa: E402

STOCK = 680
STEPS = [220, 295, 348, 401, 475, 550, 615, 680, 692, 719, 746, 794, 827, 860, 1000]
ENV = {"ARMADA_GPU_STOCK_MAX_MHZ": str(STOCK), "ARMADA_OVERCLOCK": "1", "ARMADA_GPU_CLOCK_LIMIT_MHZ": "692"}
LEVELS = [48, 52, 56, 64, 80, 128, 144, 192, 224, 256, 320, 384, 416]
OPP_LEVELS = {615: 144, 680: 192, 692: 224, 719: 224, 746: 256, 794: 320, 827: 384, 860: 416, 1000: 416}


class FakeDevice:
    def __init__(self, root, boost=True):
        self.root = Path(root)
        self.gpu = self.root / "class/devfreq/3d00000.gpu"
        self.gpu.mkdir(parents=True)
        (self.gpu / "available_frequencies").write_text(" ".join(str(m * 1_000_000) for m in STEPS) + "\n")
        for name, value in (("governor", "simple_ondemand"), ("min_freq", "220000000"),
                            ("max_freq", "680000000"), ("cur_freq", "220000000")):
            (self.gpu / name).write_text(value)
        (self.gpu / "device").mkdir()
        (self.gpu / "device/gpu_level_cap").write_text("0\n")
        (self.gpu / "device/gpu_levels").write_text(" ".join(map(str, LEVELS)) + "\n")
        (self.gpu / "device/gpu_opp_levels").write_text(
            "".join(f"{mhz * 1_000_000} {level}\n" for mhz, level in OPP_LEVELS.items()))
        cpufreq = self.root / "devices/system/cpu/cpufreq"
        (cpufreq / "policy7").mkdir(parents=True)
        (cpufreq / "policy7/scaling_available_frequencies").write_text("595200 2496000 3187200\n")
        if boost:
            (cpufreq / "boost").write_text("0")
            (cpufreq / "policy7/scaling_boost_frequencies").write_text("3360000\n")
        self.zone = self.root / "class/thermal/thermal_zone0"
        self.zone.mkdir(parents=True)
        (self.zone / "type").write_text("gpuss-0")
        self.set_temp(45)
        battery = self.root / "class/power_supply/battery"
        battery.mkdir(parents=True)
        (battery / "type").write_text("Battery")
        (battery / "capacity").write_text("80")

    def set_temp(self, celsius):
        (self.zone / "temp").write_text(str(celsius * 1000))

    def pinned(self):
        return int((self.gpu / "max_freq").read_text()) // 1_000_000

    def cap(self):
        return int((self.gpu / "device/gpu_level_cap").read_text())

    def boost(self):
        return (self.root / "devices/system/cpu/cpufreq/boost").read_text().strip()


class Chip:
    """A load test outcome by clock and voltage.

    It passes up to `limit` and fails above it, or under `lowest` voltage. The
    firmware quietly runs `firmware` MHz at most, whatever clock is asked for.
    """

    def __init__(self, device, limit=1000, both_limit=None, boost_ok=True, hot_at=None, fault_at=None,
                 firmware=1000, lowest=0, both_lowest=0, metered=True):
        self.device = device
        self.limit = limit
        self.both_limit = both_limit or limit
        self.boost_ok = boost_ok
        self.hot_at = hot_at
        self.fault_at = fault_at
        self.firmware = firmware
        self.lowest = lowest
        self.both_lowest = max(lowest, both_lowest)
        self.metered = metered
        self.runs = []
        self.cycles = self.busy = 0
        self.tuner = None

    def meter(self):
        if not self.metered:
            return None
        self.busy += 1_000_000_000
        self.cycles += min(self.device.pinned(), self.firmware) * 1_000_000
        return self.cycles, self.busy

    def run(self, mode, seconds, tick):
        mhz, cap = self.device.pinned(), self.device.cap()
        self.runs.append((mode, mhz, seconds, cap))
        (self.device.gpu / "cur_freq").write_text(str(mhz * 1_000_000))
        if self.hot_at and mhz >= self.hot_at and mode == "gpu":
            self.device.set_temp(106)
        for _ in range(6):
            if not tick():
                self.device.set_temp(45)
                return -1
        self.tuner.rates = {"gpu": min(mhz, self.firmware) / 1000, "cpu": 1.1 if self.device.boost() == "1" else 1.0}
        if mode == "cpu":
            return 0 if self.boost_ok else 1
        level = min(OPP_LEVELS[mhz], cap or 999)
        if mode == "both":
            return 0 if (mhz <= self.both_limit and level >= self.both_lowest
                         and (self.boost_ok or self.device.boost() == "0")) else 1
        return 0 if mhz <= self.limit and level >= self.lowest else 1

    def log(self, _since):
        mhz = self.device.pinned()
        if self.fault_at and mhz >= self.fault_at:
            return ["msm_dpu ae01000.display-controller: [drm:hangcheck_handler] *ERROR* hangcheck detected gpu lockup"]
        return []


class TunerTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.dir = Path(work.name)
        self.device = FakeDevice(self.dir / "sys")
        self.config = self.dir / "etc/power-profiles.conf"
        self.config.parent.mkdir()
        self.config.write_text("[profile.eco]\ncpu_max = 0.5\n\n[profile.overclock]\ngpu_overclock_steps = 1\n")
        self.stress = self.dir / "armada-stress"
        self.stress.write_text("")
        self.state = self.dir / "overclock.json"
        self.lock = self.dir / "run/overclock-tune.lock"
        self.reloads = []

    def tuner(self, chip, env=ENV, **kwargs):
        chip.tuner = oc.Tuner(env, sys_root=self.dir / "sys", state_path=self.state, lock=self.lock,
                        config=self.config, stress=self.stress, perf_state=self.dir / "perf-state.json",
                        runner=chip.run, kernel_log=chip.log, sleep=lambda _s: None, meter=chip.meter,
                        reload=lambda: self.reloads.append(1), **kwargs)
        return chip.tuner

    def profile(self):
        parser = configparser.ConfigParser(interpolation=None)
        parser.read(self.config)
        return dict(parser["profile.overclock"]) if parser.has_section("profile.overclock") else {}

    def results(self, state):
        return {step["mhz"]: step["result"] for step in state["gpu"]}

    def levels(self, state):
        return {step["level"]: step["result"] for step in state["voltage"]["steps"]}

    def gpu_runs(self, chip):
        return [(mhz, cap) for mode, mhz, _, cap in chip.runs if mode == "gpu"]

    def test_a_capped_chip_stays_at_692_and_lowers_the_voltage(self):
        """The firmware takes 719 MHz but really runs 692, which only the cycle count shows."""
        chip = Chip(self.device, firmware=692, lowest=144)
        state = self.tuner(chip).run()
        self.assertEqual(state["status"], "passed", state["message"])
        self.assertEqual(state["clockLimit"], {"mhz": 692, "result": "blocked"})
        self.assertEqual(state["result"], {"gpuMaxMhz": 692, "gpuLevel": 144, "voltageSteps": 2, "cpuBoost": True})
        self.assertEqual(self.results(state)[719], "blocked")
        self.assertIn("692 MHz", state["gpu"][1]["detail"])
        self.assertEqual(self.levels(state), {192: "pass", 144: "pass", 128: "fail", 80: "untested", 64: "untested"})
        self.assertEqual(self.profile(), {"gpu_max_mhz": "692", "gpu_undervolt": "692:144", "cpu_boost": "1"})
        self.assertIn("[profile.eco]", self.config.read_text())
        # Stock, the probe above the limit, 692 at its own voltage, then down.
        self.assertEqual(self.gpu_runs(chip), [(680, 0), (719, 0), (692, 0), (692, 192), (692, 144), (692, 128)])
        self.assertEqual([run[1::2] for run in chip.runs if run[0] == "both"], [(692, 144), (680, 0), (692, 144)])
        # 692 over 680 MHz, and 1.1 over 1.0 with CPU boost.
        self.assertEqual(state["gain"], {"gpu": 1.8, "cpu": 10.0})
        self.assertEqual(state["message"], "GPU 692 MHz, 2 voltage steps lower, CPU boost on")
        self.assertFalse(self.lock.exists())
        self.assertEqual((self.device.pinned(), self.device.cap()), (STOCK, 0))
        self.assertEqual(self.reloads, [1])
        self.assertIsNone(json.loads(self.state.read_text())["testing"])

    def test_an_open_chip_tunes_clock_then_voltage(self):
        chip = Chip(self.device, limit=794, lowest=192)
        state = self.tuner(chip).run()
        self.assertEqual(state["clockLimit"]["result"], "open")
        self.assertEqual(self.results(state), {692: "pass", 719: "pass", 746: "pass", 794: "pass", 827: "fail",
                                               860: "untested", 1000: "untested"})
        self.assertEqual(state["result"], {"gpuMaxMhz": 794, "gpuLevel": 192, "voltageSteps": 3, "cpuBoost": True})
        self.assertEqual(self.profile()["gpu_undervolt"], "794:192")

    def test_a_probe_that_crashes_the_gpu_counts_as_the_limit(self):
        chip = Chip(self.device, fault_at=719, lowest=192)
        state = self.tuner(chip).run()
        self.assertEqual((state["clockLimit"]["result"], state["result"]["gpuMaxMhz"]), ("blocked", 692))
        self.assertEqual(self.results(state)[719], "fail")

    def test_a_probe_that_hangs_the_system_is_not_repeated(self):
        chip = Chip(self.device, lowest=192)
        tuner = self.tuner(chip)

        def crash(mode, seconds, tick):
            if self.device.pinned() == 719:
                raise SystemExit("power cut")
            return chip.run(mode, seconds, tick)

        tuner.runner = crash
        with self.assertRaises(SystemExit):
            tuner.run()
        self.lock.unlink(missing_ok=True)
        oc.recover(self.state, self.lock, self.dir / "armed", self.dir / "boot_id")
        self.assertEqual(oc.load_state(self.state)["clockLimit"]["result"], "blocked")
        chip.runs.clear()
        state = self.tuner(chip).run()
        self.assertEqual(state["result"]["gpuMaxMhz"], 692)
        self.assertNotIn(719, [mhz for mhz, _ in self.gpu_runs(chip)])

    def test_the_limit_shows_in_speed_without_a_cycle_counter(self):
        capped = self.tuner(Chip(self.device, firmware=692, metered=False)).run()
        self.assertEqual((capped["clockLimit"]["result"], capped["result"]["gpuMaxMhz"]), ("blocked", 692))
        state = self.tuner(Chip(self.device, limit=746, metered=False)).run()
        self.assertEqual((state["clockLimit"]["result"], state["result"]["gpuMaxMhz"]), ("open", 746))

    def test_a_chip_held_at_stock_is_still_undervolted(self):
        state = self.tuner(Chip(self.device, firmware=680, lowest=128)).run()
        self.assertEqual(self.results(state)[692], "blocked")
        self.assertEqual((state["result"]["gpuMaxMhz"], state["result"]["gpuLevel"]), (680, 128))
        self.assertEqual(self.profile()["gpu_undervolt"], "680:128")

    def test_full_load_failure_raises_the_voltage_first(self):
        chip = Chip(self.device, firmware=692, lowest=128, both_lowest=192)
        state = self.tuner(chip).run()
        self.assertEqual((state["result"]["gpuMaxMhz"], state["result"]["gpuLevel"]), (692, 192))
        self.assertEqual(self.levels(state)[144], "fail")
        self.assertEqual(state["result"]["voltageSteps"], 1)

    def test_a_voltage_that_hangs_is_not_tried_again(self):
        chip = Chip(self.device, firmware=692)
        tuner = self.tuner(chip)

        def crash(mode, seconds, tick):
            if self.device.cap() == 128:
                raise SystemExit("power cut")
            return chip.run(mode, seconds, tick)

        tuner.runner = crash
        with self.assertRaises(SystemExit):
            tuner.run()
        self.lock.unlink(missing_ok=True)
        oc.recover(self.state, self.lock, self.dir / "armed", self.dir / "boot_id")
        state = oc.load_state(self.state)
        self.assertEqual(self.levels(state)[128], "fail")
        self.assertIn("lower GPU voltage at 692", state["message"])
        # A run cancelled early must not forget it either.
        tuner = self.tuner(chip)
        tuner.runner = lambda *args: tuner.cancel() or chip.run(*args)
        self.assertEqual(tuner.run()["status"], "cancelled")
        chip.runs.clear()
        state = self.tuner(chip).run()
        self.assertEqual(state["result"]["gpuLevel"], 144)
        self.assertNotIn(128, [cap for _, cap in self.gpu_runs(chip)])

    def test_without_kernel_support_only_the_clock_is_tuned(self):
        for name in ("gpu_level_cap", "gpu_levels", "gpu_opp_levels"):
            (self.device.gpu / "device" / name).unlink()
        chip = Chip(self.device, firmware=692)
        chip.device.cap = lambda: 0
        state = self.tuner(chip).run()
        self.assertFalse(state["voltage"]["available"])
        self.assertEqual((state["result"]["gpuMaxMhz"], state["result"]["gpuLevel"]), (692, 0))
        self.assertNotIn("gpu_undervolt", self.profile())

    def test_a_crash_while_measuring_backs_off(self):
        chip = Chip(self.device, firmware=692, lowest=144)
        tuner = self.tuner(chip)

        def fails_when_measured(mode, seconds, tick):
            status = chip.run(mode, seconds, tick)
            return 3 if mode == "both" and seconds == oc.MEASURE_SECONDS and self.device.cap() == 144 else status

        tuner.runner = fails_when_measured
        state = tuner.run()
        self.assertEqual((state["result"]["gpuLevel"], state["gain"]["gpu"]), (192, 1.8))

    def test_the_meter_reads_what_the_kernel_counts(self):
        tuner = self.tuner(Chip(self.device))
        self.assertIsNone(tuner.read_meter())
        tuner.child = type("Child", (), {"pid": 42})
        text = "pos:\t0\ndrm-driver:\tmsm\ndrm-engine-gpu:\t2000000000 ns\ndrm-cycles-gpu:\t1384000000\n"
        with patch.object(oc, "read_text", return_value=text), patch.object(Path, "glob", return_value=[Path("3")]):
            self.assertEqual(tuner.read_meter(), (1384000000, 2000000000))

    def test_stops_if_stock_clocks_fail(self):
        state = self.tuner(Chip(self.device, limit=600)).run()
        self.assertEqual(state["status"], "failed")
        self.assertIn("stock", state["message"])
        self.assertEqual(self.profile(), {"gpu_overclock_steps": "1"})

    def test_a_driver_fault_fails_the_step(self):
        state = self.tuner(Chip(self.device, limit=1000, fault_at=794)).run()
        self.assertEqual(state["result"]["gpuMaxMhz"], 746)
        self.assertEqual(self.results(state)[794], "fail")
        self.assertIn("hangcheck", state["gpu"][3]["detail"])

    def test_full_load_failure_drops_a_clock_once_the_voltage_is_stock(self):
        chip = Chip(self.device, limit=794, both_limit=746, lowest=192)
        state = self.tuner(chip).run()
        self.assertEqual(state["result"]["gpuMaxMhz"], 746)
        self.assertEqual(self.results(state)[794], "fail")
        self.assertEqual(state["voltage"]["mhz"], 746)

    def test_unstable_boost_is_left_off(self):
        state = self.tuner(Chip(self.device, limit=719, boost_ok=False)).run()
        self.assertEqual((state["result"]["gpuMaxMhz"], state["result"]["cpuBoost"]), (719, False))
        self.assertEqual(state["cpuBoost"]["result"], "fail")
        self.assertEqual(self.profile()["cpu_boost"], "0")
        self.assertIsNone(state["gain"]["cpu"])

    def test_heat_stops_the_climb_without_failing_the_step(self):
        state = self.tuner(Chip(self.device, limit=1000, hot_at=794)).run()
        self.assertEqual(state["result"]["gpuMaxMhz"], 746)
        self.assertEqual(self.results(state)[794], "untested")

    def test_a_hang_is_journaled_and_skipped_next_time(self):
        chip = Chip(self.device, limit=1000)
        tuner = self.tuner(chip)

        def crash(mode, seconds, tick):
            if self.device.pinned() == 794:
                raise SystemExit("power cut")
            return chip.run(mode, seconds, tick)

        tuner.runner = crash
        with self.assertRaises(SystemExit):
            tuner.run()
        self.lock.unlink(missing_ok=True)
        self.assertEqual(json.loads(self.state.read_text())["testing"], {"kind": "gpu", "mhz": 794})
        # Next boot: powerd records the step as failed.
        self.assertFalse(oc.recover(self.state, self.lock, self.dir / "armed", self.dir / "boot_id"))
        state = oc.load_state(self.state)
        self.assertEqual(state["status"], "interrupted")
        self.assertEqual(self.results(state)[794], "fail")
        # Tuning again keeps 794 failed instead of trying it again.
        chip.runs.clear()
        state = self.tuner(chip).run()
        self.assertEqual(state["result"]["gpuMaxMhz"], 746)
        self.assertNotIn(794, [mhz for mode, mhz, *_ in chip.runs if mode == "gpu"])

    def test_cancel_leaves_the_profile_alone(self):
        chip = Chip(self.device, limit=1000)
        tuner = self.tuner(chip)

        def cancel_at_746(mode, seconds, tick):
            if self.device.pinned() == 746:
                tuner.cancel()
            return chip.run(mode, seconds, tick)

        tuner.runner = cancel_at_746
        state = tuner.run()
        self.assertEqual(state["status"], "cancelled")
        self.assertEqual(self.profile(), {"gpu_overclock_steps": "1"})
        self.assertFalse(self.lock.exists())
        self.assertEqual(self.reloads, [1])

    def test_a_warm_device_cools_down_instead_of_refusing(self):
        self.device.set_temp(80)
        chip = Chip(self.device, limit=1000)
        tuner = self.tuner(chip)
        self.assertEqual(tuner.check(), "")
        waits = []

        def cool(seconds):
            if not chip.runs:
                waits.append((tuner.state["message"], seconds))
                self.device.set_temp(80 - 5 * len(waits))

        tuner.sleep = cool
        self.assertEqual(tuner.run()["status"], "passed")
        self.assertEqual(waits, [("Letting the device cool down", 5)] * 3)

    def test_refuses_to_start(self):
        chip = Chip(self.device, limit=1000)
        (self.dir / "perf-state.json").write_text(json.dumps({"override": {"pid": os.getpid()}}))
        self.assertEqual(self.tuner(chip).check(), "Close the game first.")
        (self.dir / "perf-state.json").unlink()
        (self.dir / "sys/class/power_supply/battery/capacity").write_text("20")
        self.assertIn("charger", self.tuner(chip).check())
        charger = self.dir / "sys/class/power_supply/usb"
        charger.mkdir()
        (charger / "type").write_text("USB")
        (charger / "online").write_text("1")
        self.assertEqual(self.tuner(chip).check(), "")
        self.lock.parent.mkdir(parents=True, exist_ok=True)
        self.lock.write_text(f"{os.getpid()}\n")
        self.assertIn("already", self.tuner(chip).check())
        self.lock.write_text("999999999\n")
        self.assertEqual(self.tuner(chip).check(), "")
        self.stress.unlink()
        self.assertIn("not installed", self.tuner(chip).check())

    def test_reset_returns_to_the_generic_profile(self):
        self.tuner(Chip(self.device, limit=794)).run()
        oc.reset(self.config, self.state, self.lock)
        self.assertEqual(self.profile(), {})
        self.assertEqual(oc.load_state(self.state)["status"], "idle")

    def test_a_step_that_throttles_is_proven_in_bursts(self):
        """The kernel slows a hot GPU; time spent at the clock is what counts."""
        chip = Chip(self.device, limit=794)
        tuner = self.tuner(chip)
        cur = self.device.gpu / "cur_freq"

        def throttles(mode, seconds, tick):
            if mode != "both":
                return chip.run(mode, seconds, tick)
            chip.runs.append((mode, self.device.pinned(), seconds, 0))
            for second in range(seconds):
                cur.write_text(str((self.device.pinned() if second < 40 else 550) * 1_000_000))
                if not tick():
                    break
            return 0

        tuner.runner = throttles
        state = tuner.run()
        self.assertEqual(state["result"]["gpuMaxMhz"], 794)
        # 40 s at the clock per burst, and half of the 180 s test needed.
        self.assertEqual([mhz for mode, mhz, *_ in chip.runs if mode == "both"][:3], [794] * 3)

    def test_wrong_cpu_results_drop_boost_not_the_gpu_step(self):
        chip = Chip(self.device, limit=794)
        tuner = self.tuner(chip)

        def cpu_fails_with_boost(mode, seconds, tick):
            status = chip.run(mode, seconds, tick)
            if mode == "both" and self.device.boost() == "1":
                tuner.blame = "cpu"
                return 1
            return status

        tuner.runner = cpu_fails_with_boost
        result = tuner.run()["result"]
        self.assertEqual((result["gpuMaxMhz"], result["cpuBoost"]), (794, False))

    def test_a_hang_in_the_final_check_does_not_repeat(self):
        chip = Chip(self.device, limit=794, lowest=192)
        for expected in ((794, 224), (794, 256)):
            tuner = self.tuner(chip)

            def crash(mode, seconds, tick):
                if mode == "both":
                    raise SystemExit("power cut")
                return chip.run(mode, seconds, tick)

            tuner.runner = crash
            with self.assertRaises(SystemExit):
                tuner.run()
            self.lock.unlink(missing_ok=True)
            oc.recover(self.state, self.lock, self.dir / "armed", self.dir / "boot_id")
            result = self.tuner(chip).run()["result"]
            self.assertEqual((result["gpuMaxMhz"], result["gpuLevel"]), expected)

    def test_a_hang_in_the_final_check_at_stock_voltage_fails_the_clock(self):
        oc.save_state(oc.default_state() | {
            "gpu": [{"mhz": 692, "result": "pass", "detail": ""}],
            "testing": {"kind": "confirm", "mhz": 692, "level": 0}}, self.state)
        oc.recover(self.state, self.lock, self.dir / "armed", self.dir / "boot_id")
        self.assertEqual(self.results(oc.load_state(self.state)), {692: "fail"})

    def test_cpu_load_runs_above_the_active_profile_caps(self):
        policy = self.dir / "sys/devices/system/cpu/cpufreq/policy7"
        (policy / "scaling_max_freq").write_text("2092800")
        chip = Chip(self.device, limit=719)
        seen = {}

        def run(mode, seconds, tick):
            seen[mode] = (policy / "scaling_max_freq").read_text()
            return chip.run(mode, seconds, tick)

        tuner = self.tuner(chip)
        tuner.runner = run
        tuner.run()
        self.assertEqual((seen["cpu"], seen["both"]), ("3360000", "3360000"))

    def test_gpu_trip_moves_and_returns(self):
        kinds = (("passive", 85000), ("passive", 80000), ("hot", 90000), ("critical", 110000))
        for index, (kind, temp) in enumerate(kinds):
            (self.device.zone / f"trip_point_{index}_type").write_text(kind)
            (self.device.zone / f"trip_point_{index}_temp").write_text(str(temp))

        def trips():
            return [int((self.device.zone / f"trip_point_{i}_temp").read_text()) for i in range(4)]

        oc.set_gpu_trips(True, self.dir / "sys")
        self.assertEqual(trips(), [95000, 80000, 90000, 110000])
        oc.set_gpu_trips(False, self.dir / "sys")
        self.assertEqual(trips(), [85000, 80000, 90000, 110000])

    def test_reads_which_part_failed(self):
        self.stress.write_text('#!/bin/sh\necho \'{"gpu":{"status":"pass"},"cpu":{"status":"mismatch"}}\'\nexit 1\n')
        self.stress.chmod(0o755)
        tuner = self.tuner(Chip(self.device, limit=719))
        self.assertEqual(tuner.run_stress("both", 1, lambda: True), 1)
        self.assertEqual(tuner.blame, "cpu")


class GuardTest(unittest.TestCase):
    def test_only_a_marker_from_an_earlier_boot_falls_back(self):
        with tempfile.TemporaryDirectory() as work:
            work = Path(work)
            boot, armed, state = work / "boot_id", work / "armed", work / "state.json"
            boot.write_text("boot-a\n")
            oc.arm(armed, boot)
            self.assertFalse(oc.recover(state, work / "lock", armed, boot), "a powerd restart is not a crash")
            self.assertTrue(armed.exists())
            boot.write_text("boot-b\n")
            self.assertTrue(oc.recover(state, work / "lock", armed, boot))
            self.assertFalse(armed.exists())
            self.assertGreater(oc.load_state(state)["fallbackAt"], 0)
            oc.arm(armed, boot)
            oc.disarm(armed)
            self.assertFalse(oc.recover(state, work / "lock", armed, boot))

    def test_fault_pattern_ignores_display_messages(self):
        self.assertTrue(oc.GPU_FAULT.search("[drm:hangcheck_handler] *ERROR* 67.5.10.1: hangcheck detected gpu lockup rb 0!"))
        self.assertTrue(oc.GPU_FAULT.search("adreno 3d00000.gpu: [drm:a6xx_gmu_wait_for_idle] *ERROR* GMU timeout"))
        self.assertTrue(oc.GPU_FAULT.search("*** gpu fault: ttbr0=0000000000000000 iova=0000000000000000"))
        self.assertFalse(oc.GPU_FAULT.search("msm_dpu ae01000.display-controller: [drm:dpu_encoder_frame_done_timeout] *ERROR* frame done timeout"))
        self.assertFalse(oc.GPU_FAULT.search("msm_dsi ae94000.dsi: [drm:dsi_cmds2buf_tx] *ERROR* wait for video done timed out"))


def load_powerd():
    loader = importlib.machinery.SourceFileLoader(
        "armada_powerd_oc", str(ROOT / "system_files/usr/libexec/armada/armada-powerd"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


class PowerdTest(unittest.TestCase):
    def setUp(self):
        self.powerd = load_powerd()
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.dir = Path(work.name)
        self.device = FakeDevice(self.dir / "sys")
        self.enterContext(patch.object(self.powerd, "FACTORY_CONFIG_FILE",
                                       ROOT / "system_files/usr/share/armada/power-profiles.conf"))
        self.enterContext(patch.object(self.powerd, "CONFIG_FILE", self.dir / "etc.conf"))
        self.enterContext(patch.object(self.powerd, "STATE_FILE", self.dir / "powerd.state"))
        self.enterContext(patch.object(oc, "LOCK_FILE", self.dir / "lock"))
        self.enterContext(patch.object(oc, "STATE_FILE", self.dir / "overclock.json"))

    def open_limit(self):
        oc.save_state(oc.default_state() | {"clockLimit": {"mhz": 692, "result": "open"}})

    def daemon(self, env=ENV):
        daemon = self.powerd.ArmadaPower.__new__(self.powerd.ArmadaPower)
        daemon.env = dict(env)
        daemon.gpu = self.device.gpu
        daemon.cpu_policies = sorted((self.dir / "sys/devices/system/cpu/cpufreq").glob("policy*"))
        daemon.load_config()
        daemon.underclock_config = {}
        daemon.mode = "game"
        daemon.mode_profiles = {"game": "overclock", "desktop": "balanced"}
        daemon.profile = "overclock"
        daemon.gpu_level = "auto"
        daemon.manual_gpu_clock = 0
        return daemon

    def test_profile_is_offered_only_where_the_device_opts_in(self):
        self.assertEqual(self.daemon().profiles, ["eco", "balanced", "performance", "overclock"])
        self.assertEqual(self.daemon({"ARMADA_GPU_STOCK_MAX_MHZ": "680"}).profiles, ["eco", "balanced", "performance"])
        daemon = self.daemon({"ARMADA_GPU_STOCK_MAX_MHZ": "680"})
        daemon.leave_overclock()
        self.assertEqual(daemon.mode_profiles["game"], "performance")
        self.assertEqual(daemon.profile, "performance")

    def test_generic_and_tuned_gpu_limits(self):
        daemon = self.daemon()
        freqs = daemon.gpu_freqs()
        self.assertEqual(daemon.gpu_stock_max(freqs), 680_000_000)
        self.assertEqual(daemon.resolved_gpu_auto_limits(), (680_000_000, 692_000_000))
        # 794 may come from a tuner that did not see the firmware's limit.
        daemon.profile_config["overclock"]["gpu_max_mhz"] = 794
        self.assertEqual(daemon.resolved_gpu_auto_limits()[1], 692_000_000)
        self.open_limit()
        self.assertEqual(daemon.resolved_gpu_auto_limits()[1], 794_000_000)
        daemon.profile = "performance"
        self.assertEqual(daemon.resolved_gpu_auto_limits(), (680_000_000, 680_000_000))

    def test_steam_manual_clock_stops_at_the_profile_ceiling(self):
        daemon = self.daemon()
        daemon.profile = "performance"
        self.assertEqual(daemon.gpu_manual_max(), 680_000_000)
        daemon.manual_gpu_clock = 1000
        self.assertEqual(daemon.gpu_manual_effective(daemon.gpu_freqs()), 680_000_000)
        daemon.profile = "overclock"
        self.assertEqual(daemon.gpu_manual_max(), 692_000_000)

    def test_the_tuned_voltage_follows_the_profile(self):
        self.open_limit()
        daemon = self.daemon()
        daemon.profile_config["overclock"].update(gpu_max_mhz=692, gpu_undervolt="692:144")
        daemon.apply_gpu_auto()
        self.assertEqual((self.device.pinned(), self.device.cap()), (692, 144))
        # A clock above the tuned one was never tested at this voltage.
        daemon.profile_config["overclock"]["gpu_max_mhz"] = 794
        daemon.apply_gpu_auto()
        self.assertEqual((self.device.pinned(), self.device.cap()), (794, 0))
        daemon.profile_config["overclock"]["gpu_max_mhz"] = 692
        daemon.apply_gpu_auto()
        daemon.profile = "performance"
        daemon.apply_gpu_auto()
        self.assertEqual((self.device.pinned(), self.device.cap()), (680, 0))

    def test_clocks_wait_if_the_voltage_cannot_be_raised(self):
        self.open_limit()
        daemon = self.daemon()
        daemon.profile_config["overclock"].update(gpu_max_mhz=692, gpu_undervolt="692:144")
        daemon.apply_gpu_auto()
        daemon.profile_config["overclock"]["gpu_max_mhz"] = 794
        with patch.object(oc, "set_level_cap", return_value=False):
            daemon.apply_gpu_auto()
        self.assertEqual((self.device.pinned(), daemon.gpu_level_retry), (692, True))
        daemon.apply_gpu_auto()
        self.assertEqual((self.device.pinned(), self.device.cap(), daemon.gpu_level_retry), (794, 0, False))

    def test_malformed_undervolts_are_ignored(self):
        for text in ("", None, "144", "692:", ":144", "692:-1", "a:b"):
            self.assertEqual(oc.undervolt_for(text, 692_000_000), 0, text)
        self.assertEqual(oc.undervolt_for("692:144", 692_999_999), 144)

    def test_tuner_owns_the_clocks_while_it_runs(self):
        daemon = self.daemon()
        daemon.sync_fan_settings = lambda: None
        oc.LOCK_FILE.write_text(f"{os.getpid()}\n")
        (self.device.gpu / "max_freq").write_text("794000000")
        daemon.apply_profile()
        daemon.apply_gpu_auto()
        self.assertEqual((self.device.gpu / "max_freq").read_text(), "794000000")
        oc.LOCK_FILE.unlink()
        self.assertFalse(daemon.tuning())


if __name__ == "__main__":
    unittest.main()
