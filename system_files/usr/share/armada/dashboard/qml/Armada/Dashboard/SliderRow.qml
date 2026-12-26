import QtQuick

// Label and value above the slider, or with compact, all on one line. While
// dragged the handle ignores the source; on release it shows the source again,
// so a write that failed or was clamped snaps back.
Item {
    id: row
    property string label
    property string icon
    property bool compact: false
    property real value: 0
    property alias from: slider.from
    property alias to: slider.to
    property alias stepSize: slider.stepSize
    property alias snapMode: slider.snapMode
    property alias notches: slider.notches
    property alias pressed: slider.pressed
    property var format: v => Math.round(v) + "%"
    signal moved(real value)

    readonly property real lineH: Theme.u(compact ? 44 : 26)
    width: parent ? parent.width : implicitWidth
    opacity: enabled ? 1 : 0.5
    implicitHeight: compact ? lineH : lineH + Theme.u(4) + slider.implicitHeight

    Icon {
        id: glyph
        visible: row.icon !== ""
        name: row.icon
        width: Theme.u(20)
        height: width
        color: Theme.text2
        y: (row.lineH - height) / 2
    }
    Label {
        id: caption
        anchors.left: glyph.visible ? glyph.right : parent.left
        anchors.leftMargin: glyph.visible ? Theme.u(10) : 0
        width: row.compact ? Theme.u(124) : implicitWidth
        height: row.lineH
        text: row.label
        size: 16
        color: Theme.textBody
    }
    Label {
        id: valueText
        anchors.right: parent.right
        width: row.compact ? Theme.u(52) : implicitWidth
        height: row.lineH
        horizontalAlignment: Text.AlignRight
        text: row.format(slider.value)
        size: 15
        strong: true
        color: slider.pressed ? Theme.text : Theme.text2
        Behavior on color { ColorAnimation { duration: Theme.durFast } }
    }

    SteamSlider {
        id: slider
        x: row.compact ? caption.x + caption.width : 0
        width: row.compact ? valueText.x - x - Theme.u(6) : row.width
        height: row.compact ? row.lineH : implicitHeight
        y: row.compact ? 0 : row.lineH + Theme.u(4)
        onMoved: row.moved(value)
    }

    Binding {
        target: slider
        property: "value"
        value: row.value
        when: !slider.pressed
        restoreMode: Binding.RestoreNone
    }
}
