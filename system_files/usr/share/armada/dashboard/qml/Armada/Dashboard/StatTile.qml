import QtQuick

Rectangle {
    id: tile
    property string icon
    property string label
    property string value
    property string unit
    property string note
    property color valueColor: Theme.text

    implicitHeight: Theme.u(84)
    radius: Theme.radius
    color: Theme.cardRaised

    Icon {
        id: glyph
        name: tile.icon
        x: Theme.u(12)
        y: Theme.u(12)
        width: Theme.u(18)
        height: width
        color: Theme.text3
    }
    Label {
        anchors.left: glyph.right
        anchors.leftMargin: Theme.u(7)
        anchors.right: parent.right
        anchors.rightMargin: Theme.u(10)
        anchors.verticalCenter: glyph.verticalCenter
        text: tile.label
        size: 12
        color: Theme.text3
    }
    Row {
        x: Theme.u(12)
        anchors.bottom: parent.bottom
        anchors.bottomMargin: tile.note !== "" ? Theme.u(24) : Theme.u(12)
        spacing: Theme.u(4)
        Label {
            text: tile.value
            size: 24
            strong: true
            color: tile.valueColor
            Behavior on color { ColorAnimation { duration: Theme.durBase; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
        }
        Label {
            anchors.baseline: parent.children[0].baseline
            text: tile.unit
            size: 13
            color: Theme.text3
        }
    }
    Label {
        visible: tile.note !== ""
        x: Theme.u(12)
        width: parent.width - Theme.u(24)
        anchors.bottom: parent.bottom
        anchors.bottomMargin: Theme.u(9)
        text: tile.note
        size: 10
        color: Theme.text3
    }
}
