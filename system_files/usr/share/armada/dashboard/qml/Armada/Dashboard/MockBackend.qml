import QtQuick

// Simulated device for development off the handheld. Property names and
// value ranges follow armada-powerd's GetStatus, power-profiles.conf and
// armada-rgb's LightingConfig.
QtObject {
    id: backend

    readonly property bool mock: true
    readonly property string deviceName: "AYN Thor"
    readonly property string socName: "Snapdragon 8 Gen 2"
    readonly property int sampleInterval: 500

    signal sampled()

    readonly property bool brightnessAvailable: true
    readonly property bool bottomBrightnessWritable: true
    readonly property bool ledWritable: true
    readonly property bool fanCurveWritable: true
    readonly property bool wifiAvailable: true
    readonly property bool bluetoothAvailable: true
    readonly property bool audioAvailable: true
    readonly property bool bottomShellAvailable: true
    property string bottomShell: "dashboard"
    readonly property string armadaVersion: "mock"

    readonly property bool buttonsAvailable: true
    readonly property var buttonCorners: ({
        topLeft: { label: "Select", source: "Select" },
        topRight: { label: "Start", source: "Start" },
        bottomLeft: { label: "Home", source: "Guide" },
        bottomRight: { label: "Back", source: "QuickAccess" }
    })
    readonly property var buttonActions: ({
        Guide: "Steam", QuickAccess: "Quick Access", Select: "View", Start: "Menu", Screenshot: "Screenshot", Flashback: "Save Flashback",
        LeftPaddle1: "L4", RightPaddle1: "R4", LeftPaddle2: "L5", RightPaddle2: "R5", None: "Nothing"
    })
    property var buttonMapping: ({ topLeft: "Select", topRight: "Start", bottomLeft: "Guide", bottomRight: "QuickAccess" })

    property int dimSeconds: 0
    property int startPage: 0
    property bool clock24: false
    property bool fahrenheit: false
    property bool autoKeyboard: true

    // Typing: what would have reached the top screen
    readonly property bool inputAvailable: true
    property bool steamKeyboard: false
    property bool keyboardClaim: false
    property var inputLog: []
    function logInput(entry) { inputLog = inputLog.concat([entry]) }
    function openInput() {}
    function sendKey(code, down) { logInput([code, down ? 1 : 0]) }
    function movePointer(dx, dy) { logInput(["move", dx, dy]) }
    function scrollWheel(dx, dy) { logInput(["scroll", dx, dy]) }
    function releaseInput() { logInput(["release"]) }
    function claimSteamKeyboard(claimed) { keyboardClaim = claimed }
    function steamKeyboardCommand(command) {
        logInput([command]);
        if (command === "close")
            steamKeyboard = false;
    }

    // Quick settings
    property bool wifiEnabled: true
    property string wifiNetwork: "Home 5G"
    property bool bluetoothEnabled: true
    property bool micMuted: false
    property real brightness: 72
    property real bottomBrightness: 55
    property bool brightnessSync: true
    property real volume: 60

    // Power and battery
    property real batteryPercent: 78
    property bool charging: false
    property real powerDraw: 7.4
    readonly property int batteryMinutesLeft: charging ? -1
        : Math.round(batteryPercent / 100 * 8000 / 1000 / Math.max(powerDraw, 0.5) * 60)

    // armada-powerd
    readonly property var availableProfiles: ["eco", "balanced", "performance", "overclock"]
    readonly property var profileInfo: ({
        eco: { label: "Eco", governor: "conservative", cpuMax: 0.65, gpuMax: 0.80, fanCurve: "relaxed",
               summary: "Caps CPU at 65% and GPU at 80% for the longest battery life." },
        balanced: { label: "Balanced", governor: "conservative", cpuMax: 1.0, gpuMax: 1.0, fanCurve: "moderate",
                    summary: "Full clocks on demand with a medium underclock." },
        performance: { label: "Performance", governor: "performance", cpuMax: 1.0, gpuMax: 1.0, fanCurve: "aggressive",
                       summary: "Holds clocks high and cools hard. Best for demanding games." },
        overclock: { label: "Overclocked", governor: "performance", cpuMax: 1.0, gpuMax: 1.0, fanCurve: "aggressive",
                     summary: "Tuned for this chip: GPU up to 692 MHz, aggressive fan curve." }
    })
    property string profile: "balanced"
    readonly property var availableGovernors: ["conservative", "ondemand", "schedutil", "performance"]
    property string cpuGovernor: "conservative"
    property string gpuLevel: "auto"
    readonly property var gpuClockSteps: [220, 285, 350, 401, 492, 545, 599, 615, 680]
    readonly property int manualGpuClockMin: 220
    readonly property int manualGpuClockMax: 680
    property int manualGpuClock: 545

    readonly property var fanCurves: ({
        relaxed: { label: "Relaxed", points: [[0, 51], [65, 51], [76, 77], [82, 102], [88, 153], [94, 204], [98, 255]] },
        moderate: { label: "Moderate", points: [[0, 51], [55, 51], [72, 77], [78, 102], [84, 153], [90, 204], [96, 255]] },
        aggressive: { label: "Aggressive", points: [[0, 51], [45, 51], [66, 77], [74, 102], [80, 153], [85, 204], [90, 255]] }
    })
    property string fanCurve: "moderate"
    property string fanMode: "auto"
    property real fanPwm: 77
    property real fanRpm: 1900
    property real temperature: 58

    // Live telemetry
    property real cpuLoad: 34
    property real gpuLoad: 52
    property real cpuLittleMhz: 1200
    property real cpuBigMhz: 2100
    property real cpuPrimeMhz: 2600
    property real gpuMhz: 492
    property real cpuTemp: 58
    property real gpuTemp: 55
    property real batteryTemp: 33
    property real memUsedGb: 6.8
    readonly property real memTotalGb: 16
    property real fps: -1

    // Current game, from the session daemon on the device
    property string gameName: "Hades II"
    property int gameSeconds: 1325

    // armada-rgb
    readonly property bool ledSupported: true
    property bool ledEnabled: true
    property string ledColor: "1A9FFF"
    property int ledSaturation: 100
    property int ledBrightness: 40
    property int ledMaxBrightness: 50
    property bool ledLinkBrightness: false

    function setProfile(p) {
        if (availableProfiles.indexOf(p) < 0) return;
        profile = p;
        cpuGovernor = profileInfo[p].governor;
        fanCurve = profileInfo[p].fanCurve;
    }
    function setCpuGovernor(g) { cpuGovernor = g }
    function setGpuLevel(level) { gpuLevel = level }
    function setManualGpuClock(mhz) { manualGpuClock = mhz }
    function setFanCurve(name) { if (fanCurves[name]) fanCurve = name }
    function setBrightness(v) { brightness = v }
    function setBottomBrightness(v) { bottomBrightness = v }
    function setBrightnessSync(on) { brightnessSync = on }
    function setVolume(v) { volume = v }
    function setWifiEnabled(on) { wifiEnabled = on }
    function setBluetoothEnabled(on) { bluetoothEnabled = on }
    function setMicMuted(on) { micMuted = on }
    function setBottomShell(shell) { bottomShell = shell }
    function setButton(corner, action) {
        const next = Object.assign({}, buttonMapping);
        next[corner] = action;
        buttonMapping = next;
    }
    function resetButtons() {
        const next = {};
        for (const corner in buttonCorners)
            next[corner] = buttonCorners[corner].source;
        buttonMapping = next;
    }
    function setPref(key, value) { backend[key] = value }

    signal settingFailed(string what, string reason)

    property QtObject vela: QtObject {
        property bool installed: true
        property string watch: ""
        property string error: ""
        property var game: ({
            appid: "1145350", blocked: "", paused: false, running: true, restart: false,
            framegen: { on: true, mult: 2, target: 60, cap: 0, quality: "quality", ready: true, installed: true,
                        ultra: false, refresh: 120, state: "active", realFps: 40, shownFps: 60, steamLimit: 0 },
            upscale: { profile: "off", builtin: true, ready: true }
        })
        function setFramegen(appid, patch) {
            const next = Object.assign({}, game);
            next.framegen = Object.assign({}, game.framegen, patch);
            const f = next.framegen;
            f.shownFps = f.target || Math.min(120, f.realFps * (f.mult === "auto" ? 2 : f.mult));
            f.state = f.on ? "active" : "";
            game = next;
        }
        function setUpscale(appid, profile) {
            const next = Object.assign({}, game);
            next.upscale = Object.assign({}, game.upscale, { profile: profile });
            game = next;
        }
    }
    property QtObject recorder: QtObject {
        id: mockRecorder
        property bool ready: true
        property var state: ({ flashback: true, seconds: 30, fps: 30, quality: "medium", game: "Hades II", since: 0, saving: false, loading: false })
        property var clips: [30, 30, 94, 60].map((seconds, i) => ({ id: "clip_" + i, name: ["Hades II", "Hades II", "Rocket League", "Rocket League"][i], seconds: seconds, date: 0, thumb: "" }))
        property string error: ""
        property string opened: ""
        readonly property bool busy: state.saving
        signal saved()
        function set(patch) { state = Object.assign({}, state, patch) }
        function open(target) { opened = target }
        function record(on) { set({ since: on ? Date.now() : 0 }); if (!on) save() }
        function save() { set({ saving: true }); saveTimer.start() }
        property Timer saveTimer: Timer {
            interval: 800
            onTriggered: {
                mockRecorder.set({ saving: false });
                mockRecorder.clips = [{ id: "clip_new", name: "Hades II", seconds: mockRecorder.state.seconds, date: 0, thumb: "" }].concat(mockRecorder.clips);
                mockRecorder.saved();
            }
        }
    }
    readonly property bool settingsWritable: true
    property string gameAppid: "1145350"
    readonly property var options: ({
        fexProfiles: [{ id: "default", label: "Default" }, { id: "fast", label: "Fast" }, { id: "compatible", label: "Compatible" }],
        fexSwitches: [{ id: "TSOEnabled", label: "TSO" }, { id: "X87ReducedPrecision", label: "Reduced x87 precision" },
                      { id: "Multiblock", label: "Multiblock" }, { id: "VectorTSOEnabled", label: "Vector TSO" },
                      { id: "MemcpySetTSOEnabled", label: "memcpy/memset TSO" }, { id: "HalfBarrierTSOEnabled", label: "Half-barrier TSO" }],
        corePresets: ["all", "big", "prime", "little"],
        schedulers: [{ id: "eevdf", label: "EEVDF" }, { id: "cosmos", label: "COSMOS" }, { id: "lavd", label: "LAVD" }],
        hdrSupported: true,
        turnipDrivers: [{ id: "stable", label: "Stable" }, { id: "user:banners-2612", label: "Banners 2612" }],
        controllerTypes: [{ id: "deck-uhid", label: "Steam Deck" }, { id: "xbox-series", label: "Xbox Series" },
                          { id: "xb360", label: "Xbox 360" }, { id: "ds5", label: "DualSense" }],
        sleepModes: ["fake", "s2idle"],
        power: {
            cpuPolicies: [{ id: "0", label: "Little (CPU 0-2)", khz: [307200, 979200, 1459200, 1555200, 1785600, 2016000] },
                          { id: "3", label: "Big (CPU 3-6)", khz: [499200, 1209600, 1785600, 2054400, 2323200, 2803200] },
                          { id: "7", label: "Prime (CPU 7)", khz: [595200, 1497600, 1843200, 2092800, 2476800, 3187200] }],
            gpuMhz: [220, 295, 348, 401, 475, 550, 615, 680, 692, 719, 746, 794, 827, 860, 1000],
            gpuStockMhz: 680,
            governors: ["conservative", "ondemand", "schedutil", "performance", "powersave"],
            underclocks: {
                small: { cpu_max_policy0: 1785600, cpu_max_policy3: 2323200, cpu_max_policy7: 2476800 },
                medium: { cpu_max_policy0: 1555200, cpu_max_policy3: 2054400, cpu_max_policy7: 2092800 },
                large: { cpu_max_policy0: 1459200, cpu_max_policy3: 1785600, cpu_max_policy7: 1843200 }
            },
            maxPwm: 255
        }
    })
    property bool asleep: false
    property bool audioShown: true
    property var tweaks: ({
        global: { fexProfile: "default", thunks: { Vulkan: true, GL: true, drm: true }, nice: 0 },
        factory: { fexProfile: "default" },
        games: { "1145350": { name: "Hades II", fexProfile: "fast", cores: "big" } }
    })
    property var system: ({ ssh: false, mtp: false, swipe: true, gyroSupported: true, gyro: true,
                            gyroOrientation: "default", controllerType: "deck-uhid", desktopMode: "desktop",
                            sleepMode: "s2idle", ablVersion: "mock", bottomScreen: true,
                            rumbleSupported: true, rumble: 100 })
    property var powerLimits: ({
        eco: { governor: "powersave", underclock: "large", cpuMaxKhz: { "0": 1555200, "3": 1209600, "7": 1497600 }, gpuMaxMhz: 401, gpuMinMhz: 220 },
        balanced: { governor: "schedutil", underclock: "medium", cpuMaxKhz: { "0": 2016000, "3": 2054400, "7": 2496000 }, gpuMaxMhz: 599, gpuMinMhz: 220 },
        performance: { governor: "schedutil", underclock: "none", cpuMaxKhz: { "0": 2016000, "3": 2803200, "7": 3187200 }, gpuMaxMhz: 680, gpuMinMhz: 295 },
        overclock: { governor: "performance", underclock: "none", cpuMaxKhz: { "0": 2016000, "3": 2803200, "7": 3187200 }, gpuMaxMhz: 692, gpuMinMhz: 680 }
    })
    property int chargingFanPercent: 20

    function patchTweaks(scope, pairs) {
        const next = JSON.parse(JSON.stringify(tweaks));
        const target = scope === "global" ? next.global : (next.games[scope] = next.games[scope] || {});
        if (scope !== "global" && !target.name && scope === gameAppid) target.name = gameName;
        for (const [key, value] of pairs) {
            if (value === undefined) delete target[key];
            else target[key] = value;
        }
        tweaks = next;
    }
    function setTweak(scope, key, value) { patchTweaks(scope, [[key, value]]) }
    function clearTweak(scope, key) { patchTweaks(scope, [[key, undefined]]) }
    function forgetGame(appid) {
        const next = JSON.parse(JSON.stringify(tweaks));
        delete next.games[appid];
        tweaks = next;
    }
    function setSystem(key, value) {
        const next = JSON.parse(JSON.stringify(system));
        next[key] = value;
        system = next;
    }
    function restartGameMode() { console.log("mock: restart Game Mode") }
    function setProfileLimits(id, patch) {
        const next = JSON.parse(JSON.stringify(powerLimits));
        const p = next[id];
        if (patch.governor !== undefined) p.governor = patch.governor;
        if (patch.underclock !== undefined) p.underclock = patch.underclock;
        if (patch.cpuMaxKhz !== undefined) { p.underclock = "custom"; for (const k in patch.cpuMaxKhz) p.cpuMaxKhz[k] = patch.cpuMaxKhz[k]; }
        if (patch.gpuMaxMhz !== undefined) p.gpuMaxMhz = patch.gpuMaxMhz;
        if (patch.gpuMinMhz !== undefined) p.gpuMinMhz = patch.gpuMinMhz;
        powerLimits = next;
    }
    function setChargingFan(percent) { chargingFanPercent = percent }

    // A tuning run on a chip capped at 692 MHz that takes a few seconds; the fourth voltage step fails.
    property var overclock: ({
        offered: true, running: false, status: "passed", stockGpuMhz: 680, progress: 1, blocked: "", fallbackAt: 0, active: null,
        message: "GPU 692 MHz, 3 voltage steps lower, CPU boost on",
        gpu: [{ mhz: 692, result: "pass" }, { mhz: 719, result: "blocked" }, { mhz: 746, result: "untested" }, { mhz: 794, result: "untested" },
              { mhz: 827, result: "untested" }, { mhz: 860, result: "untested" }, { mhz: 1000, result: "untested" }],
        clockLimit: { mhz: 692, result: "blocked" },
        voltage: { available: true, mhz: 692, stockLevel: 224, steps: [{ level: 192, result: "pass" }, { level: 144, result: "pass" },
                   { level: 128, result: "pass" }, { level: 80, result: "fail" }, { level: 64, result: "untested" }] },
        cpuBoost: { available: true, result: "pass" }, gain: { gpu: 3.4, cpu: 4.8 },
        result: { gpuMaxMhz: 692, gpuLevel: 128, voltageSteps: 3, cpuBoost: true }
    })
    property int mockStep: 0
    property Timer mockTune: Timer {
        interval: 1500
        repeat: true
        onTriggered: {
            const next = JSON.parse(JSON.stringify(backend.overclock));
            const levels = next.voltage.steps, at = backend.mockStep++;
            next.progress = (at + 1) / 8;
            if (at === 0) {
                next.gpu[1].result = "blocked";
                next.clockLimit.result = "blocked";
                next.message = "Testing the GPU at 692 MHz";
                next.active = { kind: "gpu", mhz: 692 };
            } else if (at <= 4) {
                if (at === 1) { next.gpu[0].result = "pass"; next.voltage.available = true; }
                else levels[at - 2].result = "pass";
                next.message = "Testing 692 MHz, " + at + " voltage step" + (at > 1 ? "s" : "") + " lower";
                next.active = { kind: "voltage", mhz: 692, level: levels[at - 1].level };
            } else if (at === 5) {
                levels[3].result = "fail";
                next.message = "Measuring tuned speed";
                next.active = { kind: "confirm", mhz: 692, level: 128 };
            } else {
                next.running = false;
                next.status = "passed";
                next.progress = 1;
                next.active = null;
                next.message = "GPU 692 MHz, 3 voltage steps lower, CPU boost on";
                next.gain = { gpu: 3.4, cpu: 4.8 };
                next.result = { gpuMaxMhz: 692, gpuLevel: 128, voltageSteps: 3, cpuBoost: true };
                next.cpuBoost.result = "pass";
                stop();
            }
            backend.overclock = next;
        }
    }
    function clearedOverclock() {
        const next = JSON.parse(JSON.stringify(overclock));
        for (const step of next.gpu) step.result = "untested";
        for (const step of next.voltage.steps) step.result = "untested";
        next.voltage.available = false;
        next.clockLimit.result = "untested";
        next.cpuBoost.result = "untested";
        next.gain = null;
        next.active = null;
        return next;
    }
    function loadOverclock() {}
    function startOverclockTune() {
        const next = clearedOverclock();
        next.running = true;
        next.status = "running";
        next.progress = 0.05;
        next.message = "Checking for a clock limit at 692 MHz";
        next.active = { kind: "limit", mhz: 719 };
        overclock = next;
        mockStep = 0;
        mockTune.start();
    }
    function cancelOverclockTune() {
        mockTune.stop();
        const next = JSON.parse(JSON.stringify(overclock));
        next.running = false;
        next.status = "cancelled";
        next.message = "Cancelled. The Overclocked profile was not changed.";
        overclock = next;
    }
    function resetOverclockTune() {
        const next = clearedOverclock();
        next.status = "idle";
        next.message = "";
        next.result = null;
        overclock = next;
    }
    function dismissOverclockNotice() {
        const next = JSON.parse(JSON.stringify(overclock));
        next.fallbackAt = 0;
        overclock = next;
    }
    function setLed(config) {
        if (config.enabled !== undefined) ledEnabled = config.enabled;
        if (config.color !== undefined) ledColor = config.color;
        if (config.saturation !== undefined) ledSaturation = config.saturation;
        if (config.brightness !== undefined) ledBrightness = config.brightness;
        if (config.linkBrightness !== undefined) ledLinkBrightness = config.linkBrightness;
    }

    function fanPwmFor(temp) {
        const pts = fanCurves[fanCurve].points;
        if (temp <= pts[0][0]) return pts[0][1];
        for (let i = 1; i < pts.length; i++) {
            if (temp <= pts[i][0]) {
                const a = pts[i - 1], b = pts[i];
                return a[1] + (b[1] - a[1]) * (temp - a[0]) / (b[0] - a[0]);
            }
        }
        return pts[pts.length - 1][1];
    }

    function drift(value, target, rate, noise, lo, hi) {
        const next = value + (target - value) * rate + (Math.random() - 0.5) * noise;
        return Math.max(lo, Math.min(hi, next));
    }

    property Timer _tick: Timer {
        interval: backend.sampleInterval
        running: true
        repeat: true
        onTriggered: {
            const p = backend.profile;
            const busy = backend.gameName !== "" ? 1 : 0.35;
            const cpuCap = backend.profileInfo[p].cpuMax;
            const gpuCap = backend.gpuLevel === "manual"
                ? backend.manualGpuClock / backend.manualGpuClockMax
                : backend.profileInfo[p].gpuMax;
            const pinned = backend.cpuGovernor === "performance";

            backend.cpuLoad = backend.drift(backend.cpuLoad, 46 * busy, 0.15, 14, 2, 100);
            backend.gpuLoad = backend.drift(backend.gpuLoad, 74 * busy * (1.1 - gpuCap * 0.3), 0.18, 12, 1, 100);
            const cpuDemand = pinned ? 1 : Math.min(1, backend.cpuLoad / 70 + 0.25);
            backend.cpuLittleMhz = backend.drift(backend.cpuLittleMhz, 2016 * cpuCap * cpuDemand * 0.85, 0.3, 90, 300, 2016);
            backend.cpuBigMhz = backend.drift(backend.cpuBigMhz, 2803 * cpuCap * cpuDemand, 0.3, 120, 499, 2803);
            backend.cpuPrimeMhz = backend.drift(backend.cpuPrimeMhz, 3187 * cpuCap * cpuDemand, 0.3, 140, 595, 3187);
            backend.gpuMhz = backend.gpuLevel === "manual" ? backend.manualGpuClock
                : backend.drift(backend.gpuMhz, 680 * gpuCap * Math.min(1, backend.gpuLoad / 80 + 0.2), 0.3, 30, 220, 680);

            const watts = 2.2 + backend.cpuLoad / 100 * 4.5 * cpuCap + backend.gpuLoad / 100 * 6 * gpuCap
                + (pinned ? 1.6 : 0);
            backend.powerDraw = backend.drift(backend.powerDraw, watts, 0.25, 0.4, 1.5, 18);
            const coolBias = backend.fanPwm / 255 * 14;
            backend.cpuTemp = backend.drift(backend.cpuTemp, 38 + watts * 3.4 - coolBias, 0.06, 0.8, 30, 99);
            backend.gpuTemp = backend.drift(backend.gpuTemp, 36 + watts * 3.2 - coolBias, 0.06, 0.8, 30, 99);
            backend.batteryTemp = backend.drift(backend.batteryTemp, 28 + watts * 0.6, 0.02, 0.1, 24, 45);
            backend.temperature = Math.max(backend.cpuTemp, backend.gpuTemp);

            const pwmTarget = backend.fanPwmFor(backend.temperature);
            const step = pwmTarget > backend.fanPwm ? Math.min(36, pwmTarget - backend.fanPwm)
                                                    : Math.max(-6, pwmTarget - backend.fanPwm);
            backend.fanPwm = Math.max(0, Math.min(255, backend.fanPwm + step));
            backend.fanRpm = backend.drift(backend.fanRpm, backend.fanPwm * 24.5, 0.4, 30, 0, 6500);

            backend.memUsedGb = backend.drift(backend.memUsedGb, 5.5 + busy * 2.2, 0.05, 0.08, 2, 15.5);
            backend.fps = backend.gameName !== "" ? backend.drift(backend.fps < 0 ? 60 : backend.fps, 60 * Math.min(1, gpuCap + 0.1), 0.3, 3, 20, 61) : -1;
            if (!backend.charging)
                backend.batteryPercent = Math.max(1, backend.batteryPercent - watts / 3600 / 30);
            if (backend.gameName !== "")
                backend.gameSeconds += backend.sampleInterval / 1000;
            backend.sampled();
        }
    }
}
