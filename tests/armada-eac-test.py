#!/usr/bin/env python3
"""armada_eac: swapping Armada's EAC build of FEX into Steam's FEX tool and back."""

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "system_files/usr/lib/armada"))
import armada_eac  # noqa: E402


def make_tree(path, describe, payload):
    for name in armada_eac.SWAPPED:
        target = path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(f"{payload}:{name}\n")
    (path / "VERSIONS.txt").write_text(f"FEX describe\t{describe}\nFEX bash\tabc\n")


class Swap(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = pathlib.Path(self.tmp.name)
        self.home = base / "home"
        self.steam = self.home / ".local/share/Steam"
        self.tool = self.steam / "steamapps/common/FEX-Emu"
        self.patched = base / "fex-eac"
        make_tree(self.tool, "FEX-2612", "valve")
        # Files the swap never touches.
        (self.tool / "usr/lib/aarch64-linux-gnu/fex-emu/HostThunks").mkdir(parents=True)
        (self.tool / "toolmanifest.vdf").write_text("valve manifest\n")
        make_tree(self.patched, "eac-2611.3", "armada")
        env = {"HOME": str(self.home), "ARMADA_FEX_EAC_DIR": str(self.patched)}
        self.env = mock.patch.dict(os.environ, env)
        self.env.start()
        armada_eac.PATCHED_DIR = self.patched
        self.running = mock.patch.object(armada_eac, "fexserver_running", return_value=False)
        self.running.start()

    def tearDown(self):
        self.running.stop()
        self.env.stop()
        self.tmp.cleanup()

    def content(self, name):
        return (self.tool / name).read_text()

    def test_status_before(self):
        status = armada_eac.status()
        self.assertEqual(status["state"], "valve")
        self.assertTrue(status["available"])
        self.assertFalse(status["enabled"])
        self.assertEqual(status["toolVersion"], "FEX-2612")
        self.assertEqual(status["patchedVersion"], "eac-2611.3")

    def test_enable_swaps_and_backs_up(self):
        status = armada_eac.enable()
        self.assertEqual(status["state"], "installed")
        self.assertTrue(status["enabled"])
        for name in armada_eac.SWAPPED:
            self.assertTrue(self.content(name).startswith("armada:") or name == "VERSIONS.txt", name)
        self.assertEqual(self.content("toolmanifest.vdf"), "valve manifest\n")
        self.assertEqual(armada_eac.describe(armada_eac.backup_dir()), "FEX-2612")
        self.assertEqual(armada_eac.enable()["state"], "installed")

    def test_disable_restores_valve(self):
        armada_eac.enable()
        status = armada_eac.disable()
        self.assertEqual(status["state"], "valve")
        self.assertFalse(status["enabled"])
        self.assertEqual(self.content("usr/bin/FEX"), "valve:usr/bin/FEX\n")
        self.assertEqual(armada_eac.describe(self.tool), "FEX-2612")

    def test_disable_restores_a_partial_swap(self):
        armada_eac.enable()
        (self.tool / "usr/bin/FEXServer").write_text("valve:usr/bin/FEXServer\n")
        self.assertEqual(armada_eac.status()["state"], "valve")
        armada_eac.disable()
        for name in armada_eac.SWAPPED:
            self.assertFalse(armada_eac._same(self.patched / name, self.tool / name), name)
        self.assertEqual(armada_eac.describe(self.tool), "FEX-2612")

    def test_steam_update_is_swapped_again_with_a_new_backup(self):
        armada_eac.enable()
        make_tree(self.tool, "FEX-2701", "valve-new")
        self.assertEqual(armada_eac.status()["state"], "valve")
        self.assertEqual(armada_eac.ensure(), "")
        self.assertEqual(armada_eac.status()["state"], "installed")
        self.assertEqual(armada_eac.describe(armada_eac.backup_dir()), "FEX-2701")
        armada_eac.disable()
        self.assertEqual(self.content("usr/bin/FEX"), "valve-new:usr/bin/FEX\n")

    def test_ensure_does_nothing_unless_enabled(self):
        self.assertIn("off", armada_eac.ensure())
        self.assertEqual(armada_eac.status()["state"], "valve")

    def test_refuses_while_fexserver_runs(self):
        with mock.patch.object(armada_eac, "fexserver_running", return_value=True):
            with self.assertRaises(armada_eac.Busy):
                armada_eac.install()
        self.assertEqual(armada_eac.status()["state"], "valve")
        self.assertFalse(armada_eac.backup_dir().exists())

    def test_partial_swap_is_never_backed_up(self):
        (self.tool / "VERSIONS.txt").write_text((self.patched / "VERSIONS.txt").read_text())
        with self.assertRaisesRegex(RuntimeError, "partial swap"):
            armada_eac.install()
        self.assertFalse(armada_eac.backup_dir().exists())

    def test_partial_swap_completes_when_backup_exists(self):
        armada_eac.enable()
        (self.tool / "usr/bin/FEXServer").write_text("valve:usr/bin/FEXServer\n")
        self.assertEqual(armada_eac.status()["state"], "valve")
        armada_eac.install()
        self.assertEqual(armada_eac.status()["state"], "installed")
        self.assertEqual(armada_eac.describe(armada_eac.backup_dir()), "FEX-2612")

    def test_missing_tool_and_missing_build(self):
        import shutil
        shutil.rmtree(self.tool)
        self.assertEqual(armada_eac.status()["state"], "no-tool")
        with self.assertRaisesRegex(RuntimeError, "not installed"):
            armada_eac.install()
        make_tree(self.tool, "FEX-2612", "valve")
        shutil.rmtree(self.patched)
        self.assertFalse(armada_eac.status()["available"])
        with self.assertRaisesRegex(RuntimeError, "no EAC build"):
            armada_eac.install()

    def test_tool_in_second_library_by_manifest(self):
        import shutil
        shutil.rmtree(self.tool)
        library = pathlib.Path(self.tmp.name) / "sd"
        tool = library / "steamapps/common/FEX Tool"
        make_tree(tool, "FEX-2612", "valve")
        (library / "steamapps/appmanifest_3127680.acf").write_text('"AppState"\n{\n\t"installdir"\t\t"FEX Tool"\n}\n')
        (self.steam / "steamapps").mkdir(parents=True, exist_ok=True)
        (self.steam / "steamapps/libraryfolders.vdf").write_text(
            f'"libraryfolders"\n{{\n\t"1"\n\t{{\n\t\t"path"\t\t"{library}"\n\t}}\n}}\n')
        self.assertEqual(armada_eac.fex_tool(), tool)
        self.assertEqual(armada_eac.enable()["state"], "installed")

    def test_cli_outputs_json(self):
        result = subprocess.run([sys.executable, "-c",
                                 "import sys; sys.path.insert(0, sys.argv[1]); import armada_eac; "
                                 "sys.exit(armada_eac.main(['armada-eac', 'status']))",
                                 str(ROOT / "system_files/usr/lib/armada")],
                                capture_output=True, text=True, env=dict(os.environ))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["state"], "valve")


class Process(unittest.TestCase):
    def test_finds_only_own_fexserver(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = pathlib.Path(tmp)
            (proc / "12").mkdir()
            (proc / "12/comm").write_text("FEXServer\n")
            (proc / "self").mkdir()
            real = pathlib.Path

            def fake(*args):
                if args == ("/proc",):
                    return proc
                return real(*args)
            with mock.patch.object(armada_eac, "Path", side_effect=fake):
                self.assertTrue(armada_eac.fexserver_running())
                os.chmod(proc / "12", 0o755)
                with mock.patch.object(os, "getuid", return_value=os.getuid() + 1):
                    self.assertFalse(armada_eac.fexserver_running())


if __name__ == "__main__":
    unittest.main()
