import QtQuick

Rectangle {
    id: bar
    property var tabs: []
    property int currentIndex: 0
    signal selected(int index)

    color: Theme.rail
    readonly property real cell: width / Math.max(1, tabs.length)

    Rectangle {
        width: parent.width
        height: 1
        color: Theme.divider
    }

    Rectangle {
        id: highlight
        y: Theme.u(7)
        height: bar.height - Theme.u(14)
        width: bar.cell - Theme.u(16)
        x: bar.currentIndex * bar.cell + Theme.u(8)
        radius: Theme.radius
        color: Theme.cardRaised
        Behavior on x { NumberAnimation { duration: Theme.durBase; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }

        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            width: parent.width * 0.4
            height: Theme.u(3)
            radius: height / 2
            color: Theme.accent
        }
    }

    Row {
        anchors.fill: parent

        Repeater {
            model: bar.tabs
            Item {
                id: cellItem
                required property int index
                required property var modelData
                readonly property bool current: index === bar.currentIndex
                objectName: "tab-" + index
                width: bar.cell
                height: bar.height

                Row {
                    anchors.centerIn: parent
                    spacing: Theme.u(8)
                    opacity: tap.pressed ? 0.6 : 1
                    Behavior on opacity { NumberAnimation { duration: Theme.durFast } }

                    Icon {
                        anchors.verticalCenter: parent.verticalCenter
                        name: cellItem.modelData.icon
                        width: Theme.u(22)
                        height: width
                        color: cellItem.current ? "#ffffff" : Theme.text3
                        Behavior on color { ColorAnimation { duration: Theme.durBase; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
                    }
                    Label {
                        anchors.verticalCenter: parent.verticalCenter
                        text: cellItem.modelData.short
                        size: 14
                        strong: cellItem.current
                        color: cellItem.current ? "#ffffff" : Theme.text3
                        Behavior on color { ColorAnimation { duration: Theme.durBase; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
                    }
                }

                TapHandler {
                    id: tap
                    onTapped: bar.selected(cellItem.index)
                }
            }
        }
    }
}
