import QtQuick

Rectangle {
    id: root
    property var model: []
    property int currentIndex: 0
    signal activated(int index)

    width: parent ? parent.width : implicitWidth
    implicitHeight: Theme.u(42)
    radius: Theme.radius
    color: Theme.well

    readonly property real segment: (width - Theme.u(8)) / Math.max(1, model.length)

    Rectangle {
        id: pill
        y: Theme.u(4)
        height: parent.height - Theme.u(8)
        width: root.segment
        x: Theme.u(4) + root.currentIndex * root.segment
        radius: Theme.radius - Theme.u(2)
        gradient: Gradient {
            GradientStop { position: 0; color: Theme.accentBright }
            GradientStop { position: 1; color: Theme.accent }
        }
        Behavior on x { NumberAnimation { duration: Theme.durBase; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
    }

    Row {
        x: Theme.u(4)
        y: Theme.u(4)
        Repeater {
            model: root.model
            Item {
                required property int index
                required property var modelData
                width: root.segment
                height: root.height - Theme.u(8)
                opacity: tap.pressed ? 0.6 : 1
                Behavior on opacity { NumberAnimation { duration: Theme.durFast } }

                Label {
                    anchors.centerIn: parent
                    text: parent.modelData
                    size: 14
                    strong: parent.index === root.currentIndex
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
