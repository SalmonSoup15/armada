import QtQuick

// Armada Control's profile editor: the limits each performance profile sets,
// kept in power-profiles.conf and applied by armada-powerd.
Column {
    id: section
    required property QtObject backend
    property string profile: backend.profile
    width: parent ? parent.width : 0
    spacing: Theme.u(10)

    readonly property var power: backend.options.power
    readonly property var governors: Theme.sortGovernors(power.governors)
    // Steps above stock are offered only in the Overclocked profile, as the daemon enforces.
    readonly property var clockLimit: backend.overclock.clockLimit || ({})
    readonly property var gpuSteps: profile === "overclock" || !power.gpuStockMhz
                                    ? power.gpuMhz.filter(mhz => clockLimit.result === "open" || !(clockLimit.mhz > 0) || mhz <= clockLimit.mhz)
                                    : power.gpuMhz.filter(mhz => mhz <= power.gpuStockMhz)
    readonly property var limits: backend.powerLimits[profile] || { governor: "", underclock: "none", cpuMaxKhz: {}, gpuMaxMhz: 0, gpuMinMhz: 0 }
    readonly property var levels: ["none"].concat(Object.keys(power.underclocks || {})).concat(Object.keys(power.underclocks || {}).length ? ["custom"] : [])

    function stepIndex(steps, value) {
        let best = 0;
        for (let i = 0; i < steps.length; i++)
            if (Math.abs(steps[i] - value) < Math.abs(steps[best] - value)) best = i;
        return best;
    }

    Throttle { id: cpuWrites; onFire: v => section.backend.setProfileLimits(v.profile, { cpuMaxKhz: v.caps }) }
    Throttle { id: gpuWrites; onFire: v => section.backend.setProfileLimits(v.profile, v.patch) }

    Card {
        width: parent.width
        title: "Profile"
        trailing: section.profile === backend.profile ? "Active now" : ""
        Choice {
            readonly property var ids: backend.availableProfiles
            model: ids.map(id => (backend.profileInfo[id] || {}).label || id)
            currentIndex: ids.indexOf(section.profile)
            onActivated: i => section.profile = ids[i]
        }
        Label {
            width: parent.width
            text: "Steam's Quick Access Menu picks the active profile. These are the limits each one applies."
            size: 12
            color: Theme.text3
            wrapMode: Text.WordWrap
            elide: Text.ElideNone
        }
    }

    CpuHelp {
        id: cpuHelp
        objectName: "cpu-help"
        power: section.power
        onDismissed: open = false
    }

    OverclockTuning {
        visible: section.profile === "overclock"
        backend: section.backend
    }

    Card {
        width: parent.width
        title: "CPU"
        help: section.governors.length > 0
        onHelpRequested: cpuHelp.open = true
        enabled: backend.settingsWritable
        opacity: enabled ? 1 : 0.5
        spacing: Theme.u(10)

        Choice {
            visible: section.governors.length > 0
            title: "Governor"
            model: section.governors.map(Theme.capital)
            currentIndex: section.governors.indexOf(section.limits.governor)
            onActivated: i => section.backend.setProfileLimits(section.profile, { governor: section.governors[i] })
        }
        Choice {
            objectName: "choice-underclock"
            visible: section.levels.length > 1
            title: "Underclock"
            model: section.levels.map(Theme.capital)
            currentIndex: Math.max(0, section.levels.indexOf(section.limits.underclock))
            onActivated: i => {
                // Custom keeps the current caps and lets the sliders below move them.
                if (section.levels[i] === "custom")
                    section.backend.setProfileLimits(section.profile, { cpuMaxKhz: section.limits.cpuMaxKhz });
                else
                    section.backend.setProfileLimits(section.profile, { underclock: section.levels[i] });
            }
        }
        Repeater {
            model: section.power.cpuPolicies
            SliderRow {
                required property var modelData
                label: modelData.label
                visible: section.levels.length <= 1 || section.limits.underclock === "custom"
                from: 0
                to: modelData.khz.length - 1
                stepSize: 1
                snapMode: 1
                notches: modelData.khz.length
                value: section.stepIndex(modelData.khz, section.limits.cpuMaxKhz[modelData.id] || modelData.khz[modelData.khz.length - 1])
                format: v => (modelData.khz[Math.round(v)] / 1000000).toFixed(2) + " GHz"
                onMoved: v => {
                    const caps = Object.assign({}, section.limits.cpuMaxKhz);
                    caps[modelData.id] = modelData.khz[Math.round(v)];
                    cpuWrites.push({ profile: section.profile, caps: caps });
                }
            }
        }
    }

    Card {
        width: parent.width
        title: "GPU"
        visible: section.gpuSteps.length > 1
        enabled: backend.settingsWritable
        opacity: enabled ? 1 : 0.5
        spacing: Theme.u(10)

        SliderRow {
            objectName: "slider-gpu-max"
            label: "Maximum"
            from: 0
            to: section.gpuSteps.length - 1
            stepSize: 1
            snapMode: 1
            notches: section.gpuSteps.length
            value: section.stepIndex(section.gpuSteps, section.limits.gpuMaxMhz)
            format: v => section.gpuSteps[Math.round(v)] + " MHz"
            onMoved: v => {
                const mhz = section.gpuSteps[Math.round(v)];
                const patch = { gpuMaxMhz: mhz };
                if (section.limits.gpuMinMhz > mhz) patch.gpuMinMhz = mhz;
                gpuWrites.push({ profile: section.profile, patch: patch });
            }
        }
        SliderRow {
            label: "Minimum"
            from: 0
            to: section.gpuSteps.length - 1
            stepSize: 1
            snapMode: 1
            notches: section.gpuSteps.length
            value: section.stepIndex(section.gpuSteps, section.limits.gpuMinMhz)
            format: v => section.gpuSteps[Math.round(v)] + " MHz"
            onMoved: v => {
                const mhz = section.gpuSteps[Math.round(v)];
                const patch = { gpuMinMhz: mhz };
                if (section.limits.gpuMaxMhz < mhz) patch.gpuMaxMhz = mhz;
                gpuWrites.push({ profile: section.profile, patch: patch });
            }
        }
    }

    Card {
        width: parent.width
        title: "Charging"
        enabled: backend.settingsWritable
        opacity: enabled ? 1 : 0.5
        SliderRow {
            label: "Minimum fan speed while charging"
            from: 0
            to: 100
            stepSize: 1
            value: backend.chargingFanPercent
            onMoved: v => section.backend.setChargingFan(Math.round(v))
        }
    }
}
