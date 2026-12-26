import QtQuick
import QtQuick.Shapes

// Stroke icons drawn on a 24x24 grid.
Item {
    id: root
    property string name
    property color color: Theme.text
    property real stroke: 2

    implicitWidth: Theme.u(24)
    implicitHeight: implicitWidth

    readonly property var paths: ({
        bolt: "M13 2 L4 14 L11 14 L10 22 L20 9 L13 9 Z",
        gauge: "M4.5 18 A9 9 0 1 1 19.5 18 M12 14 L16 9 M12 14 L12.01 14",
        bulb: "M9 18.5 L15 18.5 M10 21.5 L14 21.5 M12 3 A6 6 0 0 0 8.5 13.9 C9.3 14.6 9.5 15.3 9.5 16 L14.5 16 C14.5 15.3 14.7 14.6 15.5 13.9 A6 6 0 0 0 12 3 Z",
        chart: "M3 20 L21 20 M4 16 L9 10.5 L13 13.5 L20 5.5 M16 5.5 L20 5.5 L20 9.5",
        wifi: "M2 8.5 A15 15 0 0 1 22 8.5 M5 12 A10.5 10.5 0 0 1 19 12 M8.5 15.5 A5 5 0 0 1 15.5 15.5 M12 19.5 L12.01 19.5",
        bluetooth: "M7 7 L17 17 L12 22 L12 2 L17 7 L7 17",
        fan: "M12 12 C12 6 15.5 3.5 17.8 5.8 C20 8 16.5 11 12 12 C18 12 20.5 15.5 18.2 17.8 C16 20 13 16.5 12 12 C12 18 8.5 20.5 6.2 18.2 C4 16 7.5 13 12 12 C6 12 3.5 8.5 5.8 6.2 C8 4 11 7.5 12 12 Z",
        sun: "M8 12 A4 4 0 1 0 16 12 A4 4 0 1 0 8 12 M12 2 L12 4 M12 20 L12 22 M2 12 L4 12 M20 12 L22 12 M4.9 4.9 L6.3 6.3 M17.7 17.7 L19.1 19.1 M4.9 19.1 L6.3 17.7 M17.7 6.3 L19.1 4.9",
        volume: "M4 9 L8 9 L13 5 L13 19 L8 15 L4 15 Z M16.5 9 A4 4 0 0 1 16.5 15 M19 6.5 A7.5 7.5 0 0 1 19 17.5",
        mic: "M9 5 A3 3 0 0 1 15 5 L15 11 A3 3 0 0 1 9 11 Z M5 11 A7 7 0 0 0 19 11 M12 18 L12 21",
        micOff: "M9 5 A3 3 0 0 1 15 5 L15 11 A3 3 0 0 1 9 11 Z M5 11 A7 7 0 0 0 19 11 M12 18 L12 21 M3 3 L21 21",
        moon: "M20 14.5 A8 8 0 1 1 9.5 4 A6.5 6.5 0 0 0 20 14.5 Z",
        thermo: "M10 14 L10 5 A2 2 0 0 1 14 5 L14 14 A4 4 0 1 1 10 14 Z M12 9 L12 16",
        cpu: "M7 7 L17 7 L17 17 L7 17 Z M10 10 L14 10 L14 14 L10 14 Z M9.5 3 L9.5 7 M14.5 3 L14.5 7 M9.5 17 L9.5 21 M14.5 17 L14.5 21 M3 9.5 L7 9.5 M3 14.5 L7 14.5 M17 9.5 L21 9.5 M17 14.5 L21 14.5",
        gpu: "M3 7 L21 7 L21 17 L3 17 Z M7 12 A3 3 0 1 0 13 12 A3 3 0 1 0 7 12 M16 10 L18 10 M16 14 L18 14",
        memory: "M4 7 L20 7 L20 15 L4 15 Z M8 7 L8 15 M12 7 L12 15 M16 7 L16 15 M6 15 L6 18 M10 15 L10 18 M14 15 L14 18 M18 15 L18 18",
        gamepad: "M7 8 L17 8 A5 5 0 0 1 21.5 15 L20.5 17.5 A2 2 0 0 1 17 18 L15 15.5 L9 15.5 L7 18 A2 2 0 0 1 3.5 17.5 L2.5 15 A5 5 0 0 1 7 8 Z M7 10.5 L7 13.5 M5.5 12 L8.5 12 M16 11 L16.01 11 M18 13 L18.01 13",
        display: "M3 5 L21 5 L21 16 L3 16 Z M9 20 L15 20 M12 16 L12 20",
        check: "M5 12.5 L10 17 L19 7",
        clock: "M3 12 A9 9 0 1 0 21 12 A9 9 0 1 0 3 12 M12 7 L12 12 L15.5 14",
        rewind: "M4 12 A8 8 0 1 0 6.3 6.3 M4 4 L4 9 L9 9 M10.5 8.8 L15.5 12 L10.5 15.2 Z",
        record: "M3 6.5 L15 6.5 L15 17.5 L3 17.5 Z M15 11 L21 7.5 L21 16.5 L15 13",
        gear: "M10.3 5.0 L10.5 2.3 L13.5 2.3 L13.7 5.0 L15.7 5.8 L17.8 4.1 L19.9 6.2 L18.2 8.3 L19.0 10.3 L21.7 10.5 L21.7 13.5 L19.0 13.7 L18.2 15.7 L19.9 17.8 L17.8 19.9 L15.7 18.2 L13.7 19.0 L13.5 21.7 L10.5 21.7 L10.3 19.0 L8.3 18.2 L6.2 19.9 L4.1 17.8 L5.8 15.7 L5.0 13.7 L2.3 13.5 L2.3 10.5 L5.0 10.3 L5.8 8.3 L4.1 6.2 L6.2 4.1 L8.3 5.8 Z M9 12 A3 3 0 1 0 15 12 A3 3 0 1 0 9 12",
        reset: "M4 12 A8 8 0 1 0 6.3 6.3 M4 4 L4 9 L9 9",
        keyboard: "M3 6 L21 6 L21 18 L3 18 Z M7 10 L7.01 10 M10.3 10 L10.31 10 M13.7 10 L13.71 10 M17 10 L17.01 10 M8 14.5 L16 14.5",
        shift: "M12 4 L20 12.5 L15.5 12.5 L15.5 20 L8.5 20 L8.5 12.5 L4 12.5 Z",
        backspace: "M8.5 5.5 L21 5.5 L21 18.5 L8.5 18.5 L3 12 Z M12 9.5 L17 14.5 M17 9.5 L12 14.5",
        enter: "M20 5 L20 13 L5 13 M9 9 L5 13 L9 17",
        left: "M20 12 L4 12 M10 6 L4 12 L10 18",
        right: "M4 12 L20 12 M14 6 L20 12 L14 18",
        up: "M12 20 L12 4 M6 10 L12 4 L18 10",
        down: "M12 4 L12 20 M6 14 L12 20 L18 14",
        help: "M3 12 A9 9 0 1 0 21 12 A9 9 0 1 0 3 12 M9.3 9.6 A2.7 2.7 0 1 1 13.4 11.9 C12.4 12.5 12 13 12 14 M12 17 L12.01 17",
        info: "M3 12 A9 9 0 1 0 21 12 A9 9 0 1 0 3 12 M12 11 L12 16.5 M12 7.5 L12.01 7.5",
        frames: "M8 4 L21 4 L21 15 L8 15 Z M16 15 L16 20 L3 20 L3 9 L8 9",
        library: "M4 4 L10 4 L10 10 L4 10 Z M14 4 L20 4 L20 10 L14 10 Z M4 14 L10 14 L10 20 L4 20 Z M14 14 L20 14 L20 20 L14 20 Z",
        hide: "M5 9 L12 16 L19 9",
        power: "M12 3 L12 12 M7.05 6.05 A7 7 0 1 0 16.95 6.05"
    })

    Shape {
        width: 24
        height: 24
        anchors.centerIn: parent
        scale: Math.min(root.width, root.height) / 24
        preferredRendererType: Shape.CurveRenderer

        ShapePath {
            strokeColor: root.color
            strokeWidth: root.stroke
            fillColor: "transparent"
            capStyle: ShapePath.RoundCap
            joinStyle: ShapePath.RoundJoin
            PathSvg { path: root.paths[root.name] || "" }
        }
    }
}
