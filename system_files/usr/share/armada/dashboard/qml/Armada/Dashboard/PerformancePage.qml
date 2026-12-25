import QtQuick

Page {
    id: page
    required property QtObject backend
    readonly property var info: backend.profileInfo[backend.profile]

    readonly property var governors: Theme.sortGovernors(backend.availableGovernors)
    function curve(name) {
        return backend.fanCurves[name] || { label: "Default", points: [[0, 51], [100, 255]] };
    }
    // Inline curves belong to one profile; only the current profile's is offered.
    readonly property var curveNames: Object.keys(backend.fanCurves)
        .filter(n => !backend.fanCurves[n].custom || n === backend.fanCurve)
    function nearestStep(mhz) {
        const steps = backend.gpuClockSteps;
        let best = 0;
        for (let i = 1; i < steps.length; i++)
            if (Math.abs(steps[i] - mhz) < Math.abs(steps[best] - mhz))
                best = i;
        return best;
    }

    // The gain tuning measured, while the profile still runs the clock it was measured at.
    readonly property string gain: {
        const oc = backend.overclock, gain = oc.gain, tuned = oc.result;
        if (backend.profile !== "overclock" || oc.status !== "passed" || !gain || !tuned
                || (backend.powerLimits.overclock || {}).gpuMaxMhz !== tuned.gpuMaxMhz)
            return "";
        return [["GPU", gain.gpu], ["CPU", gain.cpu]].filter(p => typeof p[1] === "number" && p[1] > 0)
            .map(p => p[0] + " +" + p[1].toFixed(1) + "%").join("   ");
    }

    Card {
        width: parent.width
        title: "Power profile"
        trailing: page.gain
        spacing: Theme.u(12)

        SegmentedControl {
            objectName: "segments-profile"
            model: page.backend.availableProfiles.map(p => page.backend.profileInfo[p].label)
            currentIndex: page.backend.availableProfiles.indexOf(page.backend.profile)
            onActivated: i => page.backend.setProfile(page.backend.availableProfiles[i])
        }

        Label {
            id: summary
            width: parent.width
            text: page.info.summary
            size: 13
            color: Theme.text2
            wrapMode: Text.WordWrap
            onTextChanged: summaryFade.restart()
            SequentialAnimation {
                id: summaryFade
                NumberAnimation { target: summary; property: "opacity"; from: 0; to: 1; duration: Theme.durPage; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease }
            }
        }

        Row {
            width: parent.width
            spacing: Theme.u(10)
            Repeater {
                model: [
                    { k: "CPU limit", v: Math.round(page.info.cpuMax * 100) + "%" },
                    { k: "GPU limit", v: page.backend.profile === "overclock" && (page.backend.powerLimits.overclock || {}).gpuMaxMhz
                                         ? page.backend.powerLimits.overclock.gpuMaxMhz + " MHz" : Math.round(page.info.gpuMax * 100) + "%" },
                    { k: "Governor", v: Theme.capital(page.info.governor) },
                    { k: "Fan curve", v: page.curve(page.info.fanCurve).label }
                ]
                Rectangle {
                    required property var modelData
                    width: (parent.width - parent.spacing * 3) / 4
                    height: Theme.u(54)
                    radius: Theme.radius
                    color: Theme.track
                    Column {
                        anchors.centerIn: parent
                        Label { anchors.horizontalCenter: parent.horizontalCenter; text: modelData.v; size: 16; strong: true }
                        Label { anchors.horizontalCenter: parent.horizontalCenter; text: modelData.k; size: 10; color: Theme.text3 }
                    }
                }
            }
        }
    }

    VelaControls { backend: page.backend; appid: page.backend.gameAppid }

    Card {
        width: parent.width
        title: "Fan"
        trailing: Math.round(page.backend.fanRpm) + " RPM  |  " + Math.round(page.backend.fanPwm / 255 * 100) + "% duty"
        spacing: Theme.u(12)

        SegmentedControl {
            enabled: page.backend.fanCurveWritable
            opacity: enabled ? 1 : 0.5
            readonly property var names: page.curveNames
            model: names.map(n => page.curve(n).label)
            currentIndex: names.indexOf(page.backend.fanCurve)
            onActivated: i => page.backend.setFanCurve(names[i])
        }

        Label {
            visible: !page.backend.fanCurveWritable
            width: parent.width
            text: "Each profile picks its fan curve. Edit curves in Armada Control."
            size: 11
            color: Theme.text3
            wrapMode: Text.WordWrap
            elide: Text.ElideNone
        }

        FanCurveGraph {
            width: parent.width
            height: Theme.u(170)
            points: page.curve(page.backend.fanCurve).points
            temperature: page.backend.temperature
            pwm: page.backend.fanPwm
        }
    }

    Card {
        width: parent.width
        title: "Processor and graphics"
        spacing: Theme.u(10)

        Label { text: "CPU governor"; size: 13; color: Theme.text3 }
        SegmentedControl {
            model: page.governors.map(Theme.capital)
            currentIndex: page.governors.indexOf(page.backend.cpuGovernor)
            onActivated: i => page.backend.setCpuGovernor(page.governors[i])
        }

        SettingRow {
            label: "Manual GPU clock"
            description: "Lock the Adreno 740 to a fixed frequency"
            icon: "gpu"
            divider: false
            SteamToggle {
                checked: page.backend.gpuLevel === "manual"
                onToggled: on => page.backend.setGpuLevel(on ? "manual" : "auto")
            }
        }

        Item {
            id: gpuReveal
            width: parent.width
            clip: true
            readonly property bool open: page.backend.gpuLevel === "manual"
            height: open ? gpuSlider.implicitHeight : 0
            opacity: open ? 1 : 0
            Behavior on height { NumberAnimation { duration: Theme.durBase + 80; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
            Behavior on opacity { NumberAnimation { duration: Theme.durBase } }

            SliderRow {
                id: gpuSlider
                objectName: "slider-gpu"
                width: parent.width
                label: "GPU clock"
                from: 0
                to: page.backend.gpuClockSteps.length - 1
                stepSize: 1
                snapMode: 1
                notches: page.backend.gpuClockSteps.length
                value: page.nearestStep(page.backend.manualGpuClock)
                format: v => page.backend.gpuClockSteps[Math.round(v)] + " MHz"
                onMoved: v => page.backend.setManualGpuClock(page.backend.gpuClockSteps[Math.round(v)])
            }
        }
    }
}
