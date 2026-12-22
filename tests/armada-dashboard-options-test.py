#!/usr/bin/env python3
"""The dashboard names non-Steam games, such as Epic ones, from Steam's shortcuts.vdf."""
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "system_files/usr/lib/armada"))
from armada_dashboard import options  # noqa: E402


def entry(index, appid, name):
    return (b"\x00" + str(index).encode() + b"\x00\x02appid\x00" + appid.to_bytes(4, "little")
            + b"\x01AppName\x00" + name.encode() + b"\x00\x01Exe\x00x\x00\x08")


with tempfile.TemporaryDirectory() as home:
    assert options.shortcut_name(home, "3000000001") == ""
    path = Path(home) / ".local/share/Steam/userdata/123/config/shortcuts.vdf"
    path.parent.mkdir(parents=True)
    # An appid may hold bytes that mean something in a regular expression.
    odd = int.from_bytes(b".*+\x80", "little")
    path.write_bytes(b"\x00shortcuts\x00" + entry(0, 3000000001, "Rocket League") + entry(1, odd, "Caf\u00e9") + b"\x08\x08")
    assert options.shortcut_name(home, "3000000001") == "Rocket League"
    assert options.shortcut_name(home, str(odd)) == "Caf\u00e9"
    assert options.shortcut_name(home, "3000000002") == ""
    assert options.shortcut_name(home, "") == ""
    assert options.shortcut_name(home, str(1 << 40)) == ""
print("armada-dashboard options tests passed")
