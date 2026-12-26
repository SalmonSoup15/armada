import QtQuick

Page {
    id: page
    objectName: "settings-page"
    required property QtObject backend
    property string corner: ""
    property string category: "game"
    readonly property string gameShown: category === "game" && gameSection.isGame ? gameSection.scope : ""

    readonly property var categories: [
        { id: "game", label: "Games", icon: "library" },
        { id: "profiles", label: "Profiles", icon: "gauge" },
        { id: "controller", label: "Controller", icon: "gamepad" },
        { id: "system", label: "System", icon: "power" },
        { id: "screens", label: "Screens", icon: "display" },
        { id: "about", label: "About", icon: "info" }
    ]

    railWidth: Theme.u(128)
    rail: Repeater {
        model: page.categories
        RailButton {
            required property var modelData
            objectName: "category-" + modelData.id
            text: modelData.label
            icon: modelData.icon
            selected: page.category === modelData.id
            onTapped: {
                page.category = modelData.id;
                page.corner = "";
                page.scrollToTop();
            }
        }
    }


    Label {
        visible: !page.backend.settingsWritable
        width: parent.width
        text: "Armada's control service is not reachable, so these settings are read-only here. Armada Control can still change them."
        size: 13
        color: Theme.warn
        wrapMode: Text.WordWrap
        elide: Text.ElideNone
    }

    SettingsGame { id: gameSection; visible: page.category === "game"; backend: page.backend }
    SettingsProfiles { visible: page.category === "profiles"; backend: page.backend }
    SettingsController { visible: page.category === "controller"; backend: page.backend }
    SettingsSystem { visible: page.category === "system"; backend: page.backend }

    readonly property var dimChoices: [0, 30, 60, 300]
    readonly property var actionOrder: ["Guide", "QuickAccess", "Select", "Start", "Screenshot", "Flashback",
                                        "LeftPaddle1", "RightPaddle1", "LeftPaddle2", "RightPaddle2", "None"]

    onActiveChanged: {
        if (!active)
            corner = "";
        else if (backend.loadSystem)
            backend.loadSystem();
    }

    Card {
        width: parent.width
        visible: page.category === "screens" && page.backend.buttonsAvailable
        title: "Screen buttons"
        trailing: "Tap a button to change it"
        spacing: Theme.u(12)

        ButtonMap {
            objectName: "button-map"
            width: parent.width
            corners: page.backend.buttonCorners
            actions: page.backend.buttonActions
            mapping: page.backend.buttonMapping
            selected: page.corner
            onPicked: c => page.corner = page.corner === c ? "" : c
        }

        Item {
            id: picker
            width: parent.width
            clip: true
            readonly property bool open: page.corner !== ""
            height: open ? pickerBody.implicitHeight : 0
            opacity: open ? 1 : 0
            Behavior on height { NumberAnimation { duration: Theme.durPage; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
            Behavior on opacity { NumberAnimation { duration: Theme.durBase; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }

            Column {
                id: pickerBody
                width: parent.width
                spacing: Theme.u(8)

                Label {
                    readonly property var info: page.backend.buttonCorners[page.corner]
                    text: info ? info.label + " button does" : ""
                    size: 13
                    color: Theme.text3
                }
                Flow {
                    width: parent.width
                    spacing: Theme.u(8)
                    Repeater {
                        model: page.actionOrder.filter(a => page.backend.buttonActions[a] !== undefined)
                        Rectangle {
                            required property var modelData
                            readonly property bool current: page.corner !== ""
                                && (page.backend.buttonMapping[page.corner] || "") === modelData
                            objectName: "action-" + modelData
                            width: Math.max(Theme.u(96), actionLabel.implicitWidth + Theme.u(28))
                            height: Theme.u(44)
                            radius: Theme.radius
                            color: current ? Theme.accent : Theme.track
                            Behavior on color { ColorAnimation { duration: Theme.durBase; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
                            Label {
                                id: actionLabel
                                anchors.centerIn: parent
                                text: page.backend.buttonActions[parent.modelData]
                                size: 14
                                strong: parent.current
                            }
                            Rectangle {
                                anchors.fill: parent
                                radius: parent.radius
                                color: "#ffffff"
                                opacity: actionTap.pressed ? 0.1 : 0
                            }
                            TapHandler {
                                id: actionTap
                                onTapped: {
                                    page.backend.setButton(page.corner, parent.modelData);
                                    page.corner = "";
                                }
                            }
                        }
                    }
                }
            }
        }

        SettingRow {
            label: "Reset buttons"
            description: "Back to what each button does out of the box"
            icon: "reset"
            divider: false
            SteamButton {
                text: "Reset"
                onClicked: {
                    page.corner = "";
                    page.backend.resetButtons();
                }
            }
        }
    }

    Card {
        width: parent.width
        visible: page.category === "screens"
        title: "Bottom screen"
        spacing: Theme.u(10)

        Label { visible: page.backend.bottomShellAvailable; text: "App on the bottom screen"; size: 13; color: Theme.text3 }
        SegmentedControl {
            visible: page.backend.bottomShellAvailable
            model: ["Dashboard", "Plasma Mobile"]
            currentIndex: page.backend.bottomShell === "plasma" ? 1 : 0
            onActivated: i => page.backend.setBottomShell(i === 1 ? "plasma" : "dashboard")
        }

        Label { text: "Turn the screen dark after"; size: 13; color: Theme.text3 }
        SegmentedControl {
            model: ["Never", "30 s", "1 min", "5 min"]
            currentIndex: Math.max(0, page.dimChoices.indexOf(page.backend.dimSeconds))
            onActivated: i => page.backend.setPref("dimSeconds", page.dimChoices[i])
        }

        Label { text: "Open on"; size: 13; color: Theme.text3 }
        SegmentedControl {
            model: ["Quick", "Power", "LEDs", "Monitor", "Record", "Keys", "Settings"]
            currentIndex: Math.min(6, page.backend.startPage)
            onActivated: i => page.backend.setPref("startPage", i)
        }

        ToggleRow {
            objectName: "toggle-brightness-sync"
            enabled: page.backend.bottomBrightnessWritable
            label: "Sync brightness"
            description: "One slider for both screens"
            icon: "sun"
            checked: page.backend.brightnessSync
            onToggled: on => page.backend.setBrightnessSync(on)
        }

        ToggleRow {
            objectName: "toggle-auto-keyboard"
            visible: page.backend.inputAvailable
            label: "Keyboard for text boxes"
            description: "Opens here when you select one, in place of Steam's keyboard on the top screen"
            icon: "keyboard"
            checked: page.backend.autoKeyboard
            onToggled: on => page.backend.setPref("autoKeyboard", on)
        }

        ConfirmRow {
            visible: page.backend.settingsWritable
            label: "Turn off the bottom screen"
            description: "Turn it back on in Armada Control"
            action: "Turn off"
            onConfirmed: page.backend.setSystem("bottomScreen", false)
        }
    }

    Card {
        width: parent.width
        visible: page.category === "screens"
        title: "Display"

        SettingRow {
            label: "24-hour clock"
            icon: "clock"
            SteamToggle {
                checked: page.backend.clock24
                onToggled: on => page.backend.setPref("clock24", on)
            }
        }
        SettingRow {
            label: "Temperatures in Fahrenheit"
            icon: "thermo"
            divider: false
            SteamToggle {
                checked: page.backend.fahrenheit
                onToggled: on => page.backend.setPref("fahrenheit", on)
            }
        }
    }

    Card {
        width: parent.width
        visible: page.category === "about"
        title: "About"

        Repeater {
            model: [
                { k: "Device", v: page.backend.deviceName },
                { k: "Chip", v: page.backend.socName },
                { k: "Armada", v: page.backend.armadaVersion || "Unknown" },
                { k: "Bootloader (ABL)", v: page.backend.system.ablVersion || "Unknown" }
            ]
            SettingRow {
                required property var modelData
                required property int index
                label: modelData.k
                divider: index < 3
                Label { text: modelData.v; size: 15; color: Theme.text2 }
            }
        }
    }
}
