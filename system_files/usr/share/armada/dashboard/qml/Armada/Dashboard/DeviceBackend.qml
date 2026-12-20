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
    property real volume: 0

    property real batteryPercent: 0
    property bool charging: false
    property real powerDraw: 0
    property int batteryMinutesLeft: -1

    property var availableProfiles: ["eco", "balanced", "performance"]
    property var profileInfo: ({
        eco: { label: "Eco", governor: "", cpuMax: 1, gpuMax: 1, fanCurve: "", summary: "" },
        balanced: { label: "Balanced", governor: "", cpuMax: 1, gpuMax: 1, fanCurve: "", summary: "" },
        performance: { label: "Performance", governor: "", cpuMax: 1, gpuMax: 1, fanCurve: "", summary: "" }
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
        const info = {};
        for (const id of ["eco", "balanced", "performance"]) {
            const p = ini["profile." + id] || {};
            const cpuMax = parseFloat(p.cpu_max || "1");
            const gpuMax = parseFloat(p.gpu_max || "1");
            let curve = (p.fan_curve || "").toLowerCase();
            // Armada Control can give a profile its own curve inline, as "temp:pwm,...".
            if (curve && !curves[curve] && curve.indexOf(":") >= 0) {
                const points = curve.split(",").map(q => q.split(":").map(Number))
                    .filter(q => q.length === 2 && !isNaN(q[0]) && !isNaN(q[1])).sort((a, b) => a[0] - b[0]);
                curve = "custom-" + id;
                curves[curve] = { label: "Custom", points: points.length ? points : [[0, 51], [100, 255]], custom: true };
            }
            info[id] = {
                label: p.label || id.charAt(0).toUpperCase() + id.slice(1),
                governor: p.cpu_governor || "",
                cpuMax: cpuMax,
                gpuMax: gpuMax,
                fanCurve: curve,
                summary: "CPU up to " + Math.round(cpuMax * 100) + "%, GPU up to " + Math.round(gpuMax * 100)
                         + "%, " + (curves[curve] ? curves[curve].label.toLowerCase() : "default") + " fan curve."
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

    function loadSteamState() {
        const state = bridge.readJson(steamState);
        brightnessAvailable = typeof state.brightness === "number";
        if (brightnessAvailable)
            brightness = state.brightness;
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
    }
    function setPref(key, value) {
        backend[key] = value;
        bridge.writeJson(prefsFile, { dimSeconds: dimSeconds, startPage: startPage, clock24: clock24, fahrenheit: fahrenheit });
    }

    // Current game: the session daemon records each launch

    function loadGame() {
        const override = bridge.readJson(perfState).override;
        const pid = override && override.pid ? override.pid : 0;
        const start = pid ? bridge.processStart(pid) : 0;
        if (!start) {
            gameName = "";
            gameStart = 0;
            return;
        }
        if (start === gameStart)
            return;
        gameStart = start;
        const appid = override.appid;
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
        gameName = name || "Non-Steam game";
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

    function sample() {
        const s = bridge.sample(sampleInterval / 1000);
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
            loadAudio();
            loadGame();
        }
        tick++;
        sampled();
    }

    property Timer sampler: Timer {
        interval: backend.sampleInterval
        running: true
        repeat: true
        onTriggered: backend.sample()
    }

    property Connections bridgeEvents: Connections {
        target: bridge
        function onPowerChanged(changed) { backend.applyPower(changed) }
        function onFileChanged(path) {
            if (path === backend.powerLocal || path === backend.powerFactory) backend.loadPowerConfig();
            else if (path === backend.rgbConfig) backend.loadRgb();
            else if (path === backend.bottomBrightnessFile) backend.loadBottomBrightness();
            else if (path === backend.perfState) backend.loadGame();
            else if (path === backend.steamState) backend.loadSteamState();
            else if (path === backend.bottomShellFile) backend.loadBottomShell();
            else if (path === backend.buttonsFile) backend.loadButtons();
        }
        function onSessionDone(tag, ok, result) {
            if (!ok) {
                console.warn("armada-dashboard: " + tag + " failed: " + result);
                if (tag === "buttons-set") backend.loadButtons();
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

        sessionAvailable = bridge.sessionAvailable();
        prefsFile = bridge.home() + "/.config/armada/dashboard.json";
        armadaVersion = bridge.readText("/usr/lib/armada/version").trim();
        loadPrefs();
        loadSteamState();
        loadBottomShell();
        if (sessionAvailable)
            loadButtons();

        loadPowerConfig();
        applyPower(bridge.powerProperties());
        loadRgb();
        loadBottomBrightness();
        loadGame();
        loadWifi();
        loadBluetooth();
        loadAudio();

        for (const f of [powerLocal, powerFactory, rgbConfig, bottomBrightnessFile, perfState, steamState,
                         bottomShellFile, buttonsFile])
            bridge.watch(f);
        bridge.dbusWatch("system", nm, nmPath, nm);
        bridge.dbusWatch("system", "org.bluez", "/org/bluez/hci0", "org.bluez.Adapter1");
        sample();
    }
}
