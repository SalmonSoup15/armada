import QtQuick

Rectangle {
    id: bar
    property var tabs: []
    property int currentIndex: 0
    signal selected(int index)

    color: Theme.bg
    readonly property real cell: width / Math.max(1, tabs.length)

    Rectangle {
        width: parent.width
        height: 1
        color: Theme.divider
    }

    Rectangle {
        id: highlight
        height: bar.height
        width: bar.cell
        x: bar.currentIndex * bar.cell
        gradient: Gradient {
            GradientStop { position: 0; color: "#001a9fff" }
            GradientStop { position: 1; color: "#381a9fff" }
        }
        Behavior on x { NumberAnimation { duration: Theme.durRow; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }

        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            width: parent.width
            height: Theme.u(2)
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
                    scale: cellItem.current ? 1.08 : 1
                    Behavior on scale { NumberAnimation { duration: Theme.durRow; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.easeRow } }
                    Behavior on opacity { NumberAnimation { duration: Theme.durFast } }

                    Icon {
                        anchors.verticalCenter: parent.verticalCenter
                        name: cellItem.modelData.icon
                        width: Theme.u(22)
                        height: width
                        color: cellItem.current ? "#ffffff" : Theme.text2
                        Behavior on color { ColorAnimation { duration: Theme.durBase; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
                    }
                    Label {
                        anchors.verticalCenter: parent.verticalCenter
                        text: cellItem.modelData.short
                        size: 14
                        color: cellItem.current ? "#ffffff" : Theme.text2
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
