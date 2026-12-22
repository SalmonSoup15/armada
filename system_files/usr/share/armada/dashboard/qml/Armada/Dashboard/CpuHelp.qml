import QtQuick

Sheet {
    id: help
    required property var power
    title: "CPU settings"

    readonly property var governorText: ({
        conservative: "Raises the clock in small steps as load grows. Easy on the battery, slower to react.",
        ondemand: "Jumps to a high clock as soon as a core gets busy, then drops back.",
        schedutil: "Follows how busy the scheduler sees each core. A good middle ground.",
        performance: "Holds the highest allowed clock, even when idle. Fastest and hottest.",
        powersave: "Holds the lowest clock. Too slow for most games."
    })
    readonly property var levels: Object.keys(power.underclocks || {})

    function ghz(khz) { return (khz / 1000000).toFixed(2) }
    function cap(level, policy) {
        const top = policy.khz[policy.khz.length - 1];
        const limit = level === "none" ? top : (power.underclocks[level] || {})["cpu_max_policy" + policy.id] || top;
        return policy.khz.filter(v => v <= limit).pop() || policy.khz[0];
    }

    Label { text: "Governor: how the clock follows the load"; size: 14; color: Theme.text2 }
    Repeater {
        model: Theme.sortGovernors(help.power.governors).filter(g => help.governorText[g] !== undefined)
        Row {
            required property var modelData
            width: parent.width
            spacing: Theme.u(12)
            Label { width: Theme.u(110); text: Theme.capital(parent.modelData); size: 14; strong: true }
            Label {
                width: parent.width - Theme.u(122)
                text: help.governorText[parent.modelData]
                size: 14
                color: Theme.textBody
                wrapMode: Text.WordWrap
                elide: Text.ElideNone
            }
        }
    }

    Rectangle { visible: help.levels.length > 0; width: parent.width; height: 1; color: Theme.divider }

    Label { visible: help.levels.length > 0; text: "Underclock: the highest clock each core may reach"; size: 14; color: Theme.text2 }
    Label {
        visible: help.levels.length > 0
        width: parent.width
        text: "It is only a cap: cores still slow down when idle. Lower clocks run at a lower voltage, so power and heat fall faster than speed. It does not undervolt the chip."
        size: 14
        color: Theme.textBody
        wrapMode: Text.WordWrap
        elide: Text.ElideNone
    }
    Column {
        visible: help.levels.length > 0
        width: parent.width
        spacing: Theme.u(6)
        Repeater {
            model: help.levels.length ? ["", "none"].concat(help.levels) : []
            Row {
                id: line
                required property string modelData
                width: parent.width
                Label { width: Theme.u(122); text: Theme.capital(line.modelData); size: 14; strong: true }
                Repeater {
                    model: help.power.cpuPolicies
                    Label {
                        required property var modelData
                        width: (line.width - Theme.u(122)) / help.power.cpuPolicies.length
                        text: line.modelData === "" ? modelData.label.replace(/ \(.*/, "") : help.ghz(help.cap(line.modelData, modelData)) + " GHz"
                        size: line.modelData === "" ? 12 : 14
                        color: line.modelData === "" ? Theme.text3 : Theme.textBody
                    }
                }
            }
        }
    }

    SteamButton { anchors.right: parent.right; text: "Close"; objectName: "cpu-help-close"; onClicked: help.dismissed() }
}
