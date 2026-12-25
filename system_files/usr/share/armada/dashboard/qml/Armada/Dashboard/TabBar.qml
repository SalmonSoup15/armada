import QtQuick

Rectangle {
    id: bar
    property var tabs: []
    property int currentIndex: 0
    signal selected(int index)

    color: Theme.bg
    // Tabs without a title take only their icon's room.
    readonly property real iconCell: Theme.u(64)
    readonly property int titled: tabs.filter(tab => tab.short !== "").length
    readonly property real cell: (width - iconCell * (tabs.length - titled)) / Math.max(1, titled)
    function cellWidth(index) { return tabs[index] && tabs[index].short === "" ? iconCell : cell }
    function cellX(index) {
        let x = 0;
        for (let i = 0; i < index; i++)
            x += cellWidth(i);
        return x;
    }

    Rectangle {
        width: parent.width
        height: 1
        color: Theme.divider
    }

    Rectangle {
        id: highlight
        height: bar.height
        width: bar.cellWidth(bar.currentIndex)
        x: bar.cellX(bar.currentIndex)
        gradient: Gradient {
            GradientStop { position: 0; color: "#001a9fff" }
            GradientStop { position: 1; color: "#381a9fff" }
        }
        Behavior on width { NumberAnimation { duration: Theme.durRow; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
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
                width: bar.cellWidth(index)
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
                        visible: text !== ""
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
