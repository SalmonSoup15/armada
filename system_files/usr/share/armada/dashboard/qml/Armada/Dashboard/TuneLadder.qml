import QtQuick

// One bar per step a tuning run tries: { label, size 0..1, result, active }.
Column {
    id: ladder
    property string title
    property var bars: []
    width: parent ? parent.width : 0
    spacing: Theme.u(6)

    Label { text: ladder.title; size: 13; color: Theme.text2 }

    Item {
        id: area
        width: parent.width
        height: Theme.u(108)
        readonly property real slot: width / Math.max(1, ladder.bars.length)

        Repeater {
            model: ladder.bars
            Item {
                id: step
                required property var modelData
                required property int index
                readonly property bool active: modelData.active === true
                readonly property color tone: modelData.result === "pass" ? Theme.good
                    : modelData.result === "fail" || modelData.result === "blocked" ? Theme.hot
                    : modelData.result === "stock" ? Theme.text3
                    : active ? Theme.accent : Theme.track
                x: index * area.slot
                width: area.slot
                height: area.height

                Rectangle {
                    width: Math.min(parent.width * 0.56, Theme.u(64))
                    anchors.horizontalCenter: parent.horizontalCenter
                    anchors.bottom: caption.top
                    anchors.bottomMargin: Theme.u(6)
                    height: (area.height - Theme.u(24)) * (0.3 + 0.7 * step.modelData.size)
                    radius: Theme.radius
                    color: step.tone
                    opacity: step.modelData.result === "untested" && !step.active ? 0.55 : 1
                    Behavior on color { ColorAnimation { duration: Theme.durPage } }
                    SequentialAnimation on opacity {
                        running: step.active
                        loops: Animation.Infinite
                        NumberAnimation { to: 0.45; duration: 700; easing.type: Easing.InOutSine }
                        NumberAnimation { to: 1; duration: 700; easing.type: Easing.InOutSine }
                    }
                }
                Label {
                    id: caption
                    anchors.bottom: parent.bottom
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: step.modelData.label
                    size: 12
                    strong: step.active
                    color: step.modelData.result === "stock" ? Theme.text3 : Theme.text2
                }
            }
        }
    }
}
