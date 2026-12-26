#!/usr/bin/env python3
"""The dashboard's virtual keyboard and mouse: events written to uinput."""
import struct
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "system_files/usr/lib/armada"))
from armada_dashboard import virtual_input as vi  # noqa: E402

EVENT = struct.calcsize("llHHi")
opened, ioctls, written = [], [], []
vi.os.open = lambda path, flags: opened.append(path) or 90 + len(opened)
vi.os.write = lambda fd, data: written.append((fd, data)) or len(data)
vi.fcntl.ioctl = lambda fd, request, arg=0: ioctls.append((fd, request, arg))


def events():
    out = [struct.unpack("llHHi", data[i:i + EVENT])[2:] for _fd, data in written for i in range(0, len(data), EVENT)]
    written.clear()
    return out


SYN = (0, 0, 0)
device = vi.VirtualInput()
assert not opened, "devices are made on first use"
device.key(30, True)
device.key(30, True)
device.key(30, False)
device.key(30, False)
assert events() == [(1, 30, 1), SYN, (1, 30, 0), SYN], "repeats of a state are dropped"
assert opened == [vi.UINPUT] * 2

# Power, sleep and wake keys would let the keyboard switch the device off.
offered = {arg for _fd, request, arg in ioctls if request == vi.UI_SET_KEYBIT}
assert not offered & {116, 142, 143}, offered
device.key(116, True)
assert events() == []

# Slow movement adds up instead of rounding away.
for _ in range(10):
    device.move(0.25, -0.25)
moved = [e for e in events() if e[0] == vi.EV_REL]
assert sum(e[2] for e in moved if e[1] == vi.REL_X) == 2
assert sum(e[2] for e in moved if e[1] == vi.REL_Y) == -2

for _ in range(4):
    device.scroll(0, 0.25)
wheel = events()
assert sum(e[2] for e in wheel if e[1] == vi.REL_WHEEL_HI_RES and e[0] == vi.EV_REL) == 120
assert sum(e[2] for e in wheel if e[1] == vi.REL_WHEEL and e[0] == vi.EV_REL) == 1

# Leaving the tab lets go of everything.
device.key(42, True)
device.key(0x110, True)
events()
device.release_all()
assert events() == [(1, 42, 0), SYN, (1, 0x110, 0), SYN]
print("armada-dashboard input tests passed")
