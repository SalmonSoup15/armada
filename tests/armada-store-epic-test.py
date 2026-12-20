#!/usr/bin/env python3
"""Armada Store: Epic games from Heroic's legendary, and the anti-cheat switch."""

import json
import os
import pathlib
import sys
import tempfile
import textwrap
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "decky/shared/armada-apps/py_modules"))
sys.path.insert(0, str(ROOT / "decky/armada-store/py_modules"))
os.environ.setdefault("ARMADA_STORE_CATALOG_BASE", str(ROOT / "decky/armada-store"))
import armada_store  # noqa: E402,F401
from armada_store import epic  # noqa: E402

FAKE_EAC = textwrap.dedent("""\
    #!{python}
    import json, os, sys
    if os.environ.get("FAKE_EAC_FAIL"):
        print("armada-eac: an x86 game is still running; quit it first", file=sys.stderr)
        sys.exit(1)
    print(json.dumps({{"action": sys.argv[1], "home": os.environ["HOME"], "available": True}}))
    """)


class Library(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = pathlib.Path(self.tmp.name)
        self.home = base / "home"
        self.config = self.home / ".config/heroic/legendaryConfig/legendary"
        self.config.mkdir(parents=True)
        self.games = base / "Games"
        tool = base / "armada-eac"
        tool.write_text(FAKE_EAC.format(python=sys.executable))
        tool.chmod(0o755)
        self.env = mock.patch.dict(os.environ, {"DECKY_USER_HOME": str(self.home)})
        self.env.start()
        self.tool = mock.patch.object(epic, "EAC_TOOL", str(tool))
        self.tool.start()

    def tearDown(self):
        self.tool.stop()
        self.env.stop()
        self.tmp.cleanup()

    def install(self, app_name, title, executable, eac=False, **extra):
        path = self.games / app_name
        exe = path / executable.replace("\\", "/")
        exe.parent.mkdir(parents=True, exist_ok=True)
        exe.write_bytes(b"MZ")
        if eac:
            (exe.parent / "EasyAntiCheat").mkdir()
        return {app_name: dict({"app_name": app_name, "title": title, "install_path": str(path),
                                "executable": executable, "platform": "Windows", "is_dlc": False}, **extra)}

    def write(self, installed):
        (self.config / "installed.json").write_text(json.dumps(installed))

    def test_lists_installed_windows_games(self):
        installed = {}
        installed.update(self.install("Sugar", "Rocket League", "Binaries/Win64/Launcher.exe", eac=True))
        installed.update(self.install("Fortnite_DLC", "A DLC", "x.exe", is_dlc=True))
        installed.update(self.install("Mac", "Mac Game", "x.app", platform="Mac"))
        installed.update(self.install("bad name", "Odd", "x.exe"))
        installed.update(self.install("Kinglet", "alpha Game", "Game\\Game.exe"))
        installed["Gone"] = {"title": "Gone", "install_path": str(self.games / "Gone"), "executable": "g.exe"}
        self.write(installed)
        (self.config / "user.json").write_text("{}")

        library = epic.library()
        self.assertTrue(library["signedIn"])
        self.assertEqual([g["appName"] for g in library["games"]], ["Kinglet", "Gone", "Sugar"])
        rocket = library["games"][2]
        self.assertTrue(rocket["eac"])
        self.assertEqual(rocket["id"], "epic:Sugar")
        exe = str(self.games / "Sugar/Binaries/Win64/Launcher.exe")
        self.assertEqual(rocket["launch"], {
            "name": "Rocket League",
            "exe": exe,
            "startDir": str(self.games / "Sugar/Binaries/Win64"),
            "launchOptions": "/usr/libexec/armada/armada-game-launch /usr/libexec/armada/armada-epic-launch Sugar %command%",
            "compatTool": "proton_experimental",
        })
        self.assertEqual(library["games"][0]["launch"]["exe"], str(self.games / "Kinglet/Game/Game.exe"))
        self.assertFalse(library["games"][0]["eac"])
        self.assertFalse(library["games"][1]["installed"])
        self.assertEqual(library["runtimeAppid"], 1826330)
        self.assertEqual(library["antiCheat"]["action"], "status")
        self.assertEqual(library["antiCheat"]["home"], str(self.home))

    def test_not_signed_in_and_nothing_installed(self):
        library = epic.library()
        self.assertFalse(library["signedIn"])
        self.assertEqual(library["games"], [])
        (self.config / "installed.json").write_text("not json")
        self.assertEqual(epic.games(), [])

    def test_anti_cheat_switch_and_errors(self):
        self.assertEqual(epic.set_anti_cheat(True)["action"], "enable")
        self.assertEqual(epic.set_anti_cheat(False)["action"], "disable")
        with mock.patch.dict(os.environ, {"FAKE_EAC_FAIL": "1"}):
            with self.assertRaisesRegex(ValueError, "^an x86 game is still running"):
                epic.set_anti_cheat(True)
            self.assertIn("still running", epic.library()["antiCheat"]["error"])
        with mock.patch.object(epic, "EAC_TOOL", "/nonexistent/armada-eac"):
            with self.assertRaisesRegex(ValueError, "armada-eac failed"):
                epic.set_anti_cheat(True)


if __name__ == "__main__":
    unittest.main()
