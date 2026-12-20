import QtQuick
import QtQuick.Shapes

Item {
    id: root
    property real value: 0
    property real minValue: 0
    property real maxValue: 100
    property string valueText: Math.round(value) + "%"
    property string label
    property color color: Theme.accent
    readonly property real fraction: Math.max(0, Math.min(1, (value - minValue) / (maxValue - minValue)))
    property real shown: fraction
    Behavior on shown { NumberAnimation { duration: 480; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }

    implicitWidth: Theme.u(120)
    implicitHeight: Theme.u(120)

    readonly property real thickness: Theme.u(9)
    readonly property real r: Math.min(width, height) / 2 - thickness / 2

    Shape {
        anchors.fill: parent
        preferredRendererType: Shape.CurveRenderer

        ShapePath {
            strokeColor: Theme.track
            strokeWidth: root.thickness
            fillColor: "transparent"
            capStyle: ShapePath.RoundCap
            PathAngleArc {
                centerX: root.width / 2
                centerY: root.height / 2
                radiusX: root.r
                radiusY: root.r
                startAngle: 135
                sweepAngle: 270
            }
        }
        ShapePath {
            strokeColor: root.color
            strokeWidth: root.thickness
            fillColor: "transparent"
            capStyle: ShapePath.RoundCap
            PathAngleArc {
                centerX: root.width / 2
                centerY: root.height / 2
                radiusX: root.r
                radiusY: root.r
                startAngle: 135
                sweepAngle: Math.max(0.5, 270 * root.shown)
            }
        }
    }

    Column {
        anchors.centerIn: parent
        spacing: 0
        Label {
            anchors.horizontalCenter: parent.horizontalCenter
            text: root.valueText
            size: 22
            strong: true
        }
        Label {
            anchors.horizontalCenter: parent.horizontalCenter
            text: root.label
            size: 11
            color: Theme.text3
        }
    }
}
