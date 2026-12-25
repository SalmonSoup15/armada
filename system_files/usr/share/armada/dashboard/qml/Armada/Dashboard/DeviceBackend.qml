import QtQuick

// Reads every value from where Steam's Quick Access Menu and Armada Control
// keep it, and writes changes back there. Nothing is cached here, so a change
// made in either place shows up on the bottom screen and the other way round.
QtObject {
    id: backend

    readonly property bool mock: false
    property string deviceName: "Handheld"
    property string socName: ""
    readonly property int sampleInterval: 1000
    signal sampled()
    signal settingFailed(string what, string reason)

    // Root-owned settings go through armada-control's session socket; without
    // it those controls show live state and point to Armada Control.
    property bool sessionAvailable: false
    readonly property bool bottomBrightnessWritable: sessionAvailable
    readonly property bool ledWritable: sessionAvailable
    readonly property bool fanCurveWritable: sessionAvailable
    readonly property bool bottomShellAvailable: sessionAvailable
    // Steam owns the top screen's brightness; Armada Control mirrors it.
    property bool brightnessAvailable: false
    property bool wifiAvailable: false
    property bool bluetoothAvailable: false
    property bool audioAvailable: false

    property bool wifiEnabled: false
    property string wifiNetwork: ""
    property bool bluetoothEnabled: false
    property bool micMuted: false
    property real brightness: 0
    property real bottomBrightness: 0
    // Armada drives both panels from Steam's slider unless this is off.
    property bool brightnessSync: true
    property real volume: 0

    property real batteryPercent: 0
    property bool charging: false
    property real powerDraw: 0
    property int batteryMinutesLeft: -1

    property var availableProfiles: ["eco", "balanced", "performance"]
    property var profileInfo: ({
        eco: { label: "Eco", governor: "", cpuMax: 1, gpuMax: 1, fanCurve: "", summary: "" },
        balanced: { label: "Balanced", governor: "", cpuMax: 1, gpuMax: 1, fanCurve: "", summary: "" },
        performance: { label: "Performance", governor: "", cpuMax: 1, gpuMax: 1, fanCurve: "", summary: "" },
        overclock: { label: "Overclocked", governor: "", cpuMax: 1, gpuMax: 1, fanCurve: "", summary: "" }
    })
    property string profile: "balanced"
    property var availableGovernors: []
    property string cpuGovernor: ""
    property string gpuLevel: "auto"
    property var gpuClockSteps: []
    property int manualGpuClockMin: 0
    property int manualGpuClockMax: 0
    property int manualGpuClock: 0

    property var fanCurves: ({ moderate: { label: "Moderate", points: [[0, 51], [100, 255]] } })
    property string fanCurve: "moderate"
    property string fanMode: ""
    property real fanPwm: 0
    property real fanRpm: 0
    property real temperature: 0

    property real cpuLoad: 0
    property real gpuLoad: 0
    property real cpuLittleMhz: 0
    property real cpuBigMhz: 0
    property real cpuPrimeMhz: 0
    property real gpuMhz: 0
    property real cpuTemp: 0
    property real gpuTemp: 0
    property real batteryTemp: 0
    property real memUsedGb: 0
    property real memTotalGb: 0
    readonly property real fps: -1

    property string gameName: ""
    property string gameAppid: ""
    property int gameSeconds: 0
    property real gameStart: 0

    property bool ledSupported: false
    property bool ledEnabled: false
    property string ledColor: "FFFFFF"
    property int ledSaturation: 100
    property int ledBrightness: 25
    property int ledMaxBrightness: 50
    property bool ledLinkBrightness: false

    property var env: ({})
    property var cpuPolicies: []
    property string gpuDevfreq: ""
    property int tick: 0

    readonly property string powerFactory: "/usr/share/armada/power-profiles.conf"
    readonly property string powerLocal: "/etc/armada/power-profiles.conf"
    readonly property string rgbConfig: "/etc/armada/rgb.json"
    readonly property string bottomBrightnessFile: "/etc/armada/bottom-screen-brightness"
    readonly property string brightnessSyncFile: "/etc/armada/bottom-screen-brightness-sync"
    readonly property string perfState: "/run/armada/perf-state.json"
    readonly property string steamState: "/run/armada/steam-state.json"
    readonly property string bottomShellFile: "/etc/armada/bottom-shell"
    readonly property string buttonsFile: "/etc/armada/buttons.json"
    property string prefsFile: ""

    property string bottomShell: "dashboard"
    property string armadaVersion: ""

    // Bottom-screen buttons: corner -> {label, source}, action -> label
    property bool buttonsAvailable: false
    property var buttonCorners: ({})
    property var buttonActions: ({})
    property var buttonMapping: ({})

    // The dashboard's own preferences
    property int dimSeconds: 0
    property int startPage: 0
    property bool clock24: false
    property bool fahrenheit: false
    property bool autoKeyboard: true

    // Typing on the top screen. Steam says when a text field wants a keyboard,
    // through the same mirror as its brightness.
    property bool inputAvailable: false
    property bool steamKeyboard: false
    property bool keyboardClaim: false
    function openInput() { if (inputAvailable) bridge.inputOpen() }
    function sendKey(code, down) { bridge.inputKey(code, down) }
    function movePointer(dx, dy) { bridge.inputMove(dx, dy) }
    function scrollWheel(dx, dy) { bridge.inputScroll(dx, dy) }
    function releaseInput() { bridge.inputRelease() }
    function claimSteamKeyboard(claimed) {
        keyboardClaim = claimed;
        if (sessionAvailable)
            session("steam_keyboard", { claimed: claimed });
    }
    function steamKeyboardCommand(command) { session("steam_keyboard", { claimed: keyboardClaim, command: command }) }

    property QtObject vela: VelaLink { backend: backend }
    property QtObject recorder: RecorderLink { backend: backend }

    function session(action, payload, tag) {
        bridge.sessionCall(action, payload || {}, tag || action);
    }

    readonly property var socNames: ({
        SM8250: "Snapdragon 865", SM8550: "Snapdragon 8 Gen 2",
        SM8650: "Snapdragon 8 Gen 3", SM8750: "Snapdragon 8 Elite", SM7750: "Snapdragon 8s Gen 4"
    })

    // Power: armada-powerd

    function parseIni(text, into) {
        let section = "";
        for (const raw of text.split("\n")) {
            const line = raw.trim();
            if (!line || line[0] === "#" || line[0] === ";")
                continue;
            if (line[0] === "[" && line.endsWith("]")) {
                section = line.slice(1, -1).trim();
                into[section] = into[section] || {};
            } else if (section && line.indexOf("=") > 0) {
                const i = line.indexOf("=");
                into[section][line.slice(0, i).trim()] = line.slice(i + 1).trim();
            }
        }
        return into;
    }

    function loadPowerConfig() {
        const ini = parseIni(bridge.readText(powerLocal), parseIni(bridge.readText(powerFactory), {}));
        const curves = {};
        for (const section in ini) {
            if (!section.startsWith("fan_curve."))
                continue;
            const points = (ini[section].curve || "").split(",").map(p => p.split(":").map(Number))
                .filter(p => p.length === 2 && !isNaN(p[0]) && !isNaN(p[1]))
                .sort((a, b) => a[0] - b[0]);
            if (points.length)
                curves[section.slice(10)] = { label: ini[section].label || section.slice(10), points: points };
        }
        loadPowerLimits(ini);
        const policies = options.power.cpuPolicies;
        const fastest = policies[policies.length - 1];
        const info = {};
        for (const id of ["eco", "balanced", "performance", "overclock"]) {
            if (id === "overclock" && !ini["profile.overclock"])
                continue;
            const p = ini["profile." + id] || {};
            // Underclock caps replace cpu_max, so report what the fastest cores may reach.
            const cpuMax = fastest ? Math.min(1, powerLimits[id].cpuMaxKhz[fastest.id] / fastest.khz[fastest.khz.length - 1])
                                   : parseFloat(p.cpu_max || "1");
            const gpuMax = parseFloat(p.gpu_max || "1");
            let curve = (p.fan_curve || "").toLowerCase();
            // Armada Control can give a profile its own curve inline, as "temp:pwm,...".
            if (curve && !curves[curve] && curve.indexOf(":") >= 0) {
                const points = curve.split(",").map(q => q.split(":").map(Number))
                    .filter(q => q.length === 2 && !isNaN(q[0]) && !isNaN(q[1])).sort((a, b) => a[0] - b[0]);
                curve = "custom-" + id;
                curves[curve] = { label: "Custom", points: points.length ? points : [[0, 51], [100, 255]], custom: true };
            }
            const fan = (curves[curve] ? curves[curve].label.toLowerCase() : "default") + " fan curve.";
            info[id] = {
                label: p.label || id.charAt(0).toUpperCase() + id.slice(1),
                governor: p.cpu_governor || "",
                cpuMax: cpuMax,
                gpuMax: gpuMax,
                fanCurve: curve,
                summary: id === "overclock"
                    ? (p.gpu_max_mhz ? "Tuned for this chip: GPU up to " + p.gpu_max_mhz + " MHz" : "GPU one step above stock")
                      + ((p.cpu_boost || "0") === "1" ? ", CPU boost, " : ", ") + fan
                    : "CPU up to " + Math.round(cpuMax * 100) + "%, GPU up to " + Math.round(gpuMax * 100) + "%, " + fan
            };
        }
        if (Object.keys(curves).length)
            fanCurves = curves;
        profileInfo = info;
        fanCurve = info[profile] ? info[profile].fanCurve : fanCurve;
    }

    function profileId(label) {
        for (const id in profileInfo)
            if (profileInfo[id].label === label || id === String(label).toLowerCase())
                return id;
        return String(label).toLowerCase();
    }

    function applyPower(props) {
        if (props.Profile !== undefined) {
            profile = profileId(props.Profile);
            if (profileInfo[profile] && profileInfo[profile].fanCurve)
                fanCurve = profileInfo[profile].fanCurve;
        }
        if (props.AvailableProfiles !== undefined)
            availableProfiles = props.AvailableProfiles.map(profileId);
        if (props.AvailableCpuScalingGovernors !== undefined) availableGovernors = props.AvailableCpuScalingGovernors;
        if (props.CpuScalingGovernor !== undefined) cpuGovernor = props.CpuScalingGovernor;
        if (props.GpuPerformanceLevel !== undefined) gpuLevel = props.GpuPerformanceLevel;
        if (props.ManualGpuClock !== undefined) manualGpuClock = props.ManualGpuClock;
        if (props.ManualGpuClockMin !== undefined) manualGpuClockMin = props.ManualGpuClockMin;
        if (props.ManualGpuClockMax !== undefined) manualGpuClockMax = props.ManualGpuClockMax;
        if (props.FanMode !== undefined) fanMode = props.FanMode;
        if (props.FanPwm !== undefined) fanPwm = props.FanPwm;
        if (props.FanRpm !== undefined) fanRpm = props.FanRpm;
        if (props.Temperature !== undefined) temperature = props.Temperature;
    }

    function setPower(prop, value) {
        const error = bridge.setPower(prop, value);
        if (error)
            console.warn("armada-dashboard: setting " + prop + " failed: " + error);
    }

    function setProfile(p) {
        if (profileInfo[p])
            setPower("Profile", profileInfo[p].label);
    }
    function setCpuGovernor(g) { setPower("CpuScalingGovernor", g) }
    function setGpuLevel(level) { setPower("GpuPerformanceLevel", level) }
    function setManualGpuClock(mhz) { setPower("ManualGpuClock", mhz) }
    function setFanCurve(name) {
        if (fanCurves[name] && !fanCurves[name].custom)
            session("set_profile_fan_curve", { profile: profile, curve: name });
    }

    // Lighting and bottom screen: files Armada Control writes

    function loadRgb() {
        const c = bridge.readJson(rgbConfig);
        ledEnabled = c.enabled === true;
        ledColor = typeof c.color === "string" ? c.color.toUpperCase() : "FFFFFF";
        ledSaturation = c.saturation !== undefined ? c.saturation : 100;
        ledBrightness = c.brightness !== undefined ? c.brightness : 25;
        ledMaxBrightness = c.maxBrightness !== undefined ? c.maxBrightness : 50;
        ledLinkBrightness = c.linkBrightness === true;
    }
    property Throttle ledWrites: Throttle {
        onFire: value => backend.session("set_rgb", value)
    }
    function setLed(config) {
        const next = {
            enabled: ledEnabled, linkBrightness: ledLinkBrightness, color: ledColor,
            saturation: ledSaturation, maxBrightness: ledMaxBrightness, brightness: ledBrightness
        };
        for (const key in config)
            next[key] = config[key];
        ledWrites.push(next);
    }

    function loadBottomBrightness() {
        brightnessSync = bridge.readText(brightnessSyncFile).trim() !== "0";
        const saved = parseInt(bridge.readText(bottomBrightnessFile));
        if (!isNaN(saved)) {
            bottomBrightness = saved;
            return;
        }
        const light = env.ARMADA_SECONDARY_BACKLIGHT;
        if (light) {
            const now = parseInt(bridge.readText("/sys/class/backlight/" + light + "/brightness"));
            const max = parseInt(bridge.readText("/sys/class/backlight/" + light + "/max_brightness"));
            if (max > 0 && !isNaN(now))
                bottomBrightness = Math.round(now / max * 100);
        }
    }
    property Throttle bottomBrightnessWrites: Throttle {
        onFire: value => backend.session("set_bottom_screen_brightness", { brightness: value })
    }
    function setBottomBrightness(v) { bottomBrightnessWrites.push(Math.round(v)) }
    function setBrightnessSync(on) {
        brightnessSync = on;
        session("set_bottom_screen_brightness_sync", { enabled: on }, "brightness-sync");
    }

    function loadSteamState() {
        const state = bridge.readJson(steamState);
        brightnessAvailable = typeof state.brightness === "number";
        if (brightnessAvailable)
            brightness = state.brightness;
        steamKeyboard = state.keyboard === true;
        vela.installed = state.vela === true;
    }
    property Throttle brightnessWrites: Throttle {
        onFire: value => backend.session("request_steam_brightness", { brightness: value })
    }
    function setBrightness(v) { brightnessWrites.push(Math.round(v)) }

    function loadBottomShell() {
        const value = bridge.readText(bottomShellFile).trim();
        bottomShell = value === "plasma" ? "plasma" : "dashboard";
    }
    function setBottomShell(shell) { session("set_bottom_shell", { shell: shell }) }

    function loadButtons() { session("get_buttons", {}, "buttons") }
    function setButton(corner, action) {
        const mapping = {};
        for (const key in buttonMapping)
            mapping[key] = buttonMapping[key];
        mapping[corner] = action;
        session("set_buttons", { mapping: mapping }, "buttons-set");
    }
    function resetButtons() { session("set_buttons", { mapping: {} }, "buttons-set") }

    function loadPrefs() {
        const p = bridge.readJson(prefsFile);
        dimSeconds = typeof p.dimSeconds === "number" ? p.dimSeconds : 0;
        startPage = typeof p.startPage === "number" ? p.startPage : 0;
        clock24 = p.clock24 === true;
        fahrenheit = p.fahrenheit === true;
        autoKeyboard = p.autoKeyboard !== false;
    }
    function setPref(key, value) {
        backend[key] = value;
        bridge.writeJson(prefsFile, { dimSeconds: dimSeconds, startPage: startPage, clock24: clock24, fahrenheit: fahrenheit,
                                       autoKeyboard: autoKeyboard });
    }

    // Everything else Armada Control sets. Choices come from the same files and
    // helpers; reads from the same files or daemon getters; writes go to the
    // daemon's session socket, which validates them like Armada Control's own.

    property var options: ({ fexProfiles: [], fexSwitches: [], corePresets: ["all"], schedulers: [],
                             hdrSupported: false, turnipDrivers: [], controllerTypes: [], sleepModes: [],
                             power: { cpuPolicies: [], gpuMhz: [], governors: [], underclocks: {}, maxPwm: 255 } })
    property var tweaks: ({ global: {}, factory: {}, games: {} })
    property var system: ({})
    property var powerLimits: ({})
    property int chargingFanPercent: 0
    readonly property bool settingsWritable: sessionAvailable
    readonly property string tweaksFile: "/etc/armada/game-tweaks.json"
    readonly property var systemFiles: ["/etc/armada/gyro.conf", "/etc/armada/swipe-gestures.conf",
                                        "/etc/armada/controller.conf", "/etc/armada/sleep.conf",
                                        "/etc/armada/rumble.conf"]

    function loadTweaks() { tweaks = bridge.gameTweaks() }

    // scope is "global" or a Steam appid. Cores, priority and scheduler of the
    // running game change at once; the rest applies at the next launch.
    function setTweak(scope, key, value) { patchTweaks(scope, [[key, value]]) }
    function clearTweak(scope, key) { patchTweaks(scope, [[key, undefined]]) }
    function patchTweaks(scope, pairs) {
        const changes = [];
        const base = scope === "global" ? ["global"] : ["games", String(scope)];
        if (scope !== "global" && !(tweaks.games[scope] || {}).name && scope === gameAppid && gameName)
            changes.push({ path: base.concat(["name"]), value: gameName });
        for (const [key, value] of pairs)
            changes.push(value === undefined ? { path: base.concat([key]), remove: true }
                                             : { path: base.concat([key]), value: value });
        const live = pairs.some(([key]) => ["cores", "nice", "scheduler", "gamescopeCores", "gamescopeNice"].indexOf(key) >= 0);
        session("patch_tweaks", { changes: changes }, live && (scope === "global" || scope === gameAppid) ? "tweaks-live" : "tweaks");
    }
    function forgetGame(appid) {
        session("patch_tweaks", { changes: [{ path: ["games", String(appid)], remove: true }] }, "tweaks");
    }

    function loadSystem() {
        for (const action of ["get_ssh_enabled", "get_mtp_enabled", "get_swipe_gestures_enabled", "get_gyro",
                              "get_rumble", "get_controller_type", "get_desktop_mode", "get_abl_version", "get_bottom_screen_enabled"])
            session(action, {}, "sys:" + action);
        const conf = bridge.readText("/etc/armada/sleep.conf").match(/^suspend_mode=(\S+)/m);
        updateSystem({ sleepMode: conf ? conf[1] : (env.ARMADA_SUSPEND_MODE || "s2idle") });
    }
    function updateSystem(values) {
        const next = {};
        for (const key in system) next[key] = system[key];
        for (const key in values) next[key] = values[key];
        system = next;
    }
    readonly property var systemSetters: ({
        mtp: ["set_mtp_enabled", "enabled"], swipe: ["set_swipe_gestures_enabled", "enabled"],
        gyro: ["set_gyro_enabled", "enabled"], gyroOrientation: ["set_gyro_orientation", "orientation"],
        rumble: ["set_rumble_strength", "strength"],
        controllerType: ["set_controller_type", "value"], desktopMode: ["set_desktop_mode", "value"],
        sleepMode: ["set_sleep_mode", "value"], bottomScreen: ["set_bottom_screen_enabled", "enabled"]
    })
    function setSystem(key, value) {
        const setter = systemSetters[key];
        if (!setter)
            return;
        const payload = {};
        payload[setter[1]] = value;
        const values = {};
        values[key] = value;
        updateSystem(values);
        session(setter[0], payload, "sys-set:" + key);
    }
    function restartGameMode() { session("restart_game_mode", {}, "restart") }

    // Overclock tuning runs as a root service; this only starts, stops and reads it.
    property var overclock: ({ offered: false, running: false, status: "idle", gpu: [], blocked: "",
                               cpuBoost: { available: false, result: "untested" }, result: null, fallbackAt: 0 })
    readonly property string overclockFile: "/var/lib/armada/overclock.json"
    function loadOverclock() { if (sessionAvailable) session("get_overclock_tune", {}, "oc:get") }
    function startOverclockTune() { session("start_overclock_tune", {}, "oc:act") }
    function cancelOverclockTune() { session("cancel_overclock_tune", {}, "oc:act") }
    function resetOverclockTune() { session("reset_overclock_tune", {}, "oc:act") }
    function dismissOverclockNotice() { session("dismiss_overclock_notice", {}, "oc:act") }
    property Timer overclockPoll: Timer {
        interval: 2000
        repeat: true
        running: backend.overclock.running === true
        onTriggered: backend.loadOverclock()
    }

    function loadPowerLimits(ini) {
        const limits = {};
        const gpu = options.power.gpuMhz;
        // Ratios are of the stock maximum; steps above it belong to the Overclocked profile.
        const top = options.power.gpuStockMhz || (gpu.length ? gpu[gpu.length - 1] : 0);
        const above = gpu.filter(v => v > top);
        const atMost = (steps, value) => steps.filter(v => v <= value).pop() || steps[0] || 0;
        for (const id of ["eco", "balanced", "performance", "overclock"]) {
            if (id === "overclock" && !ini["profile.overclock"])
                continue;
            const p = ini["profile." + id] || {};
            const caps = {};
            const preset = (options.power.underclocks || {})[(p.cpu_underclock || "").toLowerCase()] || {};
            for (const policy of options.power.cpuPolicies) {
                const key = "cpu_max_policy" + policy.id;
                const own = parseInt(p[key]);
                caps[policy.id] = !isNaN(own) ? own : preset[key] ? atMost(policy.khz, preset[key])
                    : atMost(policy.khz, policy.khz[policy.khz.length - 1] * parseFloat(p.cpu_max || "1"));
            }
            const maxMhz = parseInt(p.gpu_max_mhz);
            const minMhz = parseInt(p.gpu_min_mhz);
            const steps = parseInt(p.gpu_overclock_steps || "0");
            limits[id] = {
                governor: p.cpu_governor || "",
                underclock: (p.cpu_underclock || "none").toLowerCase(),
                cpuMaxKhz: caps,
                gpuMaxMhz: !isNaN(maxMhz) ? maxMhz : steps > 0 && above.length ? above[Math.min(steps, above.length) - 1]
                    : atMost(gpu, top * parseFloat(p.gpu_max || "1")),
                gpuMinMhz: !isNaN(minMhz) ? minMhz : atMost(gpu, top * parseFloat(p.gpu_min || "0"))
            };
        }
        powerLimits = limits;
        const maxPwm = options.power.maxPwm || 255;
        chargingFanPercent = Math.round(parseInt((ini.fan || {}).charging_pwm || "0") / maxPwm * 100);
    }
    function setProfileLimits(id, patch) {
        const payload = { profile: id };
        for (const key in patch)
            payload[key] = patch[key];
        session("set_profile_limits", payload, "power-limits");
    }
    property Throttle chargingFanWrites: Throttle {
        onFire: value => backend.session("set_charging_fan_pwm", { pwm: value }, "charging-fan")
    }
    function setChargingFan(percent) {
        chargingFanPercent = percent;
        chargingFanWrites.push(Math.round(percent / 100 * (options.power.maxPwm || 255)));
    }

    // Current game: the session daemon records each launch

    function loadGame() {
        const override = bridge.readJson(perfState).override;
        const pid = override && override.pid ? override.pid : 0;
        const start = pid ? bridge.processStart(pid) : 0;
        if (!start) {
            gameName = "";
            gameAppid = "";
            gameStart = 0;
            return;
        }
        if (start === gameStart)
            return;
        gameStart = start;
        const appid = override.appid;
        gameAppid = appid ? String(appid) : "";
        let name = "";
        if (appid) {
            const manifests = bridge.glob(bridge.home() + "/.local/share/Steam/steamapps/appmanifest_" + appid + ".acf")
                .concat(bridge.glob("/run/media/*/*/steamapps/appmanifest_" + appid + ".acf"))
                .concat(bridge.glob("/run/media/*/steamapps/appmanifest_" + appid + ".acf"));
            for (const m of manifests) {
                const match = bridge.readText(m).match(/"name"\s+"([^"]*)"/);
                if (match) {
                    name = match[1];
                    break;
                }
            }
        }
        gameName = name || bridge.shortcutName(gameAppid) || "Non-Steam game";
    }

    // Network, Bluetooth and audio: the same services Steam uses

    readonly property string nm: "org.freedesktop.NetworkManager"
    readonly property string nmPath: "/org/freedesktop/NetworkManager"

    function loadWifi() {
        const enabled = bridge.dbusGet("system", nm, nmPath, nm, "WirelessEnabled");
        wifiAvailable = enabled !== null && enabled !== undefined;
        wifiEnabled = enabled === true;
        const primary = bridge.dbusGet("system", nm, nmPath, nm, "PrimaryConnection");
        const id = primary && primary !== "/" ? bridge.dbusGet("system", nm, primary, nm + ".Connection.Active", "Id") : null;
        wifiNetwork = id ? id : (wifiEnabled ? "Not connected" : "");
    }
    function setWifiEnabled(on) { bridge.dbusSet("system", nm, nmPath, nm, "WirelessEnabled", "b", on) }

    function loadBluetooth() {
        const powered = bridge.dbusGet("system", "org.bluez", "/org/bluez/hci0", "org.bluez.Adapter1", "Powered");
        bluetoothAvailable = powered !== null && powered !== undefined;
        bluetoothEnabled = powered === true;
    }
    function setBluetoothEnabled(on) {
        bridge.dbusSet("system", "org.bluez", "/org/bluez/hci0", "org.bluez.Adapter1", "Powered", "b", on);
    }

    function readVolume(node) {
        const r = bridge.run(["wpctl", "get-volume", node]);
        const m = r.code === 0 ? r.out.match(/Volume:\s*([0-9.]+)(.*)/) : null;
        return m ? { volume: parseFloat(m[1]) * 100, muted: m[2].indexOf("MUTED") >= 0 } : null;
    }
    function loadAudio() {
        const sink = readVolume("@DEFAULT_AUDIO_SINK@");
        audioAvailable = sink !== null;
        if (sink)
            volume = sink.volume;
        const source = readVolume("@DEFAULT_AUDIO_SOURCE@");
        if (source)
            micMuted = source.muted;
    }
    property real pendingVolume: -1
    property Timer volumeThrottle: Timer {
        interval: 80
        onTriggered: {
            bridge.run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", (backend.pendingVolume / 100).toFixed(2)]);
            backend.loadAudio();
        }
    }
    function setVolume(v) {
        pendingVolume = v;
        if (!volumeThrottle.running)
            volumeThrottle.start();
    }
    function setMicMuted(on) {
        bridge.run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SOURCE@", on ? "1" : "0"]);
        loadAudio();
    }

    // Telemetry

    function readMhz(path, divisor) {
        const v = parseInt(bridge.readText(path));
        return isNaN(v) ? 0 : v / divisor;
    }

    // Set by the window: nothing is polled behind a dark screen.
    property bool asleep: false
    property bool audioShown: true
    onAudioShownChanged: if (audioShown && !asleep) loadAudio()
    property real sampledAt: 0

    function start() {
        sessionAvailable = bridge.sessionAvailable();
        if (!sessionAvailable)
            return;
        loadButtons();
        loadSystem();
        loadOverclock();
        session("steam_keyboard", { claimed: keyboardClaim });
    }

    function sample() {
        if (!sessionAvailable)
            start();
        const now = Date.now();
        const s = bridge.sample(sampledAt ? (now - sampledAt) / 1000 : 0);
        sampledAt = now;
        for (const key in s)
            backend[key] = s[key];
        const n = cpuPolicies.length;
        if (n) {
            cpuLittleMhz = readMhz(cpuPolicies[0] + "/scaling_cur_freq", 1000);
            cpuBigMhz = readMhz(cpuPolicies[Math.min(1, n - 1)] + "/scaling_cur_freq", 1000);
            cpuPrimeMhz = readMhz(cpuPolicies[n - 1] + "/scaling_cur_freq", 1000);
        }
        if (gpuDevfreq)
            gpuMhz = readMhz(gpuDevfreq + "/cur_freq", 1000000);
        if (gameStart)
            gameSeconds = Math.max(0, Date.now() / 1000 - gameStart);
        // PipeWire and the game process have no change signal here; poll them slowly.
        if (tick % 2 === 0) {
            if (audioShown)
                loadAudio();
            loadGame();
        }
        tick++;
        sampled();
    }

    property Timer sampler: Timer {
        interval: backend.sampleInterval
        running: !backend.asleep
        repeat: true
        triggeredOnStart: true
        onTriggered: backend.sample()
    }

    property Connections bridgeEvents: Connections {
        target: bridge
        function onPowerChanged(changed) { backend.applyPower(changed) }
        function onFileChanged(path) {
            if (path === backend.powerLocal || path === backend.powerFactory) backend.loadPowerConfig();
            else if (path === backend.rgbConfig) backend.loadRgb();
            else if (path === backend.bottomBrightnessFile || path === backend.brightnessSyncFile) backend.loadBottomBrightness();
            else if (path === backend.perfState) backend.loadGame();
            else if (path === backend.steamState) backend.loadSteamState();
            else if (path === backend.vela.stateFile) backend.vela.load();
            else if (path === backend.recorder.stateFile) backend.recorder.load();
            else if (path === backend.bottomShellFile) backend.loadBottomShell();
            else if (path === backend.buttonsFile) backend.loadButtons();
            else if (path === backend.prefsFile) backend.loadPrefs();
            else if (path === backend.tweaksFile) backend.loadTweaks();
            else if (path === backend.overclockFile) backend.loadOverclock();
            else if (backend.systemFiles.indexOf(path) >= 0) backend.loadSystem();
        }
        function onSessionDone(tag, ok, result) {
            if (tag === "vela-change") {
                backend.vela.sent(ok, result);
                return;
            }
            if (tag === "recording") {
                backend.recorder.sent(ok, result);
                return;
            }
            if (!ok) {
                console.warn("armada-dashboard: " + tag + " failed: " + result);
                if (tag === "buttons-set") backend.loadButtons();
                else if (tag.startsWith("sys-set:")) backend.loadSystem();
                else if (tag.startsWith("tweaks")) backend.loadTweaks();
                else if (tag === "power-limits" || tag === "charging-fan") backend.loadPowerConfig();
                else if (tag === "oc:act") backend.loadOverclock();
                else if (tag === "brightness-sync") backend.loadBottomBrightness();
                backend.settingFailed(tag, String(result));
                return;
            }
            if (tag === "tweaks-live")
                backend.session("reapply_perf", {}, "reapply");
            if (tag === "oc:get") {
                backend.overclock = result || backend.overclock;
                return;
            }
            if (tag === "oc:act") {
                backend.loadOverclock();
                return;
            }
            if (tag.startsWith("sys:")) {
                const r = result || {};
                const values = {};
                if (tag === "sys:get_ssh_enabled") values.ssh = r.enabled === true;
                else if (tag === "sys:get_mtp_enabled") values.mtp = r.enabled === true;
                else if (tag === "sys:get_swipe_gestures_enabled") values.swipe = r.enabled === true;
                else if (tag === "sys:get_gyro") {
                    values.gyroSupported = r.supported === true;
                    values.gyro = r.enabled === true;
                    values.gyroOrientation = r.orientation || "default";
                } else if (tag === "sys:get_rumble") {
                    values.rumbleSupported = r.supported === true;
                    values.rumble = typeof r.strength === "number" ? r.strength : 100;
                } else if (tag === "sys:get_controller_type") values.controllerType = r.value || "";
                else if (tag === "sys:get_desktop_mode") values.desktopMode = r.value || "";
                else if (tag === "sys:get_abl_version") values.ablVersion = r.version || "";
                else if (tag === "sys:get_bottom_screen_enabled") values.bottomScreen = r.enabled === true;
                backend.updateSystem(values);
                return;
            }
            if (tag === "buttons" && result && result.corners) {
                backend.buttonCorners = result.corners;
                backend.buttonActions = result.actions;
                backend.buttonMapping = result.mapping;
                backend.buttonsAvailable = Object.keys(result.corners).length > 0;
            } else if (tag === "buttons-set" && result && result.mapping) {
                backend.buttonMapping = result.mapping;
            }
        }
        function onDbusChanged(name, path, iface, changed) {
            if (name === backend.nm) backend.loadWifi();
            else if (name === "org.bluez") backend.loadBluetooth();
        }
    }

    Component.onCompleted: {
        const parsed = bridge.deviceEnv();
        env = parsed;
        if (parsed.ARMADA_DEVICE_NAME && parsed.ARMADA_DEVICE_NAME !== "unknown")
            deviceName = parsed.ARMADA_DEVICE_NAME;
        socName = socNames[parsed.ARMADA_SOC_CLASS] || parsed.ARMADA_SOC_CLASS || "";
        ledSupported = (parsed.ARMADA_DEVICE_TAGS || "").split(",").indexOf("rgb") >= 0;

        cpuPolicies = bridge.glob("/sys/devices/system/cpu/cpufreq/policy*")
            .sort((a, b) => parseInt(a.replace(/\D+/g, "")) - parseInt(b.replace(/\D+/g, "")));
        const gpus = bridge.glob("/sys/class/devfreq/*.gpu");
        gpuDevfreq = gpus.length ? gpus[0] : "";
        if (gpuDevfreq)
            gpuClockSteps = bridge.readText(gpuDevfreq + "/available_frequencies").trim().split(/\s+/)
                .map(Number).filter(v => v > 0).map(v => Math.round(v / 1000000)).sort((a, b) => a - b);

        inputAvailable = bridge.inputAvailable();
        prefsFile = bridge.home() + "/.config/armada/dashboard.json";
        armadaVersion = bridge.readText("/usr/lib/armada/version").trim();
        loadPrefs();
        // Its folder must exist to be watched for changes made in Steam.
        if (bridge.readText(prefsFile) === "")
            setPref("startPage", startPage);
        loadSteamState();
        recorder.load();
        loadBottomShell();

        options = bridge.armadaOptions(parsed);
        loadTweaks();
        start();
        loadPowerConfig();
        applyPower(bridge.powerProperties());
        loadRgb();
        loadBottomBrightness();
        loadGame();
        loadWifi();
        loadBluetooth();
        loadAudio();

        for (const f of [powerLocal, powerFactory, rgbConfig, bottomBrightnessFile, brightnessSyncFile, perfState, steamState, vela.stateFile, recorder.stateFile,
                         bottomShellFile, buttonsFile, tweaksFile, overclockFile, prefsFile].concat(systemFiles))
            bridge.watch(f);
        bridge.dbusWatch("system", nm, nmPath, nm);
        bridge.dbusWatch("system", "org.bluez", "/org/bluez/hci0", "org.bluez.Adapter1");
    }
}
