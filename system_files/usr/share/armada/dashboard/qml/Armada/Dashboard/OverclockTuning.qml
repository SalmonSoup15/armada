import QtQuick

// Tuning for the Overclocked profile: runs armada-overclock-tune through the
// control service and shows its progress, what each step did and the measured gain.
Column {
    id: tuning
    required property QtObject backend
    width: parent ? parent.width : 0
    spacing: Theme.u(10)

    readonly property var oc: backend.overclock
    readonly property bool running: oc.running === true
    readonly property var steps: oc.gpu || []
    readonly property int stock: oc.stockGpuMhz || 0
    readonly property var active: running && oc.active ? oc.active : ({})
    readonly property var limit: oc.clockLimit || ({})
    readonly property var voltage: oc.voltage || ({ available: false, steps: [] })
    readonly property var gain: oc.status === "passed" && oc.gain ? oc.gain : ({})

    // With the clock capped by the firmware there is no clock ladder to show, only the voltage.
    readonly property var clockBars: {
        if (!steps.length || limit.result === "blocked" || (running && limit.mhz > 0 && limit.result !== "open"))
            return [];
        const low = stock * 0.9, top = steps[steps.length - 1].mhz;
        return [{ mhz: stock, result: "stock" }].concat(steps).map(s => ({
            label: s.mhz, result: s.result, size: (s.mhz - low) / Math.max(1, top - low),
            active: active.kind === "gpu" && active.mhz === s.mhz }));
    }
    readonly property var voltageBars: {
        const list = voltage.available ? voltage.steps : [];
        if (!list.length)
            return [];
        const top = voltage.stockLevel || 1;
        return [{ level: top, result: "stock" }].concat(list).map((s, i) => ({
            label: i ? "-" + i : "Stock", result: s.result, size: s.level / top,
            active: active.kind === "voltage" && active.level === s.level }));
    }
    function percent(value) { return (value > 0 ? "+" : "") + value.toFixed(1) + "%" }

    readonly property string headline: {
        if (running) return "Tuning";
        switch (oc.status) {
        case "passed": return "Tuned";
        case "failed": return "Not tuned";
        case "cancelled": return "Cancelled";
        case "interrupted": return "Interrupted";
        default: return "Not tuned yet";
        }
    }

    Timer {
        interval: 5000
        repeat: true
        running: tuning.visible && !tuning.running && !!tuning.oc.blocked
        onTriggered: tuning.backend.loadOverclock()
    }

    Card {
        width: parent.width
        visible: (tuning.oc.fallbackAt || 0) > 0
        tint: Qt.rgba(0.91, 0.64, 0.24, 0.18)
        Label {
            width: parent.width
            text: "The last session ended while overclocked, so Armada started in Performance. If this happens again, tune again or reset the Overclocked profile."
            size: 13
            color: Theme.text2
            wrapMode: Text.WordWrap
            elide: Text.ElideNone
        }
        ConfirmRow {
            label: "Got it"
            action: "Dismiss"
            onConfirmed: tuning.backend.dismissOverclockNotice()
        }
    }

    Card {
        width: parent.width
        title: "Overclock tuning"
        trailing: tuning.headline
        spacing: Theme.u(12)

        Label {
            width: parent.width
            text: tuning.running ? tuning.oc.message
                : tuning.oc.status === "idle" || !tuning.oc.message
                    ? "Finds the fastest GPU clock and the lowest voltage this chip holds. Takes 15 to 30 minutes with the fan at full speed."
                    : tuning.oc.message
            size: 13
            color: Theme.text2
            wrapMode: Text.WordWrap
            elide: Text.ElideNone
        }

        Row {
            objectName: "overclock-gain"
            width: parent.width
            spacing: Theme.u(10)
            readonly property var parts: [{ k: "GPU speed", v: tuning.gain.gpu }, { k: "CPU speed", v: tuning.gain.cpu }]
                .filter(part => typeof part.v === "number")
            visible: parts.length > 0
            Repeater {
                model: parent.parts
                Rectangle {
                    required property var modelData
                    width: (parent.width - parent.spacing * (parent.parts.length - 1)) / parent.parts.length
                    height: Theme.u(62)
                    radius: Theme.radius
                    color: Theme.track
                    Column {
                        anchors.centerIn: parent
                        Label { anchors.horizontalCenter: parent.horizontalCenter; text: tuning.percent(modelData.v); size: 22; strong: true; color: modelData.v > 0 ? Theme.good : Theme.text2 }
                        Label { anchors.horizontalCenter: parent.horizontalCenter; text: modelData.k; size: 11; color: Theme.text3 }
                    }
                }
            }
        }

        TuneLadder {
            objectName: "clock-ladder"
            visible: bars.length > 0
            title: "GPU clock (MHz)"
            bars: tuning.clockBars
        }
        TuneLadder {
            objectName: "voltage-ladder"
            visible: bars.length > 0
            title: "GPU voltage at " + (tuning.voltage.mhz || 0) + " MHz"
            bars: tuning.voltageBars
        }

        Row {
            visible: tuning.clockBars.length > 0 || tuning.voltageBars.length > 0
            spacing: Theme.u(16)
            Repeater {
                model: [{ c: Theme.good, t: "Passed" }, { c: Theme.hot, t: "Failed" }, { c: Theme.track, t: "Not tested" }]
                Row {
                    required property var modelData
                    spacing: Theme.u(6)
                    Rectangle { width: Theme.u(10); height: width; radius: Theme.u(2); color: parent.modelData.c; anchors.verticalCenter: parent.verticalCenter }
                    Label { text: parent.modelData.t; size: 12; color: Theme.text3 }
                }
            }
        }

        Rectangle {
            visible: tuning.running
            width: parent.width
            height: Theme.u(6)
            radius: height / 2
            color: Theme.track
            Rectangle {
                width: parent.width * Math.max(0.03, tuning.oc.progress || 0)
                height: parent.height
                radius: parent.radius
                color: Theme.accent
                Behavior on width { NumberAnimation { duration: Theme.durPage; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
            }
        }

        SettingRow {
            visible: tuning.limit.result === "blocked" || tuning.limit.result === "open"
            label: "GPU clock limit"
            divider: false
            Label {
                text: tuning.limit.result === "blocked" ? tuning.limit.mhz + " MHz" : "None"
                size: 14
                color: Theme.text2
            }
        }
        SettingRow {
            visible: tuning.oc.cpuBoost && tuning.oc.cpuBoost.available === true
            label: "CPU boost"
            divider: false
            Label {
                text: ({ pass: "Holds", fail: "Unstable, left off", untested: "Not tested" })[tuning.oc.cpuBoost.result] || ""
                size: 14
                color: tuning.oc.cpuBoost.result === "pass" ? Theme.good : tuning.oc.cpuBoost.result === "fail" ? Theme.hot : Theme.text3
            }
        }

        Label {
            visible: !tuning.running && tuning.oc.blocked !== "" && tuning.oc.blocked !== undefined
            width: parent.width
            text: tuning.oc.blocked || ""
            size: 13
            color: Theme.warn
            wrapMode: Text.WordWrap
            elide: Text.ElideNone
        }

        ConfirmRow {
            objectName: "overclock-start"
            visible: !tuning.running
            enabled: tuning.backend.settingsWritable && !tuning.oc.blocked
            label: tuning.oc.status === "passed" ? "Tune again" : "Start tuning"
            description: "Keep it plugged in. Games can't run meanwhile."
            action: "Start"
            onConfirmed: tuning.backend.startOverclockTune()
        }
        ConfirmRow {
            objectName: "overclock-cancel"
            visible: tuning.running
            label: "Stop tuning"
            description: "The Overclocked profile keeps its current settings"
            action: "Stop"
            onConfirmed: tuning.backend.cancelOverclockTune()
        }
        ConfirmRow {
            visible: !tuning.running && (tuning.oc.result !== null || tuning.steps.some(s => s.result === "fail"))
            enabled: tuning.backend.settingsWritable
            label: "Reset"
            description: "Back to the generic overclock, one GPU step above stock"
            action: "Reset"
            onConfirmed: tuning.backend.resetOverclockTune()
        }
    }
}
