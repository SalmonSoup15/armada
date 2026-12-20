import QtQuick

// Armada Control's Settings tab: connectivity, input, sleep and sessions.
Column {
    id: section
    required property QtObject backend
    width: parent ? parent.width : 0
    spacing: Theme.u(10)

    readonly property var system: backend.system
    readonly property var sleepModes: backend.options.sleepModes
    readonly property var sleepLabels: ({ s2idle: "Native", fake: "Fake" })
    readonly property var desktopModes: [{ id: "desktop", label: "Plasma Desktop" }, { id: "mobile", label: "Plasma Mobile" }]

    Card {
        width: parent.width
        title: "Connections"
        enabled: backend.settingsWritable
        opacity: enabled ? 1 : 0.5

        SettingRow {
            label: "SSH"
            description: "Turn on or off in Armada Control"
            icon: "wifi"
            Label { text: section.system.ssh ? "On" : "Off"; size: 15; color: Theme.text2 }
        }
        ToggleRow {
            objectName: "toggle-mtp"
            label: "USB file transfer"
            description: "Until the next restart"
            divider: false
            checked: section.system.mtp === true
            onToggled: on => section.backend.setSystem("mtp", on)
        }
    }

    Card {
        width: parent.width
        title: "Touch and sleep"
        enabled: backend.settingsWritable
        opacity: enabled ? 1 : 0.5
        spacing: Theme.u(10)

        ToggleRow {
            label: "Swipe gestures"
            description: "Swipe in from the screen edges in Game Mode"
            checked: section.system.swipe === true
            onToggled: on => section.backend.setSystem("swipe", on)
        }
        Choice {
            visible: section.sleepModes.length > 1
            title: "Sleep mode"
            note: "Fake sleep turns the screens and controls off but keeps the system running"
            model: section.sleepModes.map(m => section.sleepLabels[m] || m)
            currentIndex: section.sleepModes.indexOf(section.system.sleepMode)
            onActivated: i => section.backend.setSystem("sleepMode", section.sleepModes[i])
        }
    }

    Card {
        width: parent.width
        title: "Sessions"
        enabled: backend.settingsWritable
        opacity: enabled ? 1 : 0.5
        spacing: Theme.u(10)

        Choice {
            title: "Desktop Mode"
            model: section.desktopModes.map(m => m.label)
            currentIndex: section.desktopModes.findIndex(m => m.id === section.system.desktopMode)
            onActivated: i => section.backend.setSystem("desktopMode", section.desktopModes[i].id)
        }
        ConfirmRow {
            label: "Restart Game Mode"
            description: "Closes Steam and any game, then starts Game Mode again"
            action: "Restart"
            onConfirmed: section.backend.restartGameMode()
        }
    }
}
