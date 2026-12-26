import QtQuick

Page {
    id: page
    required property QtObject backend
    property int mode: 0
    signal closeRequested()

    scrolls: false

    onActiveChanged: if (active) backend.openInput(); else release()
    onModeChanged: release()

    function release() {
        keys.reset();
        pad.reset();
        backend.releaseInput();
    }

    SegmentedControl {
        id: modes
        objectName: "keyboard-mode"
        model: ["Keyboard", "Trackpad"]
        currentIndex: page.mode
        onActivated: i => page.mode = i
    }

    Label {
        visible: !page.backend.inputAvailable
        width: parent.width
        text: "This screen cannot type or point: /dev/uinput is not writable."
        size: 13
        color: Theme.warn
    }

    Item {
        id: surface
        width: parent.width
        height: page.height - y - Theme.u(8)
        enabled: page.backend.inputAvailable
        opacity: enabled ? 1 : 0.4

        TouchKeyboard {
            id: keys
            objectName: "keyboard"
            anchors.fill: parent
            backend: page.backend
            visible: opacity > 0.01
            enabled: page.mode === 0
            opacity: page.mode === 0 ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: Theme.durBase; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
            onCloseRequested: page.closeRequested()
        }
        Trackpad {
            id: pad
            anchors.fill: parent
            backend: page.backend
            visible: opacity > 0.01
            enabled: page.mode === 1
            opacity: page.mode === 1 ? 1 : 0
            Behavior on opacity { NumberAnimation { duration: Theme.durBase; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
        }
    }
}
