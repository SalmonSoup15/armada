#!/usr/bin/env python3
"""Drive the dashboard with synthesized touch input against the mock backend."""
import pathlib
import sys

from PySide6.QtCore import QPoint, QPointF
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow
from PySide6.QtTest import QTest
import shiboken6

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "system_files/usr/lib/armada"))
from armada_dashboard.__main__ import load  # noqa: E402
failures = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f" ({detail})" if detail else ""))
    if not ok:
        failures.append(name)


def plain(value):
    return value.toVariant() if hasattr(value, "toVariant") else value


def check_keyboard(app, win, backend, root, touch, item, center, tap):
    KEYS = 5
    SHIFT, CTRL = 42, 29

    def tab():
        return root.property("currentIndex")

    def typed(action):
        backend.setProperty("inputLog", [])
        action()
        return [tuple(int(v) if isinstance(v, float) and v.is_integer() else v for v in entry)
                for entry in plain(backend.property("inputLog"))]

    def keys(*names):
        for name in names:
            tap(center(item("key-" + name)))

    def steam(showing, settle=700):
        backend.setProperty("steamKeyboard", showing)
        QTest.qWait(settle)

    tap(center(item(f"tab-{KEYS}")))
    check("keys tab opens", tab() == KEYS)
    log = typed(lambda: keys("h", "1", "Space"))
    check("keys go down and up", log == [(35, 1), (35, 0), (2, 1), (2, 0), (57, 1), (57, 0)], str(log))
    log = typed(lambda: keys("shift", "a", "b"))
    check("shift applies to one key", log == [(SHIFT, 1), (30, 1), (SHIFT, 0), (30, 0), (48, 1), (48, 0)], str(log))

    def caps():
        spot = center(item("key-shift"))
        for _ in range(2):
            QTest.touchEvent(win, touch).press(0, spot).commit()
            QTest.touchEvent(win, touch).release(0, spot).commit()
            QTest.qWait(60)
        keys("a", "b", "shift")
    log = typed(caps)
    check("double-tapped shift locks", [e for e in log if e[0] == SHIFT] == [(SHIFT, 1), (SHIFT, 0)]
          and log[0] == (SHIFT, 1) and log[-1] == (SHIFT, 0), str(log))

    def held_ctrl():
        ctrl, c, v = (center(item("key-" + k)) for k in ("Ctrl", "c", "v"))
        QTest.touchEvent(win, touch).press(0, ctrl).commit()
        for spot in (c, v):
            QTest.touchEvent(win, touch).stationary(0).press(1, spot).commit()
            QTest.touchEvent(win, touch).stationary(0).release(1, spot).commit()
        QTest.touchEvent(win, touch).release(0, ctrl).commit()
        QTest.qWait(50)
    log = typed(held_ctrl)
    check("a held modifier covers several keys",
          log == [(CTRL, 1), (46, 1), (46, 0), (47, 1), (47, 0), (CTRL, 0)], str(log))

    def rollover():
        a, b = center(item("key-a")), center(item("key-l"))
        QTest.touchEvent(win, touch).press(0, a).commit()
        QTest.touchEvent(win, touch).stationary(0).press(1, b).commit()
        QTest.touchEvent(win, touch).release(0, a).stationary(1).commit()
        QTest.touchEvent(win, touch).release(1, b).commit()
        QTest.qWait(50)
    log = typed(rollover)
    check("two thumbs overlap", log == [(30, 1), (38, 1), (30, 0), (38, 0)], str(log))

    log = typed(lambda: keys("?123", "_", "-", "ABC", "q"))
    check("symbols add their own shift",
          log == [(SHIFT, 1), (12, 1), (SHIFT, 0), (12, 0), (12, 1), (12, 0), (16, 1), (16, 0)], str(log))
    log = typed(lambda: keys("enter"))
    check("Enter is a key while Steam has no keyboard open", log == [(28, 1), (28, 0)], str(log))

    # Trackpad
    tap(center(item("keyboard-mode"), fx=0.75))
    pad = item("trackpad")
    spot = center(pad, 0.4, 0.4)
    log = typed(lambda: tap(spot))
    check("trackpad tap clicks", log == [(0x110, 1), (0x110, 0)], str(log))

    def swipe(fingers, dx, dy):
        spots = [spot + QPoint(i * 160, 0) for i in range(fingers)]
        event = QTest.touchEvent(win, touch)
        for i, p in enumerate(spots):
            event.press(i, p)
        event.commit()
        for step in range(1, 11):
            event = QTest.touchEvent(win, touch)
            for i, p in enumerate(spots):
                event.move(i, p + QPoint(dx * step // 10, dy * step // 10))
            event.commit()
            QTest.qWait(10)
        event = QTest.touchEvent(win, touch)
        for i, p in enumerate(spots):
            event.release(i, p + QPoint(dx, dy))
        event.commit()
        QTest.qWait(300)
    log = typed(lambda: swipe(1, 200, 0))
    moved = sum(e[1] for e in log if e[0] == "move")
    check("one finger moves the pointer", moved > 100 and {e[0] for e in log} == {"move"}, f"{moved:.0f}, {log[:2]}")
    log = typed(lambda: swipe(2, 0, -200))
    scrolled = sum(e[2] for e in log if e[0] == "scroll")
    check("two fingers up scroll down", scrolled < -1 and {e[0] for e in log} == {"scroll"}, f"{scrolled:.1f}")

    def two_tap():
        QTest.touchEvent(win, touch).press(0, spot).press(1, spot + QPoint(160, 0)).commit()
        QTest.touchEvent(win, touch).release(0, spot).release(1, spot + QPoint(160, 0)).commit()
        QTest.qWait(300)
    log = typed(two_tap)
    check("two-finger tap right-clicks", log == [(0x111, 1), (0x111, 0)], str(log))

    def tap_drag():
        QTest.touchEvent(win, touch).press(0, spot).commit()
        QTest.touchEvent(win, touch).release(0, spot).commit()
        QTest.qWait(40)
        swipe(1, 150, 0)
    log = typed(tap_drag)
    check("double-tap and slide drags", log[:3] == [(0x110, 1), (0x110, 0), (0x110, 1)] and log[-1] == (0x110, 0)
          and any(e[0] == "move" for e in log[3:-1]), str(log[:3] + log[-1:]))

    def hold_and_slide():
        left = center(item("mouse-272"))
        QTest.touchEvent(win, touch).press(0, left).commit()
        QTest.touchEvent(win, touch).stationary(0).press(1, spot).commit()
        for step in range(1, 11):
            QTest.touchEvent(win, touch).stationary(0).move(1, spot + QPoint(15 * step, 0)).commit()
            QTest.qWait(10)
        QTest.touchEvent(win, touch).stationary(0).release(1, spot + QPoint(150, 0)).commit()
        QTest.touchEvent(win, touch).release(0, left).commit()
        QTest.qWait(300)
    log = typed(hold_and_slide)
    check("holding the left side while sliding drags", log[0] == (0x110, 1) and log[-1] == (0x110, 0)
          and len(log) > 4 and {e[0] for e in log[1:-1]} == {"move"}, str(log[:2] + log[-1:]))
    log = typed(lambda: tap(center(item("mouse-273"), fx=0.1)))
    check("the right side right-clicks up to the divider", log == [(0x111, 1), (0x111, 0)], str(log))

    # Following Steam's text fields
    page = item("keyboard-page")
    check("the bottom keyboard is claimed", backend.property("keyboardClaim"))
    tap(center(item("tab-3")))
    steam(True)
    check("a text field opens the keyboard", tab() == KEYS and page.property("mode") == 0)
    log = typed(lambda: keys("enter"))
    check("Enter goes through Steam", log == [("enter",)], str(log))
    steam(False, 100)
    steam(True, 500)
    check("moving between fields keeps it open", tab() == KEYS)
    steam(False)
    check("leaving the field returns to the earlier tab", tab() == 3, f"tab {tab()}")

    tap(center(item(f"tab-{KEYS}")))
    page.setProperty("mode", 1)
    steam(True)
    typing = page.property("mode")
    steam(False)
    check("an open trackpad comes back after typing", typing == 0 and tab() == KEYS and page.property("mode") == 1)

    tap(center(item("tab-2")))
    steam(True)
    tap(center(item("tab-0")))
    check("leaving early hands the field to Steam", tab() == 0 and not backend.property("keyboardClaim"))
    tap(center(item(f"tab-{KEYS}")))
    check("coming back claims it again", backend.property("keyboardClaim") and tab() == KEYS)
    tap(center(item("key-hide")))
    QTest.qWait(400)
    check("the hide key ends text entry", tab() == 0 and not backend.property("steamKeyboard"), f"tab {tab()}")

    tap(center(item(f"tab-{KEYS}")))
    log = typed(lambda: (keys("shift"), tap(center(item("tab-1")))))
    check("leaving the tab releases held keys", log[0] == (SHIFT, 1) and log[-1] == ("release",), str(log))

    root.setProperty("blanked", True)
    steam(True)
    woke = not root.property("blanked")
    steam(False)
    check("a dark screen wakes to type, then goes dark again", woke and root.property("blanked") and tab() == 1)
    log = typed(lambda: tap(center(item("tab-0"))))
    check("the waking tap presses nothing", not root.property("blanked") and tab() == 1)

    backend.setProperty("autoKeyboard", False)
    steam(True)
    check("turned off, Steam keeps its keyboard", tab() == 1 and not backend.property("keyboardClaim"))
    steam(False)
    backend.setProperty("autoKeyboard", True)


def main():
    app = QGuiApplication(sys.argv)
    engine = QQmlApplicationEngine()
    root, backend = load(engine, mock=True)
    win = shiboken6.wrapInstance(shiboken6.getCppPointer(root)[0], QQuickWindow)
    touch = QTest.createTouchDevice()
    QTest.qWaitForWindowExposed(win)
    QTest.qWait(600)

    def item(name):
        # Dialogs keep hidden copies of some controls.
        hidden = None
        stack = [win.contentItem()]
        while stack:
            it = stack.pop()
            if it.objectName() == name:
                if it.isVisible():
                    return it
                hidden = hidden or it
            stack.extend(it.childItems())
        if hidden is None:
            raise LookupError(name)
        return hidden

    def every(name):
        stack = [win.contentItem()]
        while stack:
            it = stack.pop()
            if it.objectName() == name:
                yield it
            stack.extend(it.childItems())

    def center(it, fx=0.5, fy=0.5):
        p = it.mapToScene(QPointF(it.width() * fx, it.height() * fy))
        return QPoint(round(p.x()), round(p.y()))

    def tap(pt):
        QTest.touchEvent(win, touch).press(0, pt).commit()
        QTest.qWait(30)
        QTest.touchEvent(win, touch).release(0, pt).commit()
        QTest.qWait(450)

    def drag(a, b, steps=12):
        QTest.touchEvent(win, touch).press(0, a).commit()
        QTest.qWait(20)
        for i in range(1, steps + 1):
            p = QPoint(a.x() + (b.x() - a.x()) * i // steps, a.y() + (b.y() - a.y()) * i // steps)
            QTest.touchEvent(win, touch).move(0, p).commit()
            QTest.qWait(16)
        QTest.touchEvent(win, touch).release(0, b).commit()
        QTest.qWait(450)

    vela = backend.property("vela")
    tap(center(item("quick-framegen"), fx=0.27 + 0.73 * 3.5 / 6))
    framegen = plain(vela.property("game"))["framegen"]
    check("frame generation multiplier picked by touch", framegen["on"] and framegen["mult"] == 3 and framegen["target"] == 0, str(framegen))
    vela.setProperty("installed", False)
    check("no Vela controls without Vela", not item("quick-framegen").isVisible() and not item("vela-framegen").isVisible())
    vela.setProperty("installed", True)

    tap(center(item("tab-1")))
    check("Vela is asked about the running game", vela.property("watch") == backend.property("gameAppid"))
    game = plain(vela.property("game"))
    vela.setProperty("game", {**game, "framegen": {**game["framegen"], "on": False, "ready": False, "installed": False}})
    check("a missing NPU package reads Not installed", "Not installed" in [i.property("status") for i in every("vela-framegen")]
          and not item("vela-framegen").isVisible())
    vela.setProperty("game", {**game, "blocked": "anticheat"})
    check("an anti-cheat game reads Unavailable", "Unavailable" in [i.property("status") for i in every("vela-framegen")])
    check("an anti-cheat game offers no Vela controls", not item("vela-framegen").isVisible() and not item("vela-upscale").isVisible())
    vela.setProperty("game", game)
    tap(center(item("vela-framegen"), fx=5.5 / 6))
    tap(center(item("vela-target"), fx=5 / 6, fy=0.75))
    check("target frame rate picked by touch", plain(vela.property("game"))["framegen"]["target"] == 120)
    tap(center(item("tab-2")))
    check("Vela is left alone when its controls are hidden", vela.property("watch") == "")
    tap(center(item("tab-1")))
    check("tab tap switches page", root.property("currentIndex") == 1, f"index {root.property('currentIndex')}")
    tap(center(item("tab-0")))

    before = backend.property("wifiEnabled")
    tap(center(item("tile-wifi")))
    check("tile tap toggles Wi-Fi", backend.property("wifiEnabled") != before)

    slider = item("slider-brightness")
    start = backend.property("brightness")
    drag(center(slider, 0.55, 0.5), center(slider, 0.36, 0.5))
    after = backend.property("brightness")
    check("slider drag lowers brightness", after < start - 10, f"{start:.0f} -> {after:.0f}")

    check("synced screens share one slider", not item("slider-bottom-brightness").isVisible())
    backend.setProperty("brightnessSync", False)
    check("the bottom screen gets its own when sync is off", item("slider-bottom-brightness").isVisible())
    backend.setProperty("brightnessSync", True)

    tap(center(item("tab-2")))
    wheel = item("hueWheel")
    color_before = backend.property("ledColor")
    ring = 1 - (wheel.property("ring") / 2) / (wheel.width() / 2)
    drag(center(wheel, 0.5 + ring / 2, 0.5), center(wheel, 0.5, 0.5 - ring / 2), steps=16)
    color_after = backend.property("ledColor")
    hue = wheel.property("hue")
    check("hue wheel drag inside a scrolling page changes color",
          color_after != color_before and 0.15 < hue < 0.35, f"{color_before} -> {color_after}, hue {hue:.2f}")

    # Recording
    tap(center(item("tab-4")))
    link = backend.property("recorder")
    tap(center(item("flashback-length"), fx=0.5))
    check("a Flashback length is picked by touch", plain(link.property("state"))["seconds"] == 60)
    tap(center(item("flashback-save")))
    label = item("flashback-label")
    saving = label.property("text")
    QTest.qWait(1000)
    check("the big button saves a clip", saving == "Saving..." and label.property("text") == "Saved"
          and plain(link.property("clips"))[0]["seconds"] == 60, f"{saving} {label.property('text')}")
    tap(center(item("recording-button")))
    check("recording starts and shows its time", plain(link.property("state"))["since"] > 0 and item("recording-time").isVisible())
    tap(center(item("recording-button")))
    QTest.qWait(1000)
    check("and stops", plain(link.property("state"))["since"] == 0)
    tap(center(item("flashback-toggle"), fx=0.97))
    check("Flashback switches off, and cannot be saved then", plain(link.property("state"))["flashback"] is False
          and not item("flashback-save").isEnabled())

    tap(center(item("tab-6")))
    tap(center(item("category-profiles")))
    check("settings: category rail switches by touch", item("settings-page").property("category") == "profiles")

    tap(center(item("category-game")))
    # The FEX preset row: All games' choices are Default, Fast, Compatible, Custom.
    tap(center(item("choice-fex"), fx=3 / 8, fy=0.75))
    tweaks = backend.property("tweaks")
    tweaks = tweaks.toVariant() if hasattr(tweaks, "toVariant") else tweaks
    check("settings: FEX preset picked by touch", tweaks["global"].get("fexProfile") == "fast", str(tweaks["global"]))

    tap(center(item("category-screens")))
    tap(center(item("corner-bottomLeft")))
    tap(center(item("action-QuickAccess")))
    mapping = backend.property("buttonMapping")
    mapping = mapping.toVariant() if hasattr(mapping, "toVariant") else mapping
    check("settings: remap a corner button by touch", mapping.get("bottomLeft") == "QuickAccess", str(mapping))

    tap(center(item("category-profiles")))
    help_sheet = item("cpu-help")
    tap(center(next(i for i in every("help") if i.isVisible())))
    check("the CPU card's help opens", help_sheet.property("open"))
    profile = backend.property("profile")
    tap(QPoint(8, 540))
    check("tapping outside a dialog closes only the dialog", not help_sheet.property("open"))
    tap(center(next(i for i in every("help") if i.isVisible())))
    tap(center(item("tab-0")))
    check("the page behind a dialog takes no taps", root.property("currentIndex") == 6 and backend.property("profile") == profile)
    tap(center(item("cpu-help-close")))

    section = next(i for i in every("overclock-gain"))
    while section.property("profile") is None:
        section = section.parentItem()
    section.setProperty("profile", "overclock")
    QTest.qWait(400)
    check("a tuned chip shows its gain", item("overclock-gain").isVisible())
    check("a capped chip shows voltage steps and no clock steps", item("voltage-ladder").isVisible()
          and not item("clock-ladder").isVisible())
    steps = plain(section.property("gpuSteps"))
    check("clocks above the firmware's limit are not offered", steps[-1] == 692, str(steps))
    oc = plain(backend.property("overclock"))
    backend.setProperty("overclock", oc | {"clockLimit": {"mhz": 692, "result": "open"}})
    QTest.qWait(200)
    check("a chip past the limit shows its clock steps", item("clock-ladder").isVisible()
          and plain(section.property("gpuSteps"))[-1] == 1000)
    backend.setProperty("overclock", oc)

    tap(center(item("category-game")))
    page = item("env-add")
    flick = page.parentItem()
    while not flick.inherits("QQuickFlickable"):
        flick = flick.parentItem()
    flick.setProperty("contentY", flick.property("contentHeight") - flick.height())
    QTest.qWait(200)

    def board_key(name):
        board = item("env-keyboard")
        return next(i for i in every("key-" + name) if board.isAncestorOf(i))
    tap(center(item("env-add")))
    for name in ("d", "x", "Space", "a", "enter", "o", "n", "backspace", "1"):
        tap(center(board_key(name)))
    tap(center(item("env-save")))
    env = plain(backend.property("tweaks"))["global"].get("env")
    check("an environment variable is typed here", env == {"DX_A": "o1"}, str(env))
    check("and nothing was typed on the top screen", not plain(backend.property("inputLog")) or all(
        e == ["release"] for e in plain(backend.property("inputLog"))), str(plain(backend.property("inputLog"))))

    check_keyboard(app, win, backend, root, touch, item, center, tap)

    print(f"{len(failures)} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
