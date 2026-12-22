import QtQuick

// Armada Control's Game Settings, for all games or one: game-tweaks.json, which
// armada-game-launch applies at launch and armada-control applies to a running game.
Column {
    id: section
    required property QtObject backend
    property string scope: "global"
    width: parent ? parent.width : 0
    spacing: Theme.u(10)

    readonly property var tweaks: backend.tweaks
    readonly property var opts: backend.options
    readonly property bool isGame: scope !== "global"
    readonly property var own: isGame ? (tweaks.games[scope] || {}) : tweaks.global
    readonly property var scopes: {
        const ids = ["global"];
        if (backend.gameAppid) ids.push(backend.gameAppid);
        for (const id in tweaks.games)
            if (ids.indexOf(id) < 0) ids.push(id);
        return ids;
    }
    readonly property var presetNames: ({ all: "All", big: "Big", prime: "Prime", little: "Little" })

    function title(id) {
        if (id === "global") return "All games";
        const game = tweaks.games[id] || {};
        return game.name || (id === backend.gameAppid && backend.gameName ? backend.gameName : "App " + id);
    }
    function value(key, fallback) {
        if (own[key] !== undefined) return own[key];
        if (isGame && tweaks.global[key] !== undefined) return tweaks.global[key];
        return fallback;
    }
    // A choice list: game scopes lead with Inherit, which removes the game's own value.
    function choices(ids, labels) {
        return { ids: isGame ? [null].concat(ids) : ids, labels: isGame ? ["Inherit"].concat(labels) : labels };
    }
    function indexOf(list, key, fallback) {
        const current = own[key] !== undefined ? own[key] : (isGame ? null : fallback);
        const i = list.ids.indexOf(current);
        return i < 0 ? 0 : i;
    }
    function pick(list, key, i) {
        if (list.ids[i] === null) backend.clearTweak(scope, key);
        else backend.setTweak(scope, key, list.ids[i]);
    }

    // A game's null hides the variable it would inherit; removing its own value inherits again.
    function dropEnv(env, name) {
        if (isGame && env[name] === undefined) env[name] = null;
        else delete env[name];
    }

    onScopesChanged: if (scopes.indexOf(scope) < 0) scope = "global"

    Throttle { id: niceWrites; onFire: v => section.backend.setTweak(section.scope, "nice", v) }
    Throttle { id: gamescopeNiceWrites; onFire: v => section.backend.setTweak(section.scope, "gamescopeNice", v) }

    Card {
        width: parent.width
        title: "Game"
        trailing: section.isGame && section.scope === backend.gameAppid ? "Running now" : ""
        Choice {
            model: section.scopes.map(id => section.title(id))
            currentIndex: section.scopes.indexOf(section.scope)
            onActivated: i => section.scope = section.scopes[i]
        }
        Label {
            width: parent.width
            text: "FEX, thunks, HDR, Turnip and environment apply at the next launch. Cores, priority and scheduler change for a running game right away."
            size: 12
            color: Theme.text3
            wrapMode: Text.WordWrap
            elide: Text.ElideNone
        }
        ToggleRow {
            visible: section.isGame
            label: "Use per-game settings"
            description: "Off: this game uses the settings for all games"
            checked: section.own.enabled !== false
            onToggled: on => backend.setTweak(section.scope, "enabled", on)
        }
    }

    VelaControls { backend: section.backend; appid: section.isGame ? section.scope : "" }

    Card {
        width: parent.width
        title: "FEX (x86 emulation)"
        enabled: backend.settingsWritable && (!section.isGame || section.own.enabled !== false)
        opacity: enabled ? 1 : 0.5

        Choice {
            id: fexChoice
            objectName: "choice-fex"
            title: "Preset"
            readonly property var list: section.choices(section.opts.fexProfiles.map(p => p.id).concat(["custom"]),
                                                        section.opts.fexProfiles.map(p => p.label).concat(["Custom"]))
            model: list.labels
            currentIndex: section.indexOf(list, "fexProfile", "default")
            onActivated: i => {
                if (list.ids[i] === "custom" && !section.value("fexConfig", null)) {
                    const base = section.opts.fexProfiles.find(p => p.id === section.value("fexProfile", "default"));
                    section.backend.patchTweaks(section.scope, [["fexProfile", "custom"], ["fexConfig", base && base.config ? base.config : {}]]);
                } else {
                    section.pick(list, "fexProfile", i);
                }
            }
        }
        Repeater {
            model: section.value("fexProfile", "default") === "custom" ? section.opts.fexSwitches : []
            ToggleRow {
                required property var modelData
                label: modelData.label
                checked: (section.value("fexConfig", {}) || {})[modelData.id] === "1"
                onToggled: on => {
                    const next = Object.assign({}, section.value("fexConfig", {}) || {});
                    next[modelData.id] = on ? "1" : "0";
                    section.backend.setTweak(section.scope, "fexConfig", next);
                }
            }
        }
        Label { text: "Host thunks"; size: 13; color: Theme.text3 }
        Repeater {
            model: ["Vulkan", "GL", "drm"]
            ToggleRow {
                required property var modelData
                required property int index
                label: modelData
                divider: index < 2
                checked: (section.value("thunks", {}) || {})[modelData] !== false
                onToggled: on => {
                    const current = section.value("thunks", {}) || {};
                    const next = { Vulkan: current.Vulkan !== false, GL: current.GL !== false, drm: current.drm !== false };
                    next[modelData] = on;
                    section.backend.setTweak(section.scope, "thunks", next);
                }
            }
        }
    }

    Card {
        width: parent.width
        title: "Graphics"
        visible: section.opts.hdrSupported || section.opts.turnipDrivers.length > 1
        enabled: backend.settingsWritable && (!section.isGame || section.own.enabled !== false)
        opacity: enabled ? 1 : 0.5
        spacing: Theme.u(10)

        Choice {
            visible: section.opts.hdrSupported
            title: "HDR"
            readonly property var list: section.choices(["game", "auto", "off"], ["Set by game", "Auto HDR", "Off"])
            model: list.labels
            currentIndex: section.indexOf(list, "hdr", "game")
            onActivated: i => section.pick(list, "hdr", i)
        }
        Choice {
            visible: section.opts.turnipDrivers.length > 1
            title: "Turnip driver"
            readonly property var list: section.choices(section.opts.turnipDrivers.map(d => d.id),
                                                        section.opts.turnipDrivers.map(d => d.label))
            model: list.labels
            currentIndex: section.indexOf(list, "turnipDriver", "stable")
            onActivated: i => section.pick(list, "turnipDriver", i)
        }
    }

    Card {
        width: parent.width
        title: "CPU"
        enabled: backend.settingsWritable && (!section.isGame || section.own.enabled !== false)
        opacity: enabled ? 1 : 0.5
        spacing: Theme.u(10)

        Choice {
            objectName: "choice-cores"
            title: "Game CPU cores"
            readonly property string custom: typeof section.own.cores === "string" && section.opts.corePresets.indexOf(section.own.cores) < 0
                                             && section.own.cores !== "" ? section.own.cores : ""
            readonly property var list: section.choices(section.opts.corePresets.concat(custom ? [custom] : []),
                                                        section.opts.corePresets.map(p => section.presetNames[p] || p).concat(custom ? ["CPU " + custom] : []))
            model: list.labels
            currentIndex: section.indexOf(list, "cores", "all")
            onActivated: i => section.pick(list, "cores", i)
        }
        ToggleRow {
            visible: !!section.value("cores", "")
            label: "Wine CPU topology"
            description: "Tell Windows games only about the chosen cores"
            checked: section.value("wineTopology", false) === true
            onToggled: on => backend.setTweak(section.scope, "wineTopology", on)
        }
        SliderRow {
            label: "Game priority (nice)"
            from: -20
            to: 19
            stepSize: 1
            value: section.value("nice", 0)
            format: v => (v > 0 ? "+" : "") + Math.round(v)
            onMoved: v => niceWrites.push(Math.round(v))
        }
        Choice {
            title: "Gamescope CPU cores"
            readonly property var list: section.choices(section.opts.corePresets,
                                                        section.opts.corePresets.map(p => section.presetNames[p] || p))
            model: list.labels
            currentIndex: section.indexOf(list, "gamescopeCores", "all")
            onActivated: i => section.pick(list, "gamescopeCores", i)
        }
        SliderRow {
            label: "Gamescope priority (nice)"
            from: -20
            to: 19
            stepSize: 1
            value: section.value("gamescopeNice", 0)
            format: v => (v > 0 ? "+" : "") + Math.round(v)
            onMoved: v => gamescopeNiceWrites.push(Math.round(v))
        }
        Choice {
            visible: section.opts.schedulers.length > 1
            title: "CPU scheduler"
            readonly property var list: section.choices(section.opts.schedulers.map(s => s.id),
                                                        section.opts.schedulers.map(s => s.label))
            model: list.labels
            currentIndex: section.indexOf(list, "scheduler", "eevdf")
            onActivated: i => section.pick(list, "scheduler", i)
        }
        ToggleRow {
            visible: !section.isGame
            label: "Vulkan realtime queue"
            description: "Takes effect when Game Mode restarts"
            divider: false
            checked: section.tweaks.global.gamescopeVulkanRealtime === true
            onToggled: on => backend.setTweak("global", "gamescopeVulkanRealtime", on)
        }
    }

    Card {
        width: parent.width
        title: "Environment variables"
        enabled: backend.settingsWritable && (!section.isGame || section.own.enabled !== false)
        opacity: enabled ? 1 : 0.5
        readonly property var entries: {
            const env = section.isGame ? Object.assign({}, section.tweaks.global.env, section.own.env) : section.own.env || {};
            return Object.keys(env).filter(k => env[k] !== null).sort()
                .map(k => ({ k: k, v: env[k], inherited: section.isGame && (section.own.env || {})[k] === undefined }));
        }
        trailing: entries.length ? "" : "None set"
        Repeater {
            model: parent.entries
            SettingRow {
                required property var modelData
                label: modelData.k
                description: modelData.inherited ? "From all games" : ""
                Label {
                    width: Math.min(implicitWidth, Theme.u(200))
                    text: modelData.v
                    size: 14
                    color: Theme.text2
                }
                TapHandler { onTapped: envEditor.edit(modelData.k, modelData.v, true) }
            }
        }
        SteamButton {
            objectName: "env-add"
            text: "Add variable"
            onClicked: envEditor.edit("", "", false)
        }
    }

    EnvEditor {
        id: envEditor
        objectName: "env-editor"
        onDismissed: open = false
        onSaved: (name, value) => {
            const next = Object.assign({}, section.own.env);
            if (existing && name !== original)
                section.dropEnv(next, original);
            next[name] = value;
            section.backend.setTweak(section.scope, "env", next);
            open = false;
        }
        onRemoved: name => {
            const next = Object.assign({}, section.own.env);
            section.dropEnv(next, name);
            if (Object.keys(next).length)
                section.backend.setTweak(section.scope, "env", next);
            else
                section.backend.clearTweak(section.scope, "env");
            open = false;
        }
    }

    Card {
        width: parent.width
        visible: section.isGame && section.tweaks.games[section.scope] !== undefined
        ConfirmRow {
            label: "Reset this game"
            description: "Remove its own settings; it uses the settings for all games again"
            action: "Reset"
            onConfirmed: section.backend.forgetGame(section.scope)
        }
    }
}
