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
STEPS = [220, 295, 348, 401, 475, 550, 615, 680, 719, 746, 794, 827, 860, 1000]
ENV = {"ARMADA_GPU_STOCK_MAX_MHZ": str(STOCK), "ARMADA_OVERCLOCK": "1"}


class FakeDevice:
    def __init__(self, root, boost=True):
        self.root = Path(root)
        self.gpu = self.root / "class/devfreq/3d00000.gpu"
        self.gpu.mkdir(parents=True)
        (self.gpu / "available_frequencies").write_text(" ".join(str(m * 1_000_000) for m in STEPS) + "\n")
        for name, value in (("governor", "simple_ondemand"), ("min_freq", "220000000"),
                            ("max_freq", "680000000"), ("cur_freq", "220000000")):
            (self.gpu / name).write_text(value)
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

    def boost(self):
        return (self.root / "devices/system/cpu/cpufreq/boost").read_text().strip()


class Chip:
    """A load test outcome by clock: passes up to `limit`, fails above it."""

    def __init__(self, device, limit, both_limit=None, boost_ok=True, hot_at=None, fault_at=None):
        self.device = device
        self.limit = limit
        self.both_limit = both_limit or limit
        self.boost_ok = boost_ok
        self.hot_at = hot_at
        self.fault_at = fault_at
        self.runs = []

    def run(self, mode, seconds, tick):
        mhz = self.device.pinned()
        self.runs.append((mode, mhz, seconds))
        (self.device.gpu / "cur_freq").write_text(str(mhz * 1_000_000))
        if self.hot_at and mhz >= self.hot_at and mode == "gpu":
            self.device.set_temp(106)
        for _ in range(3):
            if not tick():
                self.device.set_temp(45)
                return -1
        if mode == "cpu":
            return 0 if self.boost_ok else 1
        if mode == "both":
            return 0 if mhz <= self.both_limit and (self.boost_ok or self.device.boost() == "0") else 1
        return 0 if mhz <= self.limit else 1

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

    def tuner(self, chip, **kwargs):
        return oc.Tuner(ENV, sys_root=self.dir / "sys", state_path=self.state, lock=self.lock,
                        config=self.config, stress=self.stress, perf_state=self.dir / "perf-state.json",
                        runner=chip.run, kernel_log=chip.log, sleep=lambda _s: None,
                        reload=lambda: self.reloads.append(1), **kwargs)

    def profile(self):
        parser = configparser.ConfigParser(interpolation=None)
        parser.read(self.config)
        return dict(parser["profile.overclock"]) if parser.has_section("profile.overclock") else {}

    def results(self, state):
        return {step["mhz"]: step["result"] for step in state["gpu"]}

    def test_finds_the_last_step_that_passes(self):
        chip = Chip(self.device, limit=794)
        state = self.tuner(chip).run()
        self.assertEqual(state["status"], "passed", state["message"])
        self.assertEqual(state["result"], {"gpuMaxMhz": 794, "cpuBoost": True})
        self.assertEqual(self.results(state), {719: "pass", 746: "pass", 794: "pass", 827: "fail",
                                               860: "untested", 1000: "untested"})
        self.assertEqual(self.profile(), {"gpu_max_mhz": "794", "cpu_boost": "1"})
        # Other sections are kept; the generic step count goes.
        self.assertIn("[profile.eco]", self.config.read_text())
        # Stock first, then each step in order, then the full-load check at the result.
        self.assertEqual([mhz for mode, mhz, _ in chip.runs if mode == "gpu"], [680, 719, 746, 794, 827])
        self.assertEqual(chip.runs[-1][:2], ("both", 794))
        self.assertFalse(self.lock.exists())
        self.assertEqual(self.device.pinned(), STOCK)
        self.assertEqual(self.reloads, [1])
        self.assertIsNone(json.loads(self.state.read_text())["testing"])
        self.assertIn("+114 MHz", state["message"])

    def test_stops_if_stock_clocks_fail(self):
        state = self.tuner(Chip(self.device, limit=600)).run()
        self.assertEqual(state["status"], "failed")
        self.assertIn("stock", state["message"])
        self.assertEqual(self.profile(), {"gpu_overclock_steps": "1"})

    def test_a_driver_fault_fails_the_step(self):
        state = self.tuner(Chip(self.device, limit=1000, fault_at=794)).run()
        self.assertEqual(state["result"]["gpuMaxMhz"], 746)
        self.assertEqual(self.results(state)[794], "fail")
        self.assertIn("hangcheck", state["gpu"][2]["detail"])

    def test_full_load_failure_drops_a_step(self):
        chip = Chip(self.device, limit=794, both_limit=746)
        state = self.tuner(chip).run()
        self.assertEqual(state["result"]["gpuMaxMhz"], 746)
        self.assertEqual(self.results(state)[794], "fail")
        self.assertEqual([mhz for mode, mhz, _ in chip.runs if mode == "both"], [794, 746])

    def test_unstable_boost_is_left_off(self):
        state = self.tuner(Chip(self.device, limit=719, boost_ok=False)).run()
        self.assertEqual(state["result"], {"gpuMaxMhz": 719, "cpuBoost": False})
        self.assertEqual(state["cpuBoost"]["result"], "fail")
        self.assertEqual(self.profile()["cpu_boost"], "0")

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
        self.assertNotIn(794, [mhz for mode, mhz, _ in chip.runs if mode == "gpu"])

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
        self.device.set_temp(70)
        self.assertIn("cool", self.tuner(chip).check())
        self.device.set_temp(45)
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
            chip.runs.append((mode, self.device.pinned(), seconds))
            for second in range(seconds):
                cur.write_text(str((self.device.pinned() if second < 40 else 550) * 1_000_000))
                if not tick():
                    break
            return 0

        tuner.runner = throttles
        state = tuner.run()
        self.assertEqual(state["result"]["gpuMaxMhz"], 794)
        # 40 s at the clock per burst, and half of the 180 s test needed.
        self.assertEqual([mhz for mode, mhz, _ in chip.runs if mode == "both"], [794] * 3)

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
        self.assertEqual(tuner.run()["result"], {"gpuMaxMhz": 794, "cpuBoost": False})

    def test_a_hang_in_the_final_check_does_not_repeat(self):
        chip = Chip(self.device, limit=794)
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
        self.assertEqual(self.results(oc.load_state(self.state))[794], "fail")
        self.assertEqual(self.tuner(chip).run()["result"]["gpuMaxMhz"], 746)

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
        self.assertEqual(daemon.resolved_gpu_auto_limits(), (680_000_000, 719_000_000))
        daemon.profile_config["overclock"]["gpu_max_mhz"] = 794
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
        self.assertEqual(daemon.gpu_manual_max(), 719_000_000)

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
