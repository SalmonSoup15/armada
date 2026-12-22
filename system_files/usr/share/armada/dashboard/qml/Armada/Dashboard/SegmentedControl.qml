import QtQuick

Rectangle {
    id: root
    property var model: []
    property int currentIndex: 0
    signal activated(int index)

    width: parent ? parent.width : implicitWidth
    implicitHeight: Theme.u(42)
    radius: Theme.radius
    color: "#2a2e36"
    border.width: 1
    border.color: Theme.divider

    readonly property real segment: width / Math.max(1, model.length)

    Rectangle {
        id: pill
        z: 1
        height: parent.height
        width: root.segment
        x: root.currentIndex * root.segment
        radius: Theme.radius
        color: Theme.accent
        Behavior on x { NumberAnimation { duration: Theme.durBase; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
    }

    Repeater {
        model: Math.max(0, root.model.length - 1)
        Rectangle {
            required property int index
            x: (index + 1) * root.segment
            anchors.verticalCenter: parent.verticalCenter
            width: 1
            height: root.height * 0.6
            color: Theme.cardRaised
        }
    }

    Row {
        z: 2
        Repeater {
            model: root.model
            Item {
                required property int index
                required property var modelData
                width: root.segment
                height: root.height
                opacity: tap.pressed ? 0.6 : 1
                Behavior on opacity { NumberAnimation { duration: Theme.durFast } }

                Label {
                    anchors.centerIn: parent
                    text: parent.modelData
                    size: 14
                    color: parent.index === root.currentIndex ? "#ffffff" : Theme.text2
                    Behavior on color { ColorAnimation { duration: Theme.durBase; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
                }
                TapHandler {
                    id: tap
                    onTapped: if (parent.index !== root.currentIndex) root.activated(parent.index)
                }
            }
        }
    }
}
