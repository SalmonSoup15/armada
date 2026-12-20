import QtQuick

// The lower half of the handheld with the bottom screen and the button at each
// of its corners. Each button shows what it does; tapping one selects it.
Item {
    id: root
    property var corners: ({})
    property var actions: ({})
    property var mapping: ({})
    property string selected: ""
    signal picked(string corner)

    implicitHeight: Theme.u(210)

    Rectangle {
        id: body
        anchors.fill: parent
        radius: Theme.u(22)
        gradient: Gradient {
            GradientStop { position: 0; color: "#2a303a" }
            GradientStop { position: 1; color: "#1a1e25" }
        }
        border.color: "#3a414c"
        border.width: Theme.u(1)
    }

    Rectangle {
        id: screen
        anchors.centerIn: parent
        // Whatever the corner chips leave, so their labels stay inside.
        width: Math.max(Theme.u(110), Math.min(parent.width * 0.46, parent.width - 2 * (Theme.u(136) + Theme.u(22))))
        height: parent.height * 0.62
        radius: Theme.u(8)
        color: "#0c0f14"
        border.color: "#313843"
        border.width: Theme.u(2)
        Label {
            anchors.centerIn: parent
            text: "Bottom screen"
            size: 11
            color: Theme.text3
        }
    }

    readonly property var positions: ({
        topLeft: { x: 0, y: 0 },
        topRight: { x: 1, y: 0 },
        bottomLeft: { x: 0, y: 1 },
        bottomRight: { x: 1, y: 1 }
    })

    Repeater {
        model: Object.keys(root.corners)
        Item {
            id: chip
            required property var modelData
            objectName: "corner-" + modelData
            readonly property var info: root.corners[modelData]
            readonly property var pos: root.positions[modelData] || { x: 0, y: 0 }
            readonly property string action: root.mapping[modelData] || info.source
            readonly property bool changed: action !== info.source
            readonly property bool current: root.selected === modelData

            width: Theme.u(136)
            height: Theme.u(58)
            x: pos.x === 0 ? screen.x - width - Theme.u(10) : screen.x + screen.width + Theme.u(10)
            y: pos.y === 0 ? screen.y - Theme.u(4) : screen.y + screen.height - height + Theme.u(4)

            Rectangle {
                id: knob
                width: Theme.u(30)
                height: width
                radius: width / 2
                anchors.verticalCenter: parent.verticalCenter
                x: chip.pos.x === 0 ? parent.width - width : 0
                color: chip.current ? Theme.accent : "#3b424e"
                border.color: chip.current ? Theme.accentBright : "#525a67"
                border.width: Theme.u(2)
                Behavior on color { ColorAnimation { duration: Theme.durBase; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
            }

            Column {
                anchors.verticalCenter: parent.verticalCenter
                anchors.right: chip.pos.x === 0 ? knob.left : undefined
                anchors.left: chip.pos.x === 0 ? undefined : knob.right
                anchors.leftMargin: Theme.u(8)
                anchors.rightMargin: Theme.u(8)
                Label {
                    anchors.right: chip.pos.x === 0 ? parent.right : undefined
                    text: chip.info.label
                    size: 10
                    color: Theme.text3
                }
                Label {
                    anchors.right: chip.pos.x === 0 ? parent.right : undefined
                    text: root.actions[chip.action] || chip.action
                    size: 14
                    strong: true
                    color: chip.current ? Theme.accentBright : chip.changed ? "#ffffff" : Theme.text2
                    Behavior on color { ColorAnimation { duration: Theme.durBase; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
                }
            }

            opacity: tap.pressed ? 0.6 : 1
            Behavior on opacity { NumberAnimation { duration: Theme.durFast } }
            TapHandler {
                id: tap
                margin: Theme.u(6)
                onTapped: root.picked(chip.modelData)
            }
        }
    }
}
