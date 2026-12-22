import QtQuick

Rectangle {
    id: button
    property string text
    property string icon
    property bool selected: false
    signal tapped()

    width: parent ? parent.width : Theme.u(130)
    height: Theme.u(46)
    radius: Theme.radius
    color: tap.pressed && !selected ? "#0dffffff" : "transparent"

    Rectangle {
        anchors.fill: parent
        opacity: button.selected ? 1 : 0
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: tap.pressed ? "#661a9fff" : "#381a9fff" }
            GradientStop { position: 1; color: "#001a9fff" }
        }
        Behavior on opacity { NumberAnimation { duration: Theme.durBase } }
        Rectangle { width: Theme.u(2); height: parent.height; color: Theme.accent }
    }
    Item {
        anchors.fill: parent
        transformOrigin: Item.Left
        scale: button.selected ? 1.08 : 1
        Behavior on scale { NumberAnimation { duration: Theme.durRow; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeRow } }

        Icon {
            id: glyph
            name: button.icon
            width: Theme.u(18)
            height: width
            x: Theme.u(11)
            anchors.verticalCenter: parent.verticalCenter
            color: button.selected ? Theme.text : Theme.text2
        }
        Label {
            anchors.left: glyph.right
            anchors.leftMargin: Theme.u(9)
            anchors.verticalCenter: parent.verticalCenter
            text: button.text
            size: 15
            color: button.selected ? Theme.text : Theme.text2
        }
    }
    TapHandler {
        id: tap
        onTapped: button.tapped()
    }
}
