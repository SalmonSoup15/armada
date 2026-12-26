import QtQuick

Item {
    id: root
    property bool checked: false
    signal toggled(bool checked)

    implicitWidth: Theme.u(38)
    implicitHeight: Theme.u(22)

    Rectangle {
        anchors.fill: parent
        radius: height / 2
        color: Theme.track
    }
    // The blue travels with the knob instead of fading in.
    Rectangle {
        width: knob.x + knob.width
        height: parent.height
        radius: height / 2
        color: Theme.accent
        opacity: Math.min(1, knob.x / (root.width - knob.width) * 4)
    }
    Rectangle {
        anchors.centerIn: knob
        width: knob.width + Theme.u(3)
        height: width
        radius: width / 2
        color: "#26000000"
    }
    Rectangle {
        id: knob
        width: root.height
        height: width
        radius: width / 2
        x: root.checked ? root.width - width : 0
        color: "#ffffff"
        Behavior on x { NumberAnimation { duration: Theme.durBase; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeKnob } }
    }

    TapHandler {
        margin: Theme.u(12)
        onTapped: root.toggled(!root.checked)
    }
}
