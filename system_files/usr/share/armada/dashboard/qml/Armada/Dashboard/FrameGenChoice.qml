import QtQuick

// Off, a multiplier, or a frame rate to reach. Vela's target replaces its multiplier.
SegmentedControl {
    id: choice
    required property QtObject vela
    required property string appid
    readonly property var framegen: vela.game ? vela.game.framegen : null
    readonly property var mults: ["auto", 2, 3, 4]

    model: ["Off", "Auto", "2x", "3x", "4x", "Target"]
    currentIndex: !framegen || !framegen.on ? 0 : framegen.target > 0 ? 5 : 1 + Math.max(0, mults.indexOf(framegen.mult))
    onActivated: i => {
        if (i === 0) vela.setFramegen(appid, { on: false });
        else if (i === 5) vela.setFramegen(appid, { on: true, target: 60, cap: 0 });
        else vela.setFramegen(appid, { on: true, mult: mults[i - 1], target: 0 });
    }
}
