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

    SteamButton {
        text: row.armed ? "Tap again" : row.action
        fill: row.armed ? Theme.hot : "#26ffffff"
        onClicked: {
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
