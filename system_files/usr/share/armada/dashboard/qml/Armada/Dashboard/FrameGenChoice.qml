import QtQuick

// Off, a multiplier, or a frame rate to reach. Vela's target replaces its multiplier.
SegmentedControl {
    id: choice
    required property QtObject vela
    required property string appid
    readonly property var game: vela.game && vela.game.appid === appid ? vela.game : null
    readonly property var framegen: game && game.framegen ? game.framegen : null
    // Shown in place of the choice when it cannot be made, else empty.
    readonly property string status: {
        if (!game) return "Checking";
        if (game.blocked) return "Unavailable";
        if (game.paused) return "Paused in Vela";
        if (!framegen || framegen.on || framegen.ready) return "";
        return framegen.installed ? "Unavailable" : "Not installed";
    }
    readonly property var mults: ["auto", 2, 3, 4]

    visible: status === ""
    model: ["Off", "Auto", "2x", "3x", "4x", "Target"]
    currentIndex: !framegen || !framegen.on ? 0 : framegen.target > 0 ? 5 : 1 + Math.max(0, mults.indexOf(framegen.mult))
    onActivated: i => {
        if (i === 0) vela.setFramegen(appid, { on: false });
        else if (i === 5) vela.setFramegen(appid, { on: true, target: 60, cap: 0 });
        else vela.setFramegen(appid, { on: true, mult: mults[i - 1], target: 0 });
    }
}
