import QtQuick

// Vela's frame generation and upscaling for one game.
Column {
    id: section
    required property QtObject backend
    required property string appid
    readonly property QtObject vela: backend.vela
    readonly property var game: vela.game && vela.game.appid === appid ? vela.game : null
    readonly property var framegen: game && game.framegen ? game.framegen : ({ on: false, target: 0, cap: 0, quality: "quality", steamLimit: 0 })
    readonly property var upscale: game && game.upscale ? game.upscale : ({ profile: "off" })

    // Why nothing can be changed, or empty.
    readonly property string blocked: {
        if (!game) return "Asking Vela...";
        if (game.blocked === "anticheat") return "This game uses anti-cheat, so Vela stays off.";
        if (game.blocked === "opengl") return "Vela needs a DirectX or Vulkan game.";
        if (game.blocked === "not_installed") return "Vela cannot find this game yet. Start it once, then look again.";
        if (game.blocked) return "Vela did not answer. Open it in the Quick Access Menu.";
        if (game.paused) return "Vela is paused for all games. Resume it in the Quick Access Menu.";
        return "";
    }
    readonly property string npu: {
        if (framegen.ready) return "";
        return framegen.installed ? "Vela's NPU service is not running. Check its System tab in the Quick Access Menu."
                                  : "Needs Vela's NPU package: open Vela in the Quick Access Menu, then System, Install NPU.";
    }
    readonly property bool open: blocked === "" && backend.settingsWritable

    visible: vela.installed && appid !== ""
    width: parent ? parent.width : 0
    spacing: Theme.u(10)

    component Note: Label {
        visible: text !== ""
        width: parent.width
        size: 12
        color: Theme.text2
        wrapMode: Text.WordWrap
        elide: Text.ElideNone
    }

    Card {
        width: parent.width
        title: "Frame generation"
        spacing: Theme.u(10)
        trailing: {
            const f = section.framegen;
            if (!section.open) return "";
            if (section.game.restart) return "Restart the game to apply";
            if (f.on && f.state === "active" && f.shownFps > 0) return f.realFps + " to " + f.shownFps + " FPS";
            if (f.on && f.state === "low_fps") return "Paused, the game is below 25 FPS";
            return "";
        }

        Note { text: section.blocked }
        FrameGenChoice {
            objectName: "vela-framegen"
            visible: section.open
            enabled: section.npu === "" || section.framegen.on
            opacity: enabled ? 1 : 0.5
            vela: section.vela
            appid: section.appid
        }
        Note { visible: section.open && text !== ""; text: section.npu }
        Choice {
            objectName: "vela-target"
            readonly property var rates: [60, 90, 120, 144].filter(r => r < 144 || section.framegen.target === r || section.framegen.refresh >= r)
            visible: section.open && section.framegen.on && section.framegen.target > 0
            title: "Target FPS"
            model: rates
            currentIndex: rates.indexOf(section.framegen.target)
            onActivated: i => section.vela.setFramegen(section.appid, { target: rates[i], cap: 0 })
        }
        Choice {
            objectName: "vela-cap"
            readonly property var caps: [0, 30, 36, 40, 45, 60]
            visible: section.open && section.framegen.on && section.framegen.target === 0
            title: "Limit the game's own FPS"
            model: ["No limit"].concat(caps.slice(1))
            currentIndex: caps.indexOf(section.framegen.cap)
            onActivated: i => section.vela.setFramegen(section.appid, caps[i] ? { cap: caps[i], target: 0 } : { cap: 0 })
        }
        Choice {
            objectName: "vela-quality"
            readonly property var ids: ["fast", "quality"].concat(section.framegen.ultra || section.framegen.quality === "ultra" ? ["ultra"] : [])
            visible: section.open && section.framegen.on
            title: "Model"
            model: ids.map(Theme.capital)
            currentIndex: ids.indexOf(section.framegen.quality)
            onActivated: i => section.vela.setFramegen(section.appid, { quality: ids[i] })
        }
        Note {
            visible: section.open && section.framegen.steamLimit > 0
            text: "Steam's frame limit of " + section.framegen.steamLimit + " FPS holds this back. Turn it off in the Quick Access Menu."
            color: Theme.warn
        }
        Note { objectName: "vela-error"; text: section.vela.error; color: Theme.warn }
    }

    Card {
        width: parent.width
        visible: section.open
        title: "Upscaling"
        spacing: Theme.u(10)

        SegmentedControl {
            objectName: "vela-upscale"
            readonly property bool builtin: section.upscale.builtin === true
            readonly property var ids: ["off"].concat(builtin ? [] : ["light"], ["balanced", "sharpest"],
                                                       section.upscale.profile === "custom" ? ["custom"] : [])
            enabled: section.upscale.ready === true || section.upscale.profile !== "off"
            opacity: enabled ? 1 : 0.5
            model: ids.map(Theme.capital)
            currentIndex: Math.max(0, ids.indexOf(section.upscale.profile))
            onActivated: i => { if (ids[i] !== "custom") section.vela.setUpscale(section.appid, ids[i]) }
        }
        Note {
            visible: section.upscale.profile !== "off"
            text: section.upscale.builtin ? "Choose DLSS, FSR or XeSS in the game's own settings."
                                                             : "Lower the resolution in the game's own settings, for example to 720p."
        }
    }
}
