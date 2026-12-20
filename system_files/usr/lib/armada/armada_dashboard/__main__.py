"""armada-dashboard [--mock] [--page N] [--fullscreen]"""
import argparse
import os
import pathlib
import sys

from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine, QQmlComponent, QQmlEngine

# Installed: /usr/lib/armada/armada_dashboard and /usr/share/armada/dashboard.
QML_DIRS = [
    os.environ.get("ARMADA_DASHBOARD_QML", ""),
    str(pathlib.Path(__file__).resolve().parents[3] / "share/armada/dashboard/qml"),
    "/usr/share/armada/dashboard/qml",
]


def load(engine, mock=False, page=None, fullscreen=False):
    """Load Main on engine with the chosen backend; returns (window, backend)."""
    for d in QML_DIRS:
        if d and (pathlib.Path(d) / "Armada" / "Dashboard" / "qmldir").exists():
            engine.addImportPath(d)
            break
    if not mock:
        from .bridge import Bridge
        engine.bridge = Bridge(engine)
        engine.rootContext().setContextProperty("bridge", engine.bridge)
    component = QQmlComponent(engine)
    component.loadFromModule("Armada.Dashboard", "MockBackend" if mock else "DeviceBackend")
    backend = component.create()
    if backend is None:
        raise RuntimeError(component.errorString())
    # Passed to QML as a property, an unparented object would be collected.
    backend.setParent(engine)
    QQmlEngine.setObjectOwnership(backend, QQmlEngine.ObjectOwnership.CppOwnership)
    engine.backendComponent = component
    engine.backend = backend
    props = {"backend": backend, "fullscreen": fullscreen}
    if page is not None:
        props["currentIndex"] = page
    engine.setInitialProperties(props)
    engine.loadFromModule("Armada.Dashboard", "Main")
    if not engine.rootObjects():
        raise RuntimeError("Main.qml failed to load")
    return engine.rootObjects()[0], backend


def main():
    parser = argparse.ArgumentParser(prog="armada-dashboard")
    parser.add_argument("--mock", action="store_true", help="simulated device data")
    parser.add_argument("--page", type=int)
    parser.add_argument("--fullscreen", action="store_true")
    args = parser.parse_args()
    app = QGuiApplication(sys.argv[:1])
    app.setApplicationName("armada-dashboard")
    engine = QQmlApplicationEngine()
    try:
        load(engine, args.mock, args.page, args.fullscreen)
    except RuntimeError as e:
        print(f"armada-dashboard: {e}", file=sys.stderr)
        return 1
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
