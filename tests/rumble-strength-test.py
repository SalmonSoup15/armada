#!/usr/bin/env python3
import importlib.machinery
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "system_files/usr/lib/armada"))
loader = importlib.machinery.SourceFileLoader(
    "rumble_control", str(ROOT / "system_files/usr/libexec/armada/armada-control"),
)
spec = importlib.util.spec_from_loader(loader.name, loader)
control = importlib.util.module_from_spec(spec)
loader.exec_module(control)
DROP_IN = ROOT / "system_files/usr/lib/systemd/system/inputplumber.service.d/armada-rumble.conf"


class RumbleStrengthTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.dir = Path(directory.name)
        self.config = self.dir / "rumble.conf"
        self.input = self.dir / "class/input"
        self.add_input("input3", "devices/platform/gamepad", "107030000 0")
        self.add_input("input9", "devices/virtual/input", "107030000 0")
        self.busctl_calls = []
        self.busctl_fails = False
        self.inputplumber_active = True
        for target, replacement in (
            ("RUMBLE_CONFIG", self.config),
            ("INPUT_CLASS", self.input),
            ("busctl", self.fake_busctl),
            ("unit_active", lambda unit: unit == "inputplumber.service" and self.inputplumber_active),
        ):
            mock = patch.object(control, target, replacement)
            mock.start()
            self.addCleanup(mock.stop)

    def add_input(self, name, path, ff):
        device = self.dir / "sys" / path / name
        (device / "capabilities").mkdir(parents=True)
        (device / "capabilities/ff").write_text(ff + "\n")
        self.input.mkdir(parents=True, exist_ok=True)
        (self.input / name).symlink_to(device)
        return device

    def fake_busctl(self, *args, check=True):
        self.busctl_calls.append(args)
        if self.busctl_fails:
            raise subprocess.CalledProcessError(1, ["busctl", *args])
        return ""

    def test_defaults_to_full_strength(self):
        self.assertEqual(control.action_get_rumble({}), {"supported": True, "strength": 100})

    def test_set_saves_and_applies_live(self):
        self.assertEqual(control.action_set_rumble_strength({"strength": 40}), {"supported": True, "strength": 40})
        self.assertEqual(self.config.read_text(), "INPUTPLUMBER_FF_INTENSITY=0.4\n")
        self.assertEqual(self.busctl_calls, [(
            "set-property", "org.shadowblip.InputPlumber", "/org/shadowblip/InputPlumber/Manager",
            "org.shadowblip.InputManager", "ForceFeedbackIntensity", "d", "0.4",
        )])
        for strength, text in ((0, "0"), (100, "1"), (5, "0.05")):
            self.assertEqual(control.action_set_rumble_strength({"strength": strength})["strength"], strength)
            self.assertEqual(self.config.read_text(), f"INPUTPLUMBER_FF_INTENSITY={text}\n")

    def test_saves_without_inputplumber_running(self):
        self.inputplumber_active = False
        self.assertEqual(control.action_set_rumble_strength({"strength": 70})["strength"], 70)
        self.assertEqual(self.busctl_calls, [])

    def test_failed_live_apply_keeps_the_old_setting(self):
        for previous in (None, "INPUTPLUMBER_FF_INTENSITY=0.6\n"):
            if previous is None:
                self.config.unlink(missing_ok=True)
            else:
                self.config.write_text(previous)
            self.busctl_fails = True
            with self.assertRaises(subprocess.CalledProcessError):
                control.action_set_rumble_strength({"strength": 20})
            self.assertEqual(self.config.read_text() if self.config.exists() else None, previous)

    def test_rejects_invalid_strengths(self):
        for bad in (None, True, "50", 50.0, -1, 101):
            with self.assertRaises(ValueError, msg=repr(bad)):
                control.action_set_rumble_strength({"strength": bad})
        self.assertFalse(self.config.exists())
        self.assertEqual(self.busctl_calls, [])

    def test_reads_like_systemd_and_inputplumber(self):
        for text, strength in (
            ("INPUTPLUMBER_FF_INTENSITY=0.25\n", 25),
            ('INPUTPLUMBER_FF_INTENSITY="0.5"\n', 50),
            ("INPUTPLUMBER_FF_INTENSITY=0.2\nINPUTPLUMBER_FF_INTENSITY=0.8\n", 80),
            ("INPUTPLUMBER_FF_INTENSITY=2\n", 100),
            ("INPUTPLUMBER_FF_INTENSITY=-1\n", 0),
            ("INPUTPLUMBER_FF_INTENSITY=loud\n", 100),
            ("INPUTPLUMBER_FF_INTENSITY=nan\n", 100),
            ("INPUTPLUMBER_FF_INTENSITY=0.3\nINPUTPLUMBER_FF_INTENSITY=\n", 100),
            ("# comment\n", 100),
        ):
            self.config.write_text(text)
            self.assertEqual(control.action_get_rumble({})["strength"], strength, repr(text))

    def test_devices_without_a_rumble_motor(self):
        (self.input / "input3").unlink()
        self.add_input("input4", "devices/platform/keys", "0")
        self.assertEqual(control.action_get_rumble({}), {"supported": False, "strength": 100})
        with self.assertRaises(RuntimeError):
            control.action_set_rumble_strength({"strength": 50})
        self.assertFalse(self.config.exists())

    def test_inputplumber_reads_the_saved_file(self):
        self.assertEqual(DROP_IN.read_text(), "[Service]\nEnvironmentFile=-/etc/armada/rumble.conf\n")
        self.assertIn('RUMBLE_CONFIG = Path("/etc/armada/rumble.conf")', Path(loader.path).read_text())


if __name__ == "__main__":
    unittest.main()
