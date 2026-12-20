import QtQuick
import QtQuick.Controls.Basic as Basic

Basic.Slider {
    id: control
    property int notches: 0
    property color fillColor: Theme.accent

    implicitHeight: Theme.u(notches > 0 ? 34 : 28)
    leftPadding: Theme.u(11)
    rightPadding: Theme.u(11)
    topPadding: 0
    bottomPadding: notches > 0 ? Theme.u(8) : 0
    live: true

    background: Item {
        x: control.leftPadding
        y: control.topPadding + control.availableHeight / 2 - height / 2
        width: control.availableWidth
        height: Theme.u(6)

        Rectangle {
            anchors.fill: parent
            radius: height / 2
            color: Theme.track
        }
        Rectangle {
            width: control.visualPosition * parent.width
            height: parent.height
            radius: height / 2
            color: control.fillColor
            Behavior on color { ColorAnimation { duration: Theme.durBase; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
        }
        Repeater {
            model: control.notches
            Rectangle {
                required property int index
                readonly property real pos: control.notches > 1 ? index / (control.notches - 1) : 0
                x: pos * parent.width - width / 2
                y: parent.height + Theme.u(6)
                width: Theme.u(3)
                height: Theme.u(5)
                radius: width / 2
                color: pos <= control.visualPosition + 0.001 ? Theme.accentBright : Theme.track
                Behavior on color { ColorAnimation { duration: Theme.durFast } }
            }
        }
    }

    handle: Rectangle {
        x: control.leftPadding + control.visualPosition * control.availableWidth - width / 2
        y: control.topPadding + control.availableHeight / 2 - height / 2
        width: Theme.u(22)
        height: width
        radius: width / 2
        color: "#ffffff"
        border.width: control.pressed ? Theme.u(3) : 0
        border.color: Theme.accentBright
        scale: control.pressed ? 1.1 : 1
        Behavior on scale { NumberAnimation { duration: Theme.durFast; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
        Behavior on border.width { NumberAnimation { duration: Theme.durFast } }
    }
}
