import QtQuick

Item {
    id: root
    property real percent: 100
    property bool charging: false
    property color color: Theme.text

    implicitWidth: Theme.u(30)
    implicitHeight: Theme.u(15)

    Rectangle {
        id: body
        width: parent.width - Theme.u(3)
        height: parent.height
        radius: Theme.u(3)
        color: "transparent"
        border.width: Theme.u(1.5)
        border.color: root.color

        Rectangle {
            x: Theme.u(2.5)
            y: Theme.u(2.5)
            height: parent.height - Theme.u(5)
            width: Math.max(0, (parent.width - Theme.u(5)) * root.percent / 100)
            radius: Theme.u(1.5)
            color: root.charging ? Theme.good : root.percent <= 15 ? Theme.hot : root.color
            Behavior on width { NumberAnimation { duration: Theme.durBase } }
        }
    }
    Rectangle {
        anchors.left: body.right
        anchors.verticalCenter: body.verticalCenter
        width: Theme.u(2.5)
        height: parent.height * 0.45
        radius: width / 2
        color: root.color
    }
}
