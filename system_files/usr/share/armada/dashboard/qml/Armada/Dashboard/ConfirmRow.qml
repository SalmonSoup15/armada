import QtQuick

// An action that asks for a second tap, for ones that are hard to undo.
SettingRow {
    id: row
    property string action
    property bool armed: false
    signal confirmed()
    divider: false
    opacity: enabled ? 1 : 0.5

    Timer { id: disarm; interval: 3000; onTriggered: row.armed = false }

    Rectangle {
        width: Math.max(Theme.u(96), buttonLabel.implicitWidth + Theme.u(28))
        height: Theme.u(40)
        radius: Theme.radius
        color: row.armed ? Theme.hot : Theme.cardRaised
        Behavior on color { ColorAnimation { duration: Theme.durBase; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
        opacity: tap.pressed ? 0.6 : 1
        Label {
            id: buttonLabel
            anchors.centerIn: parent
            text: row.armed ? "Tap again" : row.action
            size: 14
            strong: row.armed
        }
        TapHandler {
            id: tap
            onTapped: {
                if (row.armed) {
                    row.armed = false;
                    disarm.stop();
                    row.confirmed();
                } else {
                    row.armed = true;
                    disarm.restart();
                }
            }
        }
    }
}
