import QtQuick

Item {
    id: pad
    required property QtObject backend

    readonly property int leftButton: 0x110
    readonly property int rightButton: 0x111
    readonly property int middleButton: 0x112
    readonly property int tapMs: 220
    readonly property real slop: Theme.u(6)
    readonly property real notch: Theme.u(26)

    property int fingers: 0
    property int most: 0
    property bool moved: false
    property bool dragging: false
    property double startedAt: 0
    property double movedAt: 0
    property double tappedAt: 0
    property real travelX: 0
    property real travelY: 0

    function click(button) {
        backend.sendKey(button, true);
        backend.sendKey(button, false);
    }

    // The caller releases the buttons themselves.
    function reset() {
        fingers = 0;
        most = 0;
        dragging = false;
        tappedAt = 0;
    }

    function down(count) {
        const now = Date.now();
        if (fingers === 0) {
            most = 0;
            moved = false;
            travelX = 0;
            travelY = 0;
            startedAt = now;
            movedAt = now;
            // A second touch right after a tap holds the button, to drag.
            if (now - tappedAt < tapMs) {
                dragging = true;
                backend.sendKey(leftButton, true);
            }
        }
        fingers = count;
        most = Math.max(most, count);
    }

    function move(dx, dy) {
        travelX += dx;
        travelY += dy;
        if (!moved && Math.hypot(travelX, travelY) < slop)
            return;
        moved = true;
        const now = Date.now();
        if (most >= 2) {
            // The page follows the fingers, as on a touchscreen.
            backend.scrollWheel(-dx / notch, dy / notch);
        } else {
            const speed = Math.hypot(dx, dy) / Math.max(4, now - movedAt) / Theme.scale;
            const gain = 0.9 + Math.min(1.8, speed * 1.4);
            backend.movePointer(dx * gain, dy * gain);
        }
        movedAt = now;
    }

    function up(count) {
        fingers = count;
        if (count > 0)
            return;
        const now = Date.now();
        const tap = !moved && now - startedAt < tapMs;
        if (dragging) {
            dragging = false;
            backend.sendKey(leftButton, false);
        } else if (tap) {
            click(most === 1 ? leftButton : most === 2 ? rightButton : middleButton);
        }
        tappedAt = tap && most === 1 ? now : 0;
    }

    // One surface, as on a ThinkPad: the strip above the lines clicks, the rest points.
    Rectangle {
        anchors.fill: parent
        radius: Theme.radiusLarge
        color: Theme.card
        border.width: 1
        border.color: Theme.divider
    }

    Row {
        id: strip
        width: parent.width
        height: Theme.u(64)
        Repeater {
            model: [pad.leftButton, pad.rightButton]
            Item {
                id: side
                required property int modelData
                required property int index
                property bool held: false
                readonly property bool lit: held || (index === 0 && pad.dragging)
                objectName: "mouse-" + modelData
                width: strip.width / 2
                height: strip.height

                function hold(on) {
                    held = on;
                    pad.backend.sendKey(modelData, on);
                }

                Rectangle {
                    anchors.fill: line
                    anchors.topMargin: -Theme.u(40)
                    opacity: side.lit ? 1 : 0
                    gradient: Gradient {
                        GradientStop { position: 0; color: "#001a9fff" }
                        GradientStop { position: 1; color: "#4d1a9fff" }
                    }
                    Behavior on opacity { NumberAnimation { duration: side.lit ? 0 : Theme.durPage; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
                }
                Rectangle {
                    id: line
                    x: side.index === 0 ? Theme.u(20) : Theme.u(10)
                    width: parent.width - Theme.u(30)
                    height: Theme.u(2)
                    anchors.bottom: parent.bottom
                    color: side.lit ? Theme.accentBright : Theme.accent
                }
                MultiPointTouchArea {
                    anchors.fill: parent
                    maximumTouchPoints: 1
                    onPressed: side.hold(true)
                    onReleased: side.hold(false)
                    onCanceled: side.hold(false)
                }
            }
        }
    }

    Rectangle {
        anchors.horizontalCenter: parent.horizontalCenter
        y: Theme.u(14)
        width: Theme.u(1)
        height: strip.height - y
        color: Theme.track
    }

    Item {
        anchors.fill: touchArea
        clip: true
        Repeater {
            model: [touchA, touchB, touchC]
            TouchTrail {
                required property TouchPoint modelData
                anchors.fill: parent
                touch: modelData
            }
        }
    }

    MultiPointTouchArea {
        id: touchArea
        objectName: "trackpad"
        anchors.fill: parent
        anchors.topMargin: strip.height
        maximumTouchPoints: 3
        touchPoints: [TouchPoint { id: touchA }, TouchPoint { id: touchB }, TouchPoint { id: touchC }]
        function count() { return [touchA, touchB, touchC].filter(p => p.pressed).length }
        onPressed: pad.down(count())
        onUpdated: points => {
            let dx = 0, dy = 0;
            for (const p of points) {
                dx += p.x - p.previousX;
                dy += p.y - p.previousY;
            }
            const n = Math.max(1, pad.fingers);
            pad.move(dx / n, dy / n);
        }
        onReleased: pad.up(count())
        onCanceled: {
            pad.moved = true;
            pad.up(0);
        }
    }
}
