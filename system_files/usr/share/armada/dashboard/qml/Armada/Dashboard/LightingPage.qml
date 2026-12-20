import QtQuick
import QtQuick.Effects

Page {
    id: page
    required property QtObject backend

    readonly property color baseColor: "#" + backend.ledColor
    readonly property real hue: baseColor.hsvHue < 0 ? 0 : baseColor.hsvHue
    readonly property color litColor: {
        const s = backend.ledSaturation / 100;
        return Qt.rgba(1 - (1 - baseColor.r) * s, 1 - (1 - baseColor.g) * s, 1 - (1 - baseColor.b) * s, 1);
    }
    readonly property real glow: backend.ledEnabled ? backend.ledBrightness / 100 : 0

    readonly property var presets: ["1A9FFF", "FFFFFF", "FF3B30", "FF8A00", "FFD60A", "34C759", "00E5FF", "8E5CFF", "FF4FD8"]

    function hex(c) {
        const h = v => ("0" + Math.round(v * 255).toString(16)).slice(-2);
        return (h(c.r) + h(c.g) + h(c.b)).toUpperCase();
    }

    Card {
        width: parent.width
        padding: Theme.u(16)

        Item {
            width: parent.width
            height: Theme.u(170)

            Repeater {
                model: 2
                Item {
                    required property int index
                    width: Theme.u(130)
                    height: width
                    x: index === 0 ? parent.width * 0.27 - width / 2 : parent.width * 0.73 - width / 2
                    anchors.verticalCenter: parent.verticalCenter

                    Rectangle {
                        id: ring
                        anchors.fill: parent
                        radius: width / 2
                        color: "transparent"
                        border.width: Theme.u(10)
                        border.color: page.backend.ledEnabled ? page.litColor : Theme.track
                        opacity: 0.35 + 0.65 * Math.max(page.glow, page.backend.ledEnabled ? 0.15 : 1)
                        Behavior on border.color { ColorAnimation { duration: Theme.durPage } }
                        Behavior on opacity { NumberAnimation { duration: Theme.durBase } }
                        layer.enabled: true
                        layer.effect: MultiEffect {
                            shadowEnabled: page.backend.ledEnabled
                            shadowColor: page.litColor
                            shadowBlur: 1.0
                            shadowScale: 1.12
                            shadowOpacity: Math.min(1, page.glow * 1.6)
                            shadowHorizontalOffset: 0
                            shadowVerticalOffset: 0
                            blurMax: 48
                        }
                    }
                    Rectangle {
                        anchors.centerIn: parent
                        width: parent.width - Theme.u(34)
                        height: width
                        radius: width / 2
                        gradient: Gradient {
                            GradientStop { position: 0; color: "#3a414c" }
                            GradientStop { position: 1; color: "#171b21" }
                        }
                        Rectangle {
                            anchors.centerIn: parent
                            width: parent.width * 0.62
                            height: width
                            radius: width / 2
                            color: "#0f1216"
                            border.color: "#2c323b"
                            border.width: Theme.u(2)
                        }
                    }
                }
            }
            Label {
                anchors.bottom: parent.bottom
                anchors.horizontalCenter: parent.horizontalCenter
                text: page.backend.ledEnabled ? "#" + page.backend.ledColor : "Lighting off"
                size: 12
                color: Theme.text3
            }
        }

        SettingRow {
            label: "Stick lighting"
            description: "RGB rings around both analog sticks"
            icon: "bulb"
            divider: false
            SteamToggle {
                enabled: page.backend.ledWritable
                opacity: enabled ? 1 : 0.5
                checked: page.backend.ledEnabled
                onToggled: on => page.backend.setLed({ enabled: on })
            }
        }
    }

    Label {
        visible: !page.backend.ledWritable
        width: parent.width
        leftPadding: Theme.u(4)
        text: "Lighting is set in Armada Control. This screen follows it live."
        size: 12
        color: Theme.text3
    }

    Row {
        width: parent.width
        spacing: Theme.u(12)
        enabled: page.backend.ledEnabled && page.backend.ledWritable
        opacity: enabled ? 1 : 0.45
        Behavior on opacity { NumberAnimation { duration: Theme.durBase } }

        Card {
            id: colorCard
            width: (parent.width - parent.spacing) * 0.48
            height: Math.max(implicitHeight, adjustCard.implicitHeight)
            title: "Color"
            spacing: Theme.u(14)

            HueWheel {
                objectName: "hueWheel"
                anchors.horizontalCenter: parent.horizontalCenter
                width: Theme.u(200)
                height: width
                hue: page.hue
                centerColor: page.litColor
                onMoved: h => page.backend.setLed({ color: page.hex(Qt.hsva(h, 1, 1, 1)) })
            }

            Flow {
                width: parent.width
                spacing: Theme.u(10)
                Repeater {
                    model: page.presets
                    Rectangle {
                        required property var modelData
                        readonly property bool current: page.backend.ledColor === modelData
                        width: Theme.u(40)
                        height: width
                        radius: width / 2
                        color: "#" + modelData
                        border.color: current ? "#ffffff" : "#33ffffff"
                        border.width: current ? Theme.u(3) : Theme.u(1)
                        scale: swatchTap.pressed ? 0.85 : current ? 1.12 : 1
                        Behavior on scale { NumberAnimation { duration: Theme.durBase; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
                        TapHandler {
                            id: swatchTap
                            onTapped: page.backend.setLed({ color: parent.modelData })
                        }
                    }
                }
            }
        }

        Card {
            id: adjustCard
            width: (parent.width - parent.spacing) * 0.52
            height: Math.max(implicitHeight, colorCard.implicitHeight)
            title: "Adjust"
            spacing: Theme.u(14)

            SliderRow {
                label: "Brightness"
                icon: "sun"
                from: 0
                to: 100
                value: page.backend.ledBrightness
                onMoved: v => page.backend.setLed({ brightness: Math.round(v) })
            }
            SliderRow {
                label: "Saturation"
                icon: "bulb"
                from: 0
                to: 100
                value: page.backend.ledSaturation
                onMoved: v => page.backend.setLed({ saturation: Math.round(v) })
            }
            SettingRow {
                label: "Follow screen brightness"
                description: "Dim the sticks with the display, up to " + page.backend.ledMaxBrightness + "%"
                divider: false
                SteamToggle {
                    checked: page.backend.ledLinkBrightness
                    onToggled: on => page.backend.setLed({ linkBrightness: on })
                }
            }
        }
    }
}
