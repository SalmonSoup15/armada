import QtQuick

Item {
    id: root
    property string text
    property string trailing
    property bool help: false
    signal helpRequested()

    width: parent ? parent.width : implicitWidth
    implicitHeight: Theme.u(22)

    Label {
        anchors.left: parent.left
        anchors.verticalCenter: parent.verticalCenter
        text: root.text.toUpperCase()
        size: 12
        strong: true
        color: Theme.text
        font.letterSpacing: Theme.u(0.5)
    }
    Label {
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        text: root.trailing
        size: 12
        color: Theme.text3
    }
    Icon {
        objectName: "help"
        visible: root.help
        name: "help"
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        width: Theme.u(18)
        height: width
        color: helpTap.pressed ? Theme.text : Theme.text3
        TapHandler {
            id: helpTap
            margin: Theme.u(12)
            onTapped: root.helpRequested()
        }
    }
}
