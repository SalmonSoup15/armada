#!/usr/bin/env python3
"""The bottom-screen settings Armada Control offers in Steam."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "decky/armada-control/py_modules"))
from armada_control import bottom_screen  # noqa: E402


class BottomScreenTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        home = Path(work.name)
        self.prefs = home / ".config/armada/dashboard.json"
        self.enterContext(patch.object(bottom_screen, "USER_HOME", home))
        self.enterContext(patch.object(bottom_screen, "PREFS", self.prefs))

    def test_preferences_are_saved_for_the_dashboard(self):
        self.assertEqual(bottom_screen.preferences(), bottom_screen.DEFAULTS)
        bottom_screen.set_preference("dimSeconds", 60)
        self.prefs.write_text(json.dumps(json.loads(self.prefs.read_text()) | {"later": 1}))
        saved = bottom_screen.set_preference("autoKeyboard", False)
        self.assertEqual((saved["dimSeconds"], saved["autoKeyboard"]), (60, False))
        self.assertEqual(json.loads(self.prefs.read_text())["later"], 1, "keys it does not know are kept")
        self.assertEqual([p.name for p in self.prefs.parent.iterdir()], ["dashboard.json"])
        self.assertEqual(self.prefs.stat().st_mode & 0o777, 0o644)

    def test_bad_values_are_refused_and_ignored(self):
        for key, value in (("dimSeconds", 45), ("dimSeconds", True), ("startPage", 7), ("startPage", -1),
                           ("clock24", 1), ("other", True)):
            with self.assertRaises(ValueError, msg=(key, value)):
                bottom_screen.set_preference(key, value)
        self.prefs.parent.mkdir(parents=True)
        self.prefs.write_text('{"startPage": 99, "clock24": true}')
        self.assertEqual(bottom_screen.preferences(), bottom_screen.DEFAULTS | {"clock24": True})
        self.prefs.write_text("not json")
        self.assertEqual(bottom_screen.preferences(), bottom_screen.DEFAULTS)

    def test_buttons_come_from_the_daemon_only_with_a_bottom_screen(self):
        buttons = {"corners": {"topLeft": {"label": "Select", "source": "Select"}}, "actions": {"None": "Nothing"},
                   "mapping": {"topLeft": "None"}}
        with patch.object(bottom_screen, "call", return_value=buttons) as call:
            with patch.object(bottom_screen, "has_bottom_screen", return_value=True):
                self.assertEqual(bottom_screen.options()["mapping"], {"topLeft": "None"})
            call.reset_mock()
            with patch.object(bottom_screen, "has_bottom_screen", return_value=False):
                self.assertEqual(bottom_screen.options()["corners"], {})
            call.assert_not_called()
            self.assertEqual(bottom_screen.set_buttons({"topLeft": "None"}), {"topLeft": "None"})


if __name__ == "__main__":
    unittest.main()
