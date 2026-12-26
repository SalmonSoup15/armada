import QtQuick

// Keys carry Linux key codes for a US layout and go down and up with the finger,
// so holding one repeats and games see real key presses.
Item {
    id: board
    // Without a backend the keyboard reports text through typed() instead.
    required property var backend
    signal closeRequested()
    signal typed(string text)

    property bool symbols: false
    // Shift, Ctrl and Alt: 0 off, 1 for the next key, 2 locked.
    property var latched: ({})
    property var touches: ({})
    property var pressed: ({})
    property double shiftTappedAt: 0
    readonly property bool shifted: latched[shiftCode] > 0
    readonly property int shiftCode: 42

    readonly property real gap: Theme.u(5)
    readonly property real unit: width / 10
    readonly property real rowHeight: height / rows.length

    function letters(text, codes) {
        return text.split("").map((c, i) => ({ t: c, s: c.toUpperCase(), c: codes + i }));
    }
    readonly property var numbers: "1234567890".split("").map((c, i) => ({ t: c, s: "!@#$%^&*()"[i], c: 2 + i }))
    readonly property var tools: !backend ? [
        { t: "Esc", c: 1, w: 2, small: true }, { t: "Tab", c: 15, w: 2, small: true },
        { icon: "left", c: 105, w: 2, small: true }, { icon: "right", c: 106, w: 2, small: true },
        { t: "Del", c: 111, w: 2, small: true }
    ] : [
        { t: "Esc", c: 1, small: true }, { t: "Tab", c: 15, small: true },
        { t: "Ctrl", c: 29, hold: true, small: true }, { t: "Alt", c: 56, hold: true, small: true },
        { icon: "left", c: 105, small: true }, { icon: "up", c: 103, small: true },
        { icon: "down", c: 108, small: true }, { icon: "right", c: 106, small: true },
        { t: "Del", c: 111, small: true }, { icon: "hide", role: "close", small: true }
    ]
    readonly property var backspace: ({ icon: "backspace", c: 14, w: 1.5, small: true })
    function bottomRow(toggle) {
        return [{ t: toggle, role: "symbols", w: 1.5, small: true }, { t: ",", s: "<", c: 51 },
                { t: "", c: 57, w: 5 }, { t: ".", s: ">", c: 52 }, { icon: "enter", c: 28, role: "enter", w: 1.5, accent: true }];
    }
    readonly property var letterRows: [
        tools, numbers,
        letters("qwertyuiop", 16),
        letters("asdfghjkl", 30),
        [{ icon: "shift", c: shiftCode, hold: true, w: 1.5, small: true }].concat(letters("zxcvbnm", 44), [backspace]),
        bottomRow("?123")
    ]
    readonly property var symbolRows: [
        tools, numbers,
        [["-", 12], ["_", 12, 1], ["=", 13], ["+", 13, 1], ["[", 26], ["]", 27], ["{", 26, 1], ["}", 27, 1], ["\\", 43], ["|", 43, 1]]
            .map(symbol),
        [["!", 2, 1], ["@", 3, 1], ["#", 4, 1], ["$", 5, 1], ["%", 6, 1], ["^", 7, 1], ["&", 8, 1], ["*", 9, 1], ["(", 10, 1], [")", 11, 1]]
            .map(symbol),
        [["`", 41], ["~", 41, 1], [";", 39], [":", 39, 1], ["'", 40], ["\"", 40, 1], ["<", 51, 1], [">", 52, 1], ["/", 53], ["?", 53, 1]]
            .map(k => Object.assign(symbol(k), { w: 0.85 })).concat([backspace]),
        bottomRow("ABC")
    ]
    readonly property var rows: symbols ? symbolRows : letterRows

    function symbol(k) { return { t: k[0], c: k[1], shift: k[2] === 1 } }
    function keyWidth(key) { return (key.w || 1) * unit }
    function rowWidth(row) { return row.reduce((sum, key) => sum + keyWidth(key), 0) }

    // The key under a point; gaps and row ends belong to the nearest key.
    function keyAt(x, y) {
        const r = Math.max(0, Math.min(rows.length - 1, Math.floor(y / rowHeight)));
        const row = rows[r];
        let left = (width - rowWidth(row)) / 2;
        for (let i = 0; i < row.length; i++) {
            left += keyWidth(row[i]);
            if (x < left || i === row.length - 1)
                return { key: row[i], id: r + "," + i };
        }
    }

    function setLatch(code, value) {
        const next = Object.assign({}, latched);
        next[code] = value;
        latched = next;
    }

    // Locked shift acts as caps lock where it types text: digits stay digits.
    function shiftedLabel(key) {
        return shifted && key.s !== undefined && (backend || latched[shiftCode] !== 2 || /[a-z]/.test(key.t));
    }
    function lockShift() { setLatch(shiftCode, 2) }
    function sendKey(code, down) { if (backend) backend.sendKey(code, down) }

    function touchDown(id, x, y) {
        const hit = keyAt(x, y);
        const key = hit.key;
        const touch = { key: key, id: hit.id, used: false, sent: false };
        touches[id] = touch;
        const shown = Object.assign({}, pressed);
        shown[hit.id] = true;
        pressed = shown;

        if (key.hold) {
            touch.was = latched[key.c] || 0;
            setLatch(key.c, Math.max(1, touch.was));
            if (touch.was === 0)
                sendKey(key.c, true);
            return;
        }
        if (key.role === "symbols" || key.role === "close")
            return;
        const modifiers = [shiftCode, 29, 56].filter(c => latched[c] > 0);
        if (key.role === "enter" && backend && backend.steamKeyboard && !modifiers.length) {
            // Steam's fields submit, and games end text entry, from its own Enter.
            backend.steamKeyboardCommand("enter");
            return;
        }
        const extraShift = key.shift && !shifted;
        if (!backend) {
            typed(key.c === 57 ? " " : key.t === undefined ? key.icon : shiftedLabel(key) ? key.s : key.t);
            useModifiers();
            return;
        }
        if (extraShift)
            sendKey(shiftCode, true);
        sendKey(key.c, true);
        touch.sent = true;
        if (extraShift)
            sendKey(shiftCode, false);
        useModifiers();
    }

    // One-time modifiers end with the key they changed, unless still held down.
    function useModifiers() {
        for (const code of [shiftCode, 29, 56]) {
            const holding = Object.values(touches).filter(t => t.key.hold && t.key.c === code);
            for (const t of holding)
                t.used = true;
            if (latched[code] === 1 && !holding.length) {
                setLatch(code, 0);
                sendKey(code, false);
            }
        }
    }

    function touchUp(id) {
        const touch = touches[id];
        if (!touch)
            return;
        delete touches[id];
        const shown = Object.assign({}, pressed);
        delete shown[touch.id];
        pressed = shown;

        const key = touch.key;
        if (key.role === "symbols") {
            symbols = !symbols;
        } else if (key.role === "close") {
            closeRequested();
        } else if (key.hold) {
            const now = Date.now();
            const twice = key.c === shiftCode && touch.was === 1 && now - shiftTappedAt < 400;
            const next = touch.used ? 0 : touch.was === 0 ? 1 : twice ? 2 : 0;
            if (key.c === shiftCode)
                shiftTappedAt = now;
            setLatch(key.c, next);
            if (next === 0)
                sendKey(key.c, false);
        } else if (touch.sent) {
            sendKey(key.c, false);
        }
    }

    // The caller releases the keys themselves.
    function reset() {
        touches = {};
        pressed = {};
        latched = {};
        symbols = false;
    }

    Rectangle {
        anchors.fill: parent
        radius: Theme.radius
        color: Theme.card
    }

    Column {
        Repeater {
            model: board.rows.length
            Row {
                id: rowItem
                required property int index
                readonly property var keys: board.rows[index]
                x: (board.width - board.rowWidth(keys)) / 2

                Repeater {
                    model: rowItem.keys
                    Item {
                        id: cell
                        required property int index
                        required property var modelData
                        readonly property bool down: board.pressed[rowItem.index + "," + index] === true
                        readonly property int latch: modelData.hold ? board.latched[modelData.c] || 0 : 0
                        readonly property bool shows: board.shiftedLabel(modelData)
                        readonly property color ink: down ? Theme.bg : latch === 1 ? Theme.accent : Theme.text
                        objectName: "key-" + (modelData.t !== undefined ? modelData.t || "Space" : modelData.icon)
                        width: board.keyWidth(modelData)
                        height: board.rowHeight

                        Rectangle {
                            id: cap
                            anchors.fill: parent
                            anchors.margins: board.gap / 2
                            radius: Theme.radius
                            scale: cell.down ? 0.94 : 1
                            color: cell.down ? "#ffffff"
                                : cell.latch === 2 ? Theme.accent
                                : cell.modelData.small || cell.modelData.accent ? "#000000" : Theme.bg
                            Behavior on scale { NumberAnimation { duration: Theme.durFast; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
                            Behavior on color { ColorAnimation { duration: cell.down ? 0 : Theme.durBase } }

                            Label {
                                visible: cell.modelData.t !== undefined
                                anchors.centerIn: parent
                                text: cell.shows ? cell.modelData.s : cell.modelData.t || ""
                                size: cell.modelData.small ? 14 : 21
                                color: cell.ink
                            }
                            Icon {
                                visible: cell.modelData.icon !== undefined
                                anchors.centerIn: parent
                                name: cell.modelData.icon || ""
                                width: Theme.u(22)
                                height: width
                                color: cell.ink
                            }
                        }
                    }
                }
            }
        }
    }

    MultiPointTouchArea {
        anchors.fill: parent
        maximumTouchPoints: 10
        onPressed: points => { for (const p of points) board.touchDown(p.pointId, p.x, p.y) }
        onReleased: points => { for (const p of points) board.touchUp(p.pointId) }
        onCanceled: points => { for (const p of points) board.touchUp(p.pointId) }
    }
}
