import QtQuick

// A labelled set of mutually exclusive options.
Column {
    id: choice
    property string title
    property string note
    property var model: []
    property int currentIndex: 0
    signal activated(int index)

    width: parent ? parent.width : implicitWidth
    spacing: Theme.u(6)
    opacity: enabled ? 1 : 0.5

    Label { text: choice.title; size: 13; color: Theme.text3; visible: choice.title !== "" }
    SegmentedControl {
        width: parent.width
        model: choice.model
        currentIndex: Math.max(0, choice.currentIndex)
        onActivated: i => choice.activated(i)
    }
    Label {
        visible: choice.note !== ""
        width: parent.width
        text: choice.note
        size: 12
        color: Theme.text3
        wrapMode: Text.WordWrap
        elide: Text.ElideNone
    }
}
