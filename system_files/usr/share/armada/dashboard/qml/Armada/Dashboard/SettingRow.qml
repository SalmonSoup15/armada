import QtQuick

Item {
    id: row
    property string label
    property string description
    property string icon
    property bool divider: true
    default property alias control: slot.data

    width: parent ? parent.width : implicitWidth
    implicitHeight: Math.max(Theme.u(50), texts.implicitHeight + Theme.u(14))

    Icon {
        id: glyph
        visible: row.icon !== ""
        name: row.icon
        width: Theme.u(22)
        height: width
        color: Theme.text2
        anchors.left: parent.left
        anchors.verticalCenter: parent.verticalCenter
    }

    Column {
        id: texts
        anchors.left: glyph.visible ? glyph.right : parent.left
        anchors.leftMargin: glyph.visible ? Theme.u(12) : 0
        anchors.right: slot.left
        anchors.rightMargin: Theme.u(12)
        anchors.verticalCenter: parent.verticalCenter
        spacing: Theme.u(2)

        Label { width: parent.width; text: row.label; size: 16; color: Theme.textBody }
        Label {
            width: parent.width
            visible: row.description !== ""
            text: row.description
            size: 12
            color: Theme.text2
            wrapMode: Text.WordWrap
            elide: Text.ElideNone
        }
    }

    Item {
        id: slot
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        width: childrenRect.width
        height: childrenRect.height
    }

    Rectangle {
        visible: row.divider
        anchors.bottom: parent.bottom
        width: parent.width
        height: 1
        color: Theme.divider
    }
}
