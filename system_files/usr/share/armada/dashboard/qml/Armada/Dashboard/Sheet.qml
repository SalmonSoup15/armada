import QtQuick

// A dialog over the whole dashboard. It moves to the window while open, since
// its owner sits inside a clipped, scrolling page.
Item {
    id: sheet
    property bool open: false
    property string title
    property real panelWidth: Theme.u(560)
    property bool fills: false
    default property alias contents: body.data
    signal dismissed()

    visible: opacity > 0
    opacity: open ? 1 : 0
    z: 900
    Behavior on opacity { NumberAnimation { duration: sheet.open ? Theme.durPage : Theme.durFast; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }

    onOpenChanged: {
        if (!open)
            return;
        let top = parent;
        while (top.parent)
            top = top.parent;
        parent = top;
        width = Qt.binding(() => sheet.parent.width);
        height = Qt.binding(() => sheet.parent.height);
        x = 0;
        y = 0;
    }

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
