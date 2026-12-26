#!/usr/bin/env python3
"""Run the dashboard off the device, by default against the mock backend.

  run.py                      open the window
  run.py --page 2             start on a tab (0 quick, 1 power, 2 lighting, 3 monitor, 4 settings)
  run.py --settings system    start on a Settings category (game, profiles, controller, system, screens, about)
  run.py --set profile='"overclock"'   set a backend property (JSON) first; repeatable
  run.py --call startOverclockTune     call a backend function after loading; repeatable
  run.py --grab out.png       save a screenshot after the entrance animations settle
  run.py --frames dir --to 1  save frames while switching from --page to --to
  run.py --device             use the device backend (needs D-Bus and sysfs)
"""
import argparse
import json
import pathlib
import sys

from PySide6.QtCore import QMetaObject, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow
import shiboken6

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "system_files/usr/lib/armada"))
from armada_dashboard.__main__ import load  # noqa: E402


def find_item(item, name):
    if item.objectName() == name:
        return item
    for child in item.childItems():
        found = find_item(child, name)
        if found is not None:
            return found
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--page", type=int, default=0)
    parser.add_argument("--grab")
    parser.add_argument("--frames")
    parser.add_argument("--to", type=int, default=1)
    parser.add_argument("--settle", type=int, default=2500, help="ms before capturing")
    parser.add_argument("--device", action="store_true")
    parser.add_argument("--settings")
    parser.add_argument("--set", action="append", default=[], metavar="NAME=JSON")
    parser.add_argument("--call", action="append", default=[], metavar="FUNCTION")
    args = parser.parse_args()

    app = QGuiApplication(sys.argv)
    engine = QQmlApplicationEngine()
    try:
        root, backend = load(engine, mock=not args.device, page=6 if args.settings else args.page)
    except RuntimeError as e:
        print(e, file=sys.stderr)
        return 1
    win = shiboken6.wrapInstance(shiboken6.getCppPointer(root)[0], QQuickWindow)
    for assignment in args.set:
        name, _, value = assignment.partition("=")
        backend.setProperty(name, json.loads(value))
    for function in args.call:
        QMetaObject.invokeMethod(backend, function)
    if args.settings:
        page = find_item(win.contentItem(), "settings-page")
        if page is None:
            print("no settings page", file=sys.stderr)
            return 1
        page.setProperty("category", args.settings)

    if args.grab:
        def grab():
            win.grabWindow().save(args.grab)
            app.quit()
        QTimer.singleShot(args.settle, grab)

    if args.frames:
        out = pathlib.Path(args.frames)
        out.mkdir(parents=True, exist_ok=True)
        frame = {"n": 0}

        def shoot():
            win.grabWindow().save(str(out / f"frame-{frame['n']:02d}.png"))
            frame["n"] += 1
            if frame["n"] == 1:
                win.setProperty("currentIndex", args.to)
            if frame["n"] >= 14:
                timer.stop()
                app.quit()

        timer = QTimer()
        timer.setInterval(70)
        timer.timeout.connect(shoot)
        QTimer.singleShot(args.settle, timer.start)

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
