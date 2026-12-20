import QtQuick

Item {
    id: root
    property string text
    property string trailing

    width: parent ? parent.width : implicitWidth
    implicitHeight: Theme.u(22)

    Label {
        anchors.left: parent.left
        anchors.verticalCenter: parent.verticalCenter
        text: root.text.toUpperCase()
        size: 11
        strong: true
        color: Theme.text3
        font.letterSpacing: Theme.u(1)
    }
    Label {
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        text: root.trailing
        size: 11
        color: Theme.text3
    }
}
