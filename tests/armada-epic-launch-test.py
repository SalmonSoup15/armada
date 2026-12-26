#!/usr/bin/env python3
"""armada-epic-launch: a fresh Epic login from legendary, appended to Steam's command."""

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import textwrap
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
LAUNCH = ROOT / "system_files/usr/libexec/armada/armada-epic-launch"
LIB = ROOT / "system_files/usr/lib/armada"

# Shaped like legendary 0.21's `launch --json` (vars(LaunchParameters)).
LAUNCH_JSON = {
    "game_executable": "Binaries/Win64/Launcher.exe",
    "game_directory": None,
    "game_parameters": ["-game arg"],
    "egl_parameters": ["-AUTH_LOGIN=unused", "-AUTH_PASSWORD=0123secret", "-AUTH_TYPE=exchangecode",
                       "-epicapp=Sugar", "-epicenv=Prod", "-EpicPortal", "-epicusername=Some Name",
                       "-epicuserid=abcdef", "-epiclocale=en"],
    "user_parameters": ["user's;arg"],
    "launch_command": [],
    "working_directory": "",
    "environment": {},
    "pre_launch_command": "",
    "pre_launch_wait": False,
}

FAKE_LEGENDARY = textwrap.dedent("""\
    #!{python}
    import json, os, sys
    log = os.environ["FAKE_LOG"]
    with open(log, "a") as f:
        f.write(json.dumps({{"argv": sys.argv[1:], "config": os.environ.get("LEGENDARY_CONFIG_PATH"),
                             "preload": os.environ.get("LD_PRELOAD")}}) + "\\n")
    mode = os.environ.get("FAKE_MODE", "ok")
    if mode == "outdated" and "--skip-version-check" not in sys.argv:
        print("[cli] ERROR: Game is out of date, please update or launch with update check skipping!", file=sys.stderr)
        sys.exit(1)
    if mode == "login":
        print("[cli] ERROR: Login failed, cannot continue!", file=sys.stderr)
        sys.exit(1)
    if mode == "garbage":
        print("not json")
        sys.exit(0)
    print(open(os.environ["FAKE_JSON"]).read())
    """)

FAKE_GAME = textwrap.dedent("""\
    #!{python}
    import json, os, sys
    keys = ("PROTON_EAC_RUNTIME", "EAC_LAUNCHERDIR", "PROTON_USE_XALIA")
    json.dump({{"argv": sys.argv[1:], "env": {{k: os.environ.get(k) for k in keys}},
               "vela": sorted(k for k in os.environ if k.startswith("VELA_"))}}, open(os.environ["GAME_OUT"], "w"))
    """)


class Launch(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = pathlib.Path(self.tmp.name)
        self.base = base
        self.home = base / "home"
        (self.home / ".config/heroic/legendaryConfig/legendary").mkdir(parents=True)
        self.game_dir = base / "games/rocketleague"
        (self.game_dir / "Binaries/Win64").mkdir(parents=True)
        self.legendary = base / "legendary"
        self.legendary.write_text(FAKE_LEGENDARY.format(python=sys.executable))
        self.legendary.chmod(0o755)
        self.game = base / "game"
        self.game.write_text(FAKE_GAME.format(python=sys.executable))
        self.game.chmod(0o755)
        self.json = dict(LAUNCH_JSON, game_directory=str(self.game_dir))
        self.write_json()
        self.steam = self.home / ".local/share/Steam"
        self.env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "HOME": str(self.home),
            "PYTHONPATH": str(LIB),
            "ARMADA_LEGENDARY": str(self.legendary),
            "ARMADA_FEX_EAC_DIR": str(base / "no-eac-build"),
            "FAKE_LOG": str(base / "legendary.log"),
            "FAKE_JSON": str(base / "launch.json"),
            "GAME_OUT": str(base / "game.json"),
            "LD_PRELOAD": "/steam/overlay.so",
        }

    def tearDown(self):
        self.tmp.cleanup()

    def write_json(self):
        (self.base / "launch.json").write_text(json.dumps(self.json))

    def run_launch(self, *command, **env):
        command = command or (str(self.game), "/path/Launcher.exe")
        return subprocess.run([sys.executable, str(LAUNCH), "Sugar", *command], capture_output=True, text=True,
                              env=dict(self.env, **env), timeout=60)

    def game_run(self):
        return json.loads((self.base / "game.json").read_text())

    def legendary_calls(self):
        return [json.loads(line) for line in (self.base / "legendary.log").read_text().splitlines()]

    def log_text(self):
        return (self.home / ".local/state/armada/epic-launch.log").read_text()

    def test_appends_arguments_in_legendary_order(self):
        result = self.run_launch()
        self.assertEqual(result.returncode, 0, result.stderr)
        argv = self.game_run()["argv"]
        self.assertEqual(argv[0], "/path/Launcher.exe")
        self.assertEqual(argv[1:], ["-game arg", "user's;arg"] + LAUNCH_JSON["egl_parameters"])
        call = self.legendary_calls()[0]
        self.assertEqual(call["argv"], ["launch", "Sugar", "--json"])
        self.assertEqual(call["config"], str(self.home / ".config/heroic/legendaryConfig/legendary"))
        self.assertIsNone(call["preload"])

    def test_log_never_holds_the_login(self):
        self.run_launch()
        log = self.log_text()
        self.assertNotIn("0123secret", log)
        self.assertNotIn("Some Name", log)
        self.assertNotIn("abcdef", log)
        self.assertIn("-AUTH_PASSWORD=<redacted>", log)
        self.assertNotIn("0123secret", self.run_launch().stderr)

    def test_out_of_date_starts_installed_version(self):
        result = self.run_launch(FAKE_MODE="outdated")
        self.assertEqual(result.returncode, 0, result.stderr)
        calls = [c["argv"] for c in self.legendary_calls()]
        self.assertEqual(calls, [["launch", "Sugar", "--json"], ["launch", "Sugar", "--json", "--skip-version-check"]])
        self.assertIn("Update it in Heroic", self.log_text())

    def test_failed_login_stops_with_a_reason(self):
        result = self.run_launch(FAKE_MODE="login")
        self.assertEqual(result.returncode, 1)
        self.assertFalse((self.base / "game.json").exists())
        self.assertIn("Login failed", self.log_text())
        self.assertIn("Sign in to Epic in Heroic", self.log_text())

    def test_garbage_from_legendary_stops(self):
        self.assertEqual(self.run_launch(FAKE_MODE="garbage").returncode, 1)
        self.assertFalse((self.base / "game.json").exists())

    def test_bad_parameter_types_stop(self):
        self.json["egl_parameters"] = "-AUTH_PASSWORD=x"
        self.write_json()
        self.assertEqual(self.run_launch().returncode, 1)

    def test_no_eac_game_gets_no_eac_environment(self):
        self.run_launch()
        self.assertEqual(self.game_run()["env"], {"PROTON_EAC_RUNTIME": None, "EAC_LAUNCHERDIR": None,
                                                   "PROTON_USE_XALIA": None})

    def test_eac_game_gets_runtime_and_launcher_dir(self):
        (self.game_dir / "Binaries/Win64/EasyAntiCheat").mkdir()
        runtime = self.steam / "steamapps/common/Proton EasyAntiCheat Runtime"
        runtime.mkdir(parents=True)
        compat = str(self.base / "compatdata/1234")
        result = self.run_launch(STEAM_COMPAT_DATA_PATH=compat)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.game_run()["env"], {
            "PROTON_EAC_RUNTIME": str(runtime),
            "EAC_LAUNCHERDIR": compat + "/pfx/drive_c/users/steamuser/AppData/Roaming/EasyAntiCheat",
            "PROTON_USE_XALIA": "0",
        })
        # Anti-cheat support is off, so the launch says why EAC will fail.
        self.assertIn("anti-cheat support is off", self.log_text())

    def test_eac_game_warns_about_arm64_proton_and_missing_runtime(self):
        (self.game_dir / "EasyAntiCheat").mkdir()
        proton = self.base / "armada-proton"
        (proton / "files/bin-arm64").mkdir(parents=True)
        self.run_launch(STEAM_COMPAT_TOOL_PATHS=f"{proton}:/other")
        log = self.log_text()
        self.assertIn("needs the x86-64 Proton", log)
        self.assertIn("EasyAntiCheat Runtime is not installed", log)

    def test_user_settings_win(self):
        (self.game_dir / "EasyAntiCheat").mkdir()
        self.run_launch(PROTON_EAC_RUNTIME="/custom", PROTON_USE_XALIA="1")
        env = self.game_run()["env"]
        self.assertEqual(env["PROTON_EAC_RUNTIME"], "/custom")
        self.assertEqual(env["PROTON_USE_XALIA"], "1")

    def test_vela_layers_stay_out_of_anti_cheat_games(self):
        vela = {"VELA_NPU": "1", "VELA_NPUSR": "1", "VELA_NPUFG": "1", "VELA_NPUFG_STANDBY": "1"}
        self.run_launch(**vela)
        self.assertEqual(self.game_run()["vela"], sorted(vela))
        (self.game_dir / "EasyAntiCheat").mkdir()
        self.run_launch(**vela)
        self.assertEqual(self.game_run()["vela"], [])

    def test_missing_legendary(self):
        result = self.run_launch(ARMADA_LEGENDARY="", PATH="/nonexistent")
        self.assertEqual(result.returncode, 1)
        self.assertIn("install Heroic", self.log_text())

    def test_usage(self):
        result = subprocess.run([sys.executable, str(LAUNCH), "Sugar"], capture_output=True, text=True,
                                env=self.env)
        self.assertEqual(result.returncode, 2)


if __name__ == "__main__":
    unittest.main()
