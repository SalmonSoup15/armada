import QtQuick

// Tuning for the Overclocked profile: runs armada-overclock-tune through the
// control service and shows its progress and what each GPU step did.
Column {
    id: tuning
    required property QtObject backend
    width: parent ? parent.width : 0
    spacing: Theme.u(10)

    readonly property var oc: backend.overclock
    readonly property bool running: oc.running === true
    readonly property var steps: oc.gpu || []
    readonly property int stock: oc.stockGpuMhz || 0
    readonly property var testing: {
        if (!running)
            return 0;
        const match = /(\d+) MHz/.exec(oc.message || "");
        return match ? parseInt(match[1]) : 0;
    }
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
                    ? "Finds the fastest GPU clock this chip runs without errors, and whether the CPU's boost clocks hold. It takes 15 to 25 minutes with the fan at full speed. The result replaces the Overclocked profile's clocks."
                    : tuning.oc.message
            size: 13
            color: Theme.text2
            wrapMode: Text.WordWrap
            elide: Text.ElideNone
        }

        // One bar per GPU step above stock, as tall as its clock.
        Item {
            id: ladder
            width: parent.width
            height: Theme.u(118)
            visible: tuning.steps.length > 0
            readonly property int topMhz: tuning.steps.length ? tuning.steps[tuning.steps.length - 1].mhz : 1
            readonly property real slot: width / Math.max(1, tuning.steps.length + 1)

            Repeater {
                model: [{ mhz: tuning.stock, result: "stock" }].concat(tuning.steps)
                Item {
                    id: step
                    required property var modelData
                    required property int index
                    readonly property bool active: tuning.testing === modelData.mhz
                    readonly property color tone: modelData.result === "pass" ? Theme.good
                        : modelData.result === "fail" ? Theme.hot
                        : modelData.result === "stock" ? Theme.text3
                        : active ? Theme.accent : Theme.track
                    x: index * ladder.slot
                    width: ladder.slot
                    height: ladder.height

                    Rectangle {
                        width: parent.width * 0.56
                        anchors.horizontalCenter: parent.horizontalCenter
                        anchors.bottom: caption.top
                        anchors.bottomMargin: Theme.u(6)
                        height: (ladder.height - Theme.u(34)) * (0.35 + 0.65 * Math.max(0, parent.modelData.mhz - tuning.stock * 0.9)
                                                                / Math.max(1, ladder.topMhz - tuning.stock * 0.9))
                        radius: Theme.radius
                        color: parent.tone
                        opacity: parent.modelData.result === "untested" && !parent.active ? 0.55 : 1
                        Behavior on color { ColorAnimation { duration: Theme.durPage } }
                        SequentialAnimation on opacity {
                            running: step.active
                            loops: Animation.Infinite
                            NumberAnimation { to: 0.45; duration: 700; easing.type: Easing.InOutSine }
                            NumberAnimation { to: 1; duration: 700; easing.type: Easing.InOutSine }
                        }
                    }
                    Label {
                        id: caption
                        anchors.bottom: parent.bottom
                        anchors.horizontalCenter: parent.horizontalCenter
                        text: parent.modelData.mhz
                        size: 12
                        strong: parent.active
                        color: parent.modelData.result === "stock" ? Theme.text3 : Theme.text2
                    }
                }
            }
        }

        Row {
            visible: tuning.steps.length > 0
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
            description: "The Overclocked profile keeps its current clocks"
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
