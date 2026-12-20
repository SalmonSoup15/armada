import QtQuick
import QtQuick.Shapes

// Hue ring. 0 is red at three o'clock, increasing counter-clockwise to match
// ConicalGradient.
Item {
    id: root
    property real hue: 0
    property real dragHue: 0
    readonly property real knobHue: drag.active ? dragHue : hue
    property color centerColor: Qt.hsva(hue, 1, 1, 1)
    signal moved(real hue)
    signal released()

    implicitWidth: Theme.u(190)
    implicitHeight: implicitWidth

    readonly property real ring: Theme.u(26)
    readonly property real outer: Math.min(width, height) / 2
    readonly property real inner: outer - ring
    readonly property real mid: outer - ring / 2

    Shape {
        anchors.fill: parent
        preferredRendererType: Shape.CurveRenderer

        ShapePath {
            strokeColor: "transparent"
            fillRule: ShapePath.OddEvenFill
            fillGradient: ConicalGradient {
                centerX: root.width / 2
                centerY: root.height / 2
                angle: 0
                GradientStop { position: 0.000; color: "#ff0000" }
                GradientStop { position: 0.167; color: "#ffff00" }
                GradientStop { position: 0.333; color: "#00ff00" }
                GradientStop { position: 0.500; color: "#00ffff" }
                GradientStop { position: 0.667; color: "#0000ff" }
                GradientStop { position: 0.833; color: "#ff00ff" }
                GradientStop { position: 1.000; color: "#ff0000" }
            }
            PathAngleArc {
                centerX: root.width / 2; centerY: root.height / 2
                radiusX: root.outer; radiusY: root.outer
                startAngle: 0; sweepAngle: 360
                moveToStart: true
            }
            PathAngleArc {
                centerX: root.width / 2; centerY: root.height / 2
                radiusX: root.inner; radiusY: root.inner
                startAngle: 0; sweepAngle: 360
                moveToStart: true
            }
        }
    }

    Rectangle {
        anchors.centerIn: parent
        width: root.inner * 2 - Theme.u(22)
        height: width
        radius: width / 2
        color: root.centerColor
        Behavior on color { ColorAnimation { duration: Theme.durBase; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
    }

    Rectangle {
        readonly property real a: root.knobHue * 2 * Math.PI
        width: root.ring + Theme.u(8)
        height: width
        radius: width / 2
        x: root.width / 2 + root.mid * Math.cos(a) - width / 2
        y: root.height / 2 - root.mid * Math.sin(a) - height / 2
        color: Qt.hsva(root.knobHue, 1, 1, 1)
        border.color: "#ffffff"
        border.width: Theme.u(4)
        scale: drag.active ? 1.2 : 1
        Behavior on scale { NumberAnimation { duration: Theme.durFast; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
    }

    function hueAt(px, py) {
        let h = Math.atan2(-(py - height / 2), px - width / 2) / (2 * Math.PI);
        return h < 0 ? h + 1 : h;
    }

    DragHandler {
        id: drag
        target: null
        onCentroidChanged: if (active) {
            root.dragHue = root.hueAt(centroid.position.x, centroid.position.y);
            root.moved(root.dragHue);
        }
        onActiveChanged: if (!active) root.released()
    }
    TapHandler {
        onTapped: (point) => {
            root.moved(root.hueAt(point.position.x, point.position.y));
            root.released();
        }
    }
}
