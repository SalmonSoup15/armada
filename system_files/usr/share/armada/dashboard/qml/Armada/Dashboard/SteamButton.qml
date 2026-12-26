import QtQuick

Rectangle {
    id: button
    property string text
    property color fill: "#26ffffff"
    readonly property alias pressed: tap.pressed
    signal clicked()

    implicitWidth: Math.max(Theme.u(96), label.implicitWidth + Theme.u(36))
    implicitHeight: Theme.u(40)
    radius: Theme.radius
    opacity: enabled ? 1 : 0.5
    color: tap.pressed ? "#ffffff" : fill
    Behavior on color { ColorAnimation { duration: tap.pressed ? 0 : Theme.durBase } }

    Label {
        id: label
        anchors.centerIn: parent
        text: button.text
        size: 14
        color: tap.pressed ? Theme.bg : Theme.textBody
    }
    TapHandler {
        id: tap
        onTapped: button.clicked()
    }
}
