import QtQuick

Page {
    id: page
    required property QtObject backend

    Connections {
        target: page.backend
        function onSampled() {
            const b = page.backend;
            littleLine.push(b.cpuLittleMhz);
            bigLine.push(b.cpuBigMhz);
            primeLine.push(b.cpuPrimeMhz);
            gpuClockLine.push(b.gpuMhz);
            gpuLoadLine.push(b.gpuLoad);
            powerLine.push(b.powerDraw);
            cpuTempLine.push(b.cpuTemp);
            gpuTempLine.push(b.gpuTemp);
        }
    }

    component Legend: Row {
        property var items: []
        spacing: Theme.u(12)
        Repeater {
            model: parent.items
            Row {
                required property var modelData
                spacing: Theme.u(5)
                Rectangle {
                    anchors.verticalCenter: parent.verticalCenter
                    width: Theme.u(8); height: width; radius: width / 2
                    color: modelData.c
                }
                Label { text: modelData.t; size: 11; color: Theme.text2 }
            }
        }
    }

    Card {
        width: parent.width
        padding: Theme.u(12)

        Row {
            width: parent.width
            readonly property real cell: width / 4
            Repeater {
                model: [
                    { v: page.backend.cpuLoad, t: Math.round(page.backend.cpuLoad) + "%", l: "CPU load", c: Theme.accent, max: 100 },
                    { v: page.backend.gpuLoad, t: Math.round(page.backend.gpuLoad) + "%", l: "GPU load", c: "#8e5cff", max: 100 },
                    { v: page.backend.cpuTemp, t: Theme.temp(page.backend.cpuTemp), l: "CPU temp", c: Theme.tempColor(page.backend.cpuTemp), max: 100 },
                    { v: page.backend.gpuTemp, t: Theme.temp(page.backend.gpuTemp), l: "GPU temp", c: Theme.tempColor(page.backend.gpuTemp), max: 100 }
                ]
                Item {
                    required property var modelData
                    width: parent.cell
                    height: Theme.u(116)
                    RingGauge {
                        anchors.centerIn: parent
                        width: Theme.u(108)
                        height: width
                        value: modelData.v
                        maxValue: modelData.max
                        valueText: modelData.t
                        label: modelData.l
                        color: modelData.c
                        Behavior on color { ColorAnimation { duration: Theme.durPage } }
                    }
                }
            }
        }
    }

    Grid {
        id: graphs
        width: parent.width
        columns: 2
        spacing: Theme.u(12)
        readonly property real cellW: (width - spacing) / 2
        readonly property real graphH: Theme.u(96)

        Card {
            width: graphs.cellW
            title: "CPU clocks"
            trailing: (page.backend.cpuPrimeMhz / 1000).toFixed(2) + " GHz"
            Item {
                width: parent.width
                height: graphs.graphH
                Sparkline { id: littleLine; anchors.fill: parent; maxValue: 3200; color: "#59bf40"; fill: false }
                Sparkline { id: bigLine; anchors.fill: parent; maxValue: 3200; color: Theme.accent; fill: false; grid: false }
                Sparkline { id: primeLine; anchors.fill: parent; maxValue: 3200; color: "#ff8a00"; grid: false }
            }
            Legend { items: [{ c: "#59bf40", t: "Little" }, { c: Theme.accent, t: "Big" }, { c: "#ff8a00", t: "Prime" }] }
        }

        Card {
            width: graphs.cellW
            title: "GPU"
            trailing: Math.round(page.backend.gpuMhz) + " MHz"
            Item {
                width: parent.width
                height: graphs.graphH
                Sparkline { id: gpuLoadLine; anchors.fill: parent; maxValue: 100; color: "#8e5cff" }
                Sparkline { id: gpuClockLine; anchors.fill: parent; maxValue: 700; color: "#c9b3ff"; fill: false; grid: false }
            }
            Legend { items: [{ c: "#8e5cff", t: "Load" }, { c: "#c9b3ff", t: "Clock" }] }
        }

        Card {
            width: graphs.cellW
            title: page.backend.charging ? "Charging power" : "Power draw"
            trailing: page.backend.powerDraw.toFixed(1) + " W"
            Item {
                width: parent.width
                height: graphs.graphH
                Sparkline { id: powerLine; anchors.fill: parent; maxValue: 18; color: Theme.warn }
            }
            Legend { items: [{ c: Theme.warn, t: "Battery" }] }
        }

        Card {
            width: graphs.cellW
            title: "Temperatures"
            trailing: Theme.tempUnit(page.backend.temperature) + " peak"
            Item {
                width: parent.width
                height: graphs.graphH
                Sparkline { id: cpuTempLine; anchors.fill: parent; minValue: 30; maxValue: 100; color: Theme.hot; fill: false }
                Sparkline { id: gpuTempLine; anchors.fill: parent; minValue: 30; maxValue: 100; color: "#ff8fa0"; fill: false; grid: false }
            }
            Legend { items: [{ c: Theme.hot, t: "CPU" }, { c: "#ff8fa0", t: "GPU" }] }
        }
    }

    Card {
        width: parent.width
        padding: Theme.u(10)

        Row {
            width: parent.width
            spacing: Theme.u(10)
            readonly property real cell: (width - spacing * 3) / 4

            StatTile {
                width: parent.cell
                icon: "chart"
                label: "Frame rate"
                value: page.backend.fps >= 0 ? Math.round(page.backend.fps).toString() : "--"
                unit: "FPS"
                note: page.backend.fps >= 0 ? "" : "Needs gamescope frame stats"
            }
            StatTile {
                width: parent.cell
                icon: "bolt"
                label: "Battery"
                value: Math.round(page.backend.batteryPercent).toString()
                unit: "%"
                note: page.backend.charging ? "Charging"
                      : page.backend.batteryMinutesLeft < 0 ? ""
                      : Math.floor(page.backend.batteryMinutesLeft / 60) + "h " + page.backend.batteryMinutesLeft % 60 + "m left"
                valueColor: page.backend.batteryPercent <= 15 ? Theme.hot : Theme.text
            }
            StatTile {
                width: parent.cell
                icon: "fan"
                label: "Fan"
                value: Math.round(page.backend.fanRpm).toString()
                unit: "RPM"
                note: Math.round(page.backend.fanPwm / 255 * 100) + "% duty"
            }
            StatTile {
                width: parent.cell
                icon: "memory"
                label: "Memory"
                value: page.backend.memUsedGb.toFixed(1)
                unit: "/ " + page.backend.memTotalGb + " GB"
                note: "Battery " + Theme.tempUnit(page.backend.batteryTemp)
            }
        }
    }
}
