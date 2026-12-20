import QtQuick

SettingRow {
    id: row
    property bool checked: false
    signal toggled(bool on)
    opacity: enabled ? 1 : 0.5

    SteamToggle {
        checked: row.checked
        onToggled: on => row.toggled(on)
    }
}
