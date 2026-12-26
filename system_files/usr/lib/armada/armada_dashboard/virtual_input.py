"""A keyboard and a mouse the bottom screen drives, made with uinput.

Only the top screen's gamescope reads input devices, so events land there.
"""
import fcntl
import os
import struct

UINPUT = "/dev/uinput"

UI_DEV_CREATE = 0x5501
UI_DEV_DESTROY = 0x5502
UI_DEV_SETUP = 0x405C5503
UI_SET_EVBIT = 0x40045564
UI_SET_KEYBIT = 0x40045565
UI_SET_RELBIT = 0x40045566

EV_SYN, EV_KEY, EV_REL = 0, 1, 2
REL_X, REL_Y, REL_HWHEEL, REL_WHEEL = 0, 1, 6, 8
REL_WHEEL_HI_RES, REL_HWHEEL_HI_RES = 11, 12
NOTCH = 120
BUS_VIRTUAL = 6

# Main block, then keypad Enter through Delete. Power and media keys stay out:
# logind and Steam act on those from any device.
KEYS = frozenset(range(1, 89)) | frozenset(range(96, 112))
BUTTONS = frozenset((0x110, 0x111, 0x112))


class Device:
    def __init__(self, name, product, keys, rels=()):
        self.fd = os.open(UINPUT, os.O_WRONLY | os.O_NONBLOCK | os.O_CLOEXEC)
        self.keys = keys
        self.down = set()
        try:
            fcntl.ioctl(self.fd, UI_SET_EVBIT, EV_KEY)
            for key in keys:
                fcntl.ioctl(self.fd, UI_SET_KEYBIT, key)
            if rels:
                fcntl.ioctl(self.fd, UI_SET_EVBIT, EV_REL)
            for rel in rels:
                fcntl.ioctl(self.fd, UI_SET_RELBIT, rel)
            fcntl.ioctl(self.fd, UI_DEV_SETUP,
                        struct.pack("HHHH80sI", BUS_VIRTUAL, 0, product, 1, name.encode(), 0))
            fcntl.ioctl(self.fd, UI_DEV_CREATE)
        except OSError:
            os.close(self.fd)
            raise

    def emit(self, *events):
        data = b"".join(struct.pack("llHHi", 0, 0, *event) for event in (*events, (EV_SYN, 0, 0)))
        os.write(self.fd, data)

    def key(self, code, down):
        if code not in self.keys or down == (code in self.down):
            return
        self.emit((EV_KEY, code, int(down)))
        (self.down.add if down else self.down.discard)(code)

    def release_all(self):
        if self.down:
            self.emit(*((EV_KEY, code, 0) for code in sorted(self.down)))
            self.down.clear()


class VirtualInput:
    """Created on first use; the compositor needs a moment to pick them up."""

    def __init__(self):
        self.keyboard = None
        self.mouse = None
        self.rest = {}

    @staticmethod
    def available():
        return os.access(UINPUT, os.W_OK)

    def open(self):
        if self.keyboard is None:
            self.keyboard = Device("Armada Dashboard Keyboard", 1, KEYS)
        if self.mouse is None:
            self.mouse = Device("Armada Dashboard Trackpad", 2, BUTTONS,
                                (REL_X, REL_Y, REL_WHEEL, REL_HWHEEL, REL_WHEEL_HI_RES, REL_HWHEEL_HI_RES))

    def key(self, code, down):
        self.open()
        (self.mouse if code in BUTTONS else self.keyboard).key(code, down)

    def _whole(self, axis, amount):
        # Relative axes are integers; the remainder carries into the next event.
        total = self.rest.get(axis, 0.0) + amount
        whole = int(total)
        self.rest[axis] = total - whole
        return whole

    def move(self, dx, dy):
        self.open()
        events = [(EV_REL, axis, value) for axis, value in
                  ((REL_X, self._whole(REL_X, dx)), (REL_Y, self._whole(REL_Y, dy))) if value]
        if events:
            self.mouse.emit(*events)

    def scroll(self, dx, dy):
        """In wheel notches; positive dy scrolls up."""
        self.open()
        events = []
        for amount, fine, coarse in ((dy, REL_WHEEL_HI_RES, REL_WHEEL), (dx, REL_HWHEEL_HI_RES, REL_HWHEEL)):
            units = self._whole(fine, amount * NOTCH)
            if units:
                events.append((EV_REL, fine, units))
                notches = self._whole(coarse, units / NOTCH)
                if notches:
                    events.append((EV_REL, coarse, notches))
        if events:
            self.mouse.emit(*events)

    def release_all(self):
        self.rest.clear()
        for device in (self.keyboard, self.mouse):
            if device is not None:
                device.release_all()
