import QtQuick

// Vela, a Decky plugin the user may install, for the game on show. Armada
// Control asks Vela itself for its state and to make changes, so Vela's panel
// and the dashboard stay in step.
QtObject {
    id: link
    required property QtObject backend

    property bool installed: false
    property string watch: ""
    property var game: null
    property string error: ""

    readonly property string stateFile: "/run/armada/vela-state.json"
    property int sending: 0
    property real awaited: 0
    property var antiCheat: ({})

    readonly property bool ready: installed && backend.sessionAvailable
    onReadyChanged: follow()
    onWatchChanged: { error = ""; follow() }

    function follow() {
        if (!backend.sessionAvailable)
            return;
        backend.session("vela", { watch: installed && watch ? watch : null }, "vela");
        load();
    }
    // An Epic game's anti-cheat is known to armada-epic-launch, not always to Vela.
    function epicAntiCheat(appid) {
        if (antiCheat[appid] === undefined)
            antiCheat[appid] = bridge.epicAntiCheat(appid);
        return antiCheat[appid];
    }
    function load() {
        // Until Vela has handled the last change, reports still show the old value.
        if (sending > 0)
            return;
        const state = bridge.readJson(stateFile);
        if (state.appid !== watch || (awaited && state.handled < awaited))
            return;
        if (awaited) {
            error = state.error && state.error.seq === awaited ? state.error.message : "";
            awaited = 0;
            patience.stop();
        }
        if (epicAntiCheat(watch))
            state.blocked = "anticheat";
        game = state;
    }
    function change(change) {
        error = "";
        sending++;
        patience.restart();
        backend.session("vela", { watch: watch || null, change: change }, "vela-change");
    }
    function sent(ok, result) {
        sending--;
        if (ok) {
            awaited = result.seq;
        } else {
            awaited = 0;
            error = String(result);
        }
        load();
    }

    function setFramegen(appid, patch) {
        const next = Object.assign({}, game);
        next.framegen = Object.assign({}, game.framegen, patch);
        game = next;
        change({ appid: appid, framegen: Object.assign({ on: next.framegen.on }, patch) });
    }
    function setUpscale(appid, profile) {
        const next = Object.assign({}, game);
        next.upscale = Object.assign({}, game.upscale, { profile: profile });
        game = next;
        change({ appid: appid, upscale: profile });
    }

    property Timer patience: Timer {
        interval: 15000
        onTriggered: {
            link.awaited = 0;
            link.error = "Vela did not answer. Open it in the Quick Access Menu.";
            link.load();
        }
    }
}
