import QtQuick

Page {
    id: page
    required property QtObject backend
    signal blankRequested()

    readonly property var velaGame: backend.vela.installed && backend.vela.game && backend.gameAppid !== ""
                                    && backend.vela.game.appid === backend.gameAppid && !backend.vela.game.blocked
                                    && !backend.vela.game.paused ? backend.vela.game : null
    readonly property bool generating: velaGame !== null && velaGame.framegen.on && velaGame.framegen.state === "active"

    function duration(seconds) {
        const h = Math.floor(seconds / 3600);
        const m = Math.floor(seconds / 60) % 60;
        return h > 0 ? h + "h " + m + "m" : m + "m";
    }

    Card {
        width: parent.width
        padding: Theme.u(12)
        tint: "#552a6fb8"

        Item {
            width: parent.width
            height: Theme.u(56)

            Rectangle {
                id: art
                width: Theme.u(56)
                height: width
                radius: Theme.radius
                color: "#14ffffff"
                Icon {
                    anchors.centerIn: parent
                    name: page.backend.gameName !== "" ? "gamepad" : "display"
                    width: Theme.u(32)
                    height: width
                    color: Theme.text2
                }
            }
            Column {
                anchors.left: art.right
                anchors.leftMargin: Theme.u(14)
                anchors.right: chips.left
                anchors.verticalCenter: parent.verticalCenter
                spacing: Theme.u(2)
                Label {
                    text: page.backend.gameName !== "" ? "NOW PLAYING" : page.backend.deviceName.toUpperCase()
                    size: 11
                    strong: true
                    color: Theme.accentBright
                    font.letterSpacing: Theme.u(1)
                }
                Label {
                    width: parent.width
                    text: page.backend.gameName !== "" ? page.backend.gameName : "Steam"
                    size: 22
                    strong: true
                }
                Label {
                    text: page.backend.gameName !== ""
                          ? "Playing for " + page.duration(page.backend.gameSeconds)
                          : page.backend.socName
                    size: 12
                    color: Theme.text3
                }
            }
            Row {
                id: chips
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                spacing: Theme.u(8)
                Repeater {
                    model: [
                        { k: page.generating ? "FROM " + page.velaGame.framegen.realFps + " FPS" : "FPS", v: page.backend.fps >= 0 ? Math.round(page.backend.fps).toString() : "--" },
                        { k: page.backend.charging ? "CHARGING" : "WATTS", v: page.backend.powerDraw.toFixed(1) },
                        { k: "TEMP", v: Theme.temp(page.backend.temperature) }
                    ]
                    Rectangle {
                        required property var modelData
                        width: Theme.u(68)
                        height: Theme.u(54)
                        radius: Theme.radius
                        color: "#10ffffff"
                        Column {
                            anchors.centerIn: parent
                            Label { anchors.horizontalCenter: parent.horizontalCenter; text: modelData.v; size: 18; strong: true }
                            Label { anchors.horizontalCenter: parent.horizontalCenter; text: modelData.k; size: 9; color: Theme.text3 }
                        }
                    }
                }
            }
        }
    }

    Card {
        width: parent.width
        // The frame generation row below needs the space.
        title: page.backend.vela.installed ? "" : "Quick toggles"

        Grid {
            id: tiles
            width: parent.width
            columns: 3
            spacing: Theme.u(10)
            readonly property real cellW: (width - spacing * (columns - 1)) / columns

            QuickTile {
                objectName: "tile-wifi"
                width: tiles.cellW
                icon: "wifi"
                label: "Wi-Fi"
                enabled: page.backend.wifiAvailable
                active: page.backend.wifiEnabled
                status: !enabled ? "Unavailable" : active ? page.backend.wifiNetwork : "Off"
                onClicked: page.backend.setWifiEnabled(!active)
            }
            QuickTile {
                width: tiles.cellW
                icon: "bluetooth"
                label: "Bluetooth"
                enabled: page.backend.bluetoothAvailable
                active: page.backend.bluetoothEnabled
                status: !enabled ? "Unavailable" : active ? "On" : "Off"
                onClicked: page.backend.setBluetoothEnabled(!active)
            }
            QuickTile {
                width: tiles.cellW
                icon: "gauge"
                label: "Profile"
                active: page.backend.profile === "performance"
                status: page.backend.profileInfo[page.backend.profile].label
                onClicked: {
                    const list = page.backend.availableProfiles;
                    page.backend.setProfile(list[(list.indexOf(page.backend.profile) + 1) % list.length]);
                }
            }
            QuickTile {
                width: tiles.cellW
                icon: "bulb"
                label: "Lighting"
                visible: page.backend.ledSupported
                enabled: page.backend.ledWritable
                active: page.backend.ledEnabled
                status: active ? page.backend.ledBrightness + "%" : "Off"
                onClicked: page.backend.setLed({ enabled: !active })
            }
            QuickTile {
                width: tiles.cellW
                icon: page.backend.micMuted ? "micOff" : "mic"
                label: "Microphone"
                enabled: page.backend.audioAvailable
                active: page.backend.micMuted
                status: active ? "Muted" : "Live"
                onClicked: page.backend.setMicMuted(!active)
            }
            QuickTile {
                width: tiles.cellW
                icon: "moon"
                label: "Screen off"
                status: "Tap to wake"
                onClicked: page.blankRequested()
            }
        }
    }

    Card {
        width: parent.width
        spacing: Theme.u(4)

        SliderRow {
            objectName: "slider-brightness"
            label: page.backend.brightnessSync ? "Brightness" : "Top screen"
            icon: "sun"
            compact: true
            visible: page.backend.brightnessAvailable
            from: 0; to: 100
            value: page.backend.brightness
            onMoved: v => page.backend.setBrightness(v)
        }
        SliderRow {
            objectName: "slider-bottom-brightness"
            visible: !page.backend.brightnessSync
            label: "Bottom screen"
            icon: "display"
            compact: true
            enabled: page.backend.bottomBrightnessWritable
            from: 0; to: 100
            value: page.backend.bottomBrightness
            onMoved: v => page.backend.setBottomBrightness(v)
        }
        SliderRow {
            label: "Volume"
            icon: "volume"
            compact: true
            enabled: page.backend.audioAvailable
            from: 0; to: 100
            value: page.backend.volume
            onMoved: v => page.backend.setVolume(v)
        }
        Item {
            objectName: "quick-framegen"
            visible: page.backend.vela.installed && page.backend.gameAppid !== ""
            width: parent.width
            height: Theme.u(50)
            Icon {
                anchors.verticalCenter: parent.verticalCenter
                name: "frames"
                width: Theme.u(20)
                height: width
                color: Theme.text2
            }
            Label {
                x: Theme.u(30)
                anchors.verticalCenter: parent.verticalCenter
                text: "Frame gen"
                size: 16
                color: Theme.textBody
            }
            Label {
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                text: quickFrames.status
                size: 15
                color: Theme.text3
            }
            FrameGenChoice {
                id: quickFrames
                x: Theme.u(166)
                width: parent.width - x
                anchors.verticalCenter: parent.verticalCenter
                vela: page.backend.vela
                appid: page.backend.gameAppid
            }
        }
        Label {
            visible: text !== ""
            width: parent.width
            text: ((page.backend.brightnessAvailable ? "" : page.backend.brightnessSync ? "Brightness is in Steam's Quick Access Menu. "
                                                              : "Top screen brightness is in Steam's Quick Access Menu. ")
                  + (page.backend.brightnessSync || page.backend.bottomBrightnessWritable ? "" : "Bottom screen brightness is set in Armada Control.")).trim()
            size: 11
            color: Theme.text3
            wrapMode: Text.WordWrap
            elide: Text.ElideNone
        }
    }
}
