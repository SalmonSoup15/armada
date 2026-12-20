import QtQuick

Item {
    id: root
    property bool checked: false
    signal toggled(bool checked)

    implicitWidth: Theme.u(46)
    implicitHeight: Theme.u(26)

    Rectangle {
        id: trackRect
        anchors.fill: parent
        radius: height / 2
        color: root.checked ? Theme.accent : Theme.track
        Behavior on color { ColorAnimation { duration: Theme.durBase; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
    }

    Rectangle {
        id: knob
        width: root.height - Theme.u(6)
        height: width
        radius: width / 2
        y: Theme.u(3)
        x: root.checked ? root.width - width - Theme.u(3) : Theme.u(3)
        color: root.checked ? "#ffffff" : Theme.text2
        Behavior on x { NumberAnimation { duration: Theme.durBase; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
        Behavior on color { ColorAnimation { duration: Theme.durBase; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
    }

    TapHandler {
        id: tap
        margin: Theme.u(10)
        onTapped: root.toggled(!root.checked)
    }
}
