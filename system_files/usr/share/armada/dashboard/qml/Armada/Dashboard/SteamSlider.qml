import QtQuick
import QtQuick.Controls.Basic as Basic

Basic.Slider {
    id: control
    property int notches: 0
    property color fillColor: Theme.accent

    implicitHeight: Theme.u(notches > 0 ? 40 : 30)
    leftPadding: Theme.u(12)
    rightPadding: Theme.u(12)
    topPadding: 0
    bottomPadding: notches > 0 ? Theme.u(12) : 0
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
                y: parent.height + Theme.u(10)
                width: Theme.u(control.notches > 10 ? 2 : 4)
                height: Theme.u(8)
                color: pos <= control.visualPosition + 0.001 ? Theme.accent : Theme.track
                Behavior on color { ColorAnimation { duration: Theme.durFast } }
            }
        }
    }

    handle: Item {
        x: control.leftPadding + control.visualPosition * control.availableWidth - width / 2
        y: control.topPadding + control.availableHeight / 2 - height / 2
        width: Theme.u(24)
        height: width

        Rectangle {
            anchors.centerIn: parent
            width: parent.width + Theme.u(control.pressed ? 6 : 3)
            height: width
            radius: width / 2
            color: control.pressed ? Theme.track : "#26000000"
        }
        Rectangle {
            id: knob
            anchors.fill: parent
            radius: width / 2
            color: "#ffffff"
        }
        NumberAnimation on scale {
            id: pop
            running: false
            from: 1.4
            to: 1
            duration: Theme.durBase
            easing.type: Easing.OutQuad
        }
    }
    onPressedChanged: if (pressed) pop.restart()
}
