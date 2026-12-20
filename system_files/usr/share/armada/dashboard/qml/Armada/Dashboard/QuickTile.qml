import QtQuick

Rectangle {
    id: tile
    property string icon
    property string label
    property string status
    property bool active: false
    signal clicked()

    implicitWidth: Theme.u(120)
    implicitHeight: Theme.u(58)
    radius: Theme.radiusLarge
    opacity: enabled ? 1 : 0.5
    color: active ? Theme.accent : Theme.cardRaised
    Behavior on color { ColorAnimation { duration: Theme.durBase; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }

    Rectangle {
        anchors.fill: parent
        radius: parent.radius
        opacity: tile.active ? 1 : 0
        gradient: Gradient {
            GradientStop { position: 0; color: "#33ffffff" }
            GradientStop { position: 1; color: "#00ffffff" }
        }
        Behavior on opacity { NumberAnimation { duration: Theme.durBase } }
    }

    Icon {
        id: glyph
        name: tile.icon
        x: Theme.u(16)
        anchors.verticalCenter: parent.verticalCenter
        width: Theme.u(26)
        height: width
        color: tile.active ? "#ffffff" : Theme.text2
        Behavior on color { ColorAnimation { duration: Theme.durBase; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
    }

    Column {
        anchors.left: glyph.right
        anchors.leftMargin: Theme.u(12)
        anchors.right: parent.right
        anchors.rightMargin: Theme.u(10)
        anchors.verticalCenter: parent.verticalCenter
        spacing: Theme.u(1)
        Label { width: parent.width; text: tile.label; size: 14; strong: true }
        Label {
            width: parent.width
            text: tile.status
            size: 12
            color: tile.active ? "#dceeff" : Theme.text3
        }
    }

    Rectangle {
        anchors.fill: parent
        radius: parent.radius
        color: "#ffffff"
        opacity: tap.pressed ? 0.1 : 0
        Behavior on opacity { NumberAnimation { duration: Theme.durFast } }
    }

    TapHandler {
        id: tap
        onTapped: tile.clicked()
    }
}
