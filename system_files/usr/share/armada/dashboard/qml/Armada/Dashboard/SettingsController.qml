import QtQuick

// Armada Control's Controller tab: InputPlumber's emulated controller, the gyro and vibration.
Column {
    id: section
    required property QtObject backend
    width: parent ? parent.width : 0
    spacing: Theme.u(10)

    Throttle { id: rumbleWrites; onFire: v => section.backend.setSystem("rumble", v) }

    readonly property var system: backend.system
    readonly property var types: backend.options.controllerTypes
    readonly property var orientations: [
        { id: "default", label: "Default" }, { id: "pitch-roll", label: "Pitch + Roll" },
        { id: "pitch-yaw", label: "Pitch + Yaw" }, { id: "roll-yaw", label: "Roll + Yaw" }
    ]

    Card {
        width: parent.width
        title: "Controller"
        enabled: backend.settingsWritable
        opacity: enabled ? 1 : 0.5
        spacing: Theme.u(10)

        Choice {
            objectName: "choice-controller"
            visible: section.types.length > 1
            title: "Emulate"
            note: "Games see this controller. Changing it reconnects the controls."
            model: section.types.map(t => t.label)
            currentIndex: section.types.findIndex(t => t.id === section.system.controllerType)
            onActivated: i => section.backend.setSystem("controllerType", section.types[i].id)
        }
        ToggleRow {
            visible: section.system.gyroSupported === true
            label: "Gyro"
            checked: section.system.gyro === true
            onToggled: on => section.backend.setSystem("gyro", on)
        }
        Choice {
            visible: section.system.gyroSupported === true && section.system.gyro === true
            title: "Gyro orientation"
            readonly property bool custom: section.orientations.findIndex(o => o.id === section.system.gyroOrientation) < 0
            model: section.orientations.map(o => o.label).concat(custom ? ["Custom"] : [])
            currentIndex: custom ? section.orientations.length
                                 : section.orientations.findIndex(o => o.id === section.system.gyroOrientation)
            onActivated: i => { if (i < section.orientations.length) section.backend.setSystem("gyroOrientation", section.orientations[i].id) }
        }
        SliderRow {
            objectName: "slider-rumble"
            visible: section.system.rumbleSupported === true
            label: "Vibration"
            from: 0
            to: 100
            stepSize: 5
            value: typeof section.system.rumble === "number" ? section.system.rumble : 100
            format: v => Math.round(v) === 0 ? "Off" : Math.round(v) + "%"
            onMoved: v => rumbleWrites.push(Math.round(v))
        }
        SettingRow {
            label: "Stick calibration"
            description: "Calibrate in Armada Control; it reads the sticks while you move them"
            divider: false
        }
    }
}
