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


def main():
    app = QGuiApplication(sys.argv)
    engine = QQmlApplicationEngine()
    root, backend = load(engine, mock=True)
    win = shiboken6.wrapInstance(shiboken6.getCppPointer(root)[0], QQuickWindow)
    touch = QTest.createTouchDevice()
    QTest.qWaitForWindowExposed(win)
    QTest.qWait(600)

    def item(name):
        stack = [win.contentItem()]
        while stack:
            it = stack.pop()
            if it.objectName() == name:
                return it
            stack.extend(it.childItems())
        raise LookupError(name)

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

    tap(center(item("tab-2")))
    wheel = item("hueWheel")
    color_before = backend.property("ledColor")
    ring = 1 - (wheel.property("ring") / 2) / (wheel.width() / 2)
    drag(center(wheel, 0.5 + ring / 2, 0.5), center(wheel, 0.5, 0.5 - ring / 2), steps=16)
    color_after = backend.property("ledColor")
    hue = wheel.property("hue")
    check("hue wheel drag inside a scrolling page changes color",
          color_after != color_before and 0.15 < hue < 0.35, f"{color_before} -> {color_after}, hue {hue:.2f}")

    tap(center(item("tab-4")))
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

    print(f"{len(failures)} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
