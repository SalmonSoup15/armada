import QtQuick

// Steam's Game Recording. Armada Control reads and drives it inside Steam, so
// Steam's settings, its Media page and the dashboard stay in step.
QtObject {
    id: link
    required property QtObject backend

    property bool available: false
    property var state: ({ flashback: false, seconds: 30, fps: 30, quality: "medium", game: "", since: 0, saving: false, saved: 0, loading: false })
    property var clips: []
    property string error: ""
    // Saved from here, with a screen button or by stopping a recording.
    signal saved()

    readonly property string stateFile: "/run/armada/recording-state.json"
    readonly property bool ready: available && backend.sessionAvailable
    readonly property bool busy: state.saving === true || sending > 0
    property int sending: 0
    property real awaited: 0
    property string clipsText: ""
    property bool loaded: false

    function load() {
        const next = bridge.readJson(stateFile);
        available = next.available === true;
        // Until Steam has handled the last change, reports still show the old value.
        if (!available || sending > 0 || next.handled < awaited)
            return;
        if (awaited) {
            awaited = 0;
            patience.stop();
        }
        error = next.error || "";
        const news = loaded && next.saved > state.saved;
        loaded = true;
        // Thumbnails are redrawn only when the clips change.
        const text = JSON.stringify(next.clips || []);
        if (text !== clipsText) {
            clipsText = text;
            clips = next.clips || [];
        }
        delete next.clips;
        state = next;
        if (news)
            saved();
    }
    function ask(change) {
        error = "";
        sending++;
        patience.restart();
        backend.session("recording", change, "recording");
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

    function save() { ask({ save: true }) }
    function record(on) { ask({ record: on }) }
    function open(target) { ask({ open: target }) }
    function set(patch) {
        state = Object.assign({}, state, patch);
        ask({ set: patch });
    }

    property Timer patience: Timer {
        interval: 15000
        onTriggered: {
            link.awaited = 0;
            link.error = "Steam did not answer";
            link.load();
        }
    }
}
