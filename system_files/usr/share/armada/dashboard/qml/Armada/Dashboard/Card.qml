import QtQuick

Rectangle {
    id: card
    property string title
    property string trailing
    property bool help: false
    signal helpRequested()
    property real padding: Theme.u(12)
    property color tint: "transparent"
    default property alias contents: body.data
    property alias spacing: body.spacing

    color: Theme.card
    radius: Theme.radius
    implicitWidth: Theme.u(200)
    implicitHeight: body.implicitHeight + padding * 2

    Rectangle {
        anchors.fill: parent
        radius: card.radius
        visible: card.tint.a > 0
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: card.tint }
            GradientStop { position: 0.75; color: Qt.rgba(card.tint.r, card.tint.g, card.tint.b, 0) }
        }
    }

    Column {
        id: body
        x: card.padding
        y: card.padding
        width: card.width - card.padding * 2
        spacing: Theme.u(8)

        SectionHeader {
            visible: card.title !== ""
            text: card.title
            trailing: card.trailing
            help: card.help
            onHelpRequested: card.helpRequested()
        }
    }
}
