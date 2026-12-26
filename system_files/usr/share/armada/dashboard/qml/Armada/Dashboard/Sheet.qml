import QtQuick

// A dialog over the whole dashboard. Its layer moves to the window while open,
// since its owner sits inside a clipped, scrolling page.
Item {
    id: sheet
    property bool open: false
    property string title
    property real panelWidth: Theme.u(560)
    property bool fills: false
    default property alias contents: body.data
    signal dismissed()

    onOpenChanged: {
        if (!open)
            return;
        let top = sheet;
        while (top.parent)
            top = top.parent;
        layer.parent = top;
    }

    // Not the sheet itself: a Column hides a child it skips from touches, and with
    // Qt 6.12 that outlasts moving the child elsewhere.
    Item {
        id: layer
        width: parent ? parent.width : 0
        height: parent ? parent.height : 0
        visible: opacity > 0
        opacity: sheet.open ? 1 : 0
        z: 900
        Behavior on opacity { NumberAnimation { duration: sheet.open ? Theme.durPage : Theme.durFast; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }

        Rectangle {
            anchors.fill: parent
            color: "#cc000000"
            MouseArea { anchors.fill: parent; onClicked: sheet.dismissed() }
        }

        Rectangle {
            anchors.centerIn: parent
            width: Math.min(sheet.panelWidth, parent.width - Theme.u(32))
            height: sheet.fills ? parent.height - Theme.u(32) : Math.min(body.implicitHeight + Theme.u(40), parent.height - Theme.u(32))
            radius: Theme.radius
            color: Theme.bg
            border.width: Theme.u(2)
            border.color: Theme.card
            scale: sheet.open ? 1 : 0.96
            Behavior on scale { NumberAnimation { duration: Theme.durPage; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }

            MouseArea { anchors.fill: parent }

            Column {
                id: body
                x: Theme.u(20)
                y: Theme.u(20)
                width: parent.width - Theme.u(40)
                height: sheet.fills ? parent.height - Theme.u(40) : implicitHeight
                spacing: Theme.u(12)

                Label { width: parent.width; text: sheet.title; size: 20; strong: true }
            }
        }
    }
}
