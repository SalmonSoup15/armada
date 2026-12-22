pragma Singleton
import QtQuick

QtObject {
    // Device pixels per Steam Deck UI pixel: the Thor bottom panel is about
    // 16.5 px/mm against the Deck's 8.6 px/mm.
    property real scale: 1.9
    function u(v) { return Math.round(v * scale) }

    // Steam client UI colors, from its stylesheets.
    readonly property color bg: "#0e141b"
    readonly property color card: "#23262e"
    readonly property color cardRaised: "#3d4450"
    readonly property color well: "#0e141b"
    readonly property color divider: "#1affffff"
    readonly property color track: "#26ffffff"
    readonly property color accent: "#1a9fff"
    readonly property color accentBright: "#5cbcff"
    readonly property color accentDeep: "#0b5fa8"
    readonly property color text: "#ffffff"
    readonly property color textBody: "#dcdedf"
    readonly property color text2: "#b8bcbf"
    readonly property color text3: "#8b929a"
    readonly property color good: "#59bf40"
    readonly property color warn: "#ffc82c"
    readonly property color hot: "#d94126"

    readonly property real radius: u(2)
    readonly property real radiusLarge: u(4)

    // Steam client UI timings: pages on ease, rows and lists on easeRow, toggle knobs on easeKnob.
    readonly property var ease: [0.16, 0.86, 0.43, 0.99, 1, 1]
    readonly property var easeRow: [0.17, 0.45, 0.14, 0.83, 1, 1]
    readonly property var easeKnob: [0.1, 0.12, 0.53, 1.72, 1, 1]
    readonly property int durFast: 100
    readonly property int durRow: 320
    readonly property int durBase: 200
    readonly property int durPage: 300

    readonly property string fontFamily: {
        const have = Qt.fontFamilies();
        const wanted = ["Motiva Sans", "Noto Sans", "Inter", "Ubuntu", "DejaVu Sans"];
        for (const f of wanted)
            if (have.indexOf(f) >= 0)
                return f;
        return "";
    }

    // Least to most performance; any other governor goes last.
    readonly property var governorOrder: ["powersave", "conservative", "schedutil", "ondemand", "performance"]
    function sortGovernors(list) {
        const rank = g => governorOrder.indexOf(g) < 0 ? governorOrder.length : governorOrder.indexOf(g);
        return Array.from(list).sort((a, b) => rank(a) - rank(b));
    }

    function capital(s) { return s ? s.charAt(0).toUpperCase() + s.slice(1) : "" }

    property bool fahrenheit: false
    property bool clock24: false
    function temp(c) { return Math.round(fahrenheit ? c * 9 / 5 + 32 : c) + "\u00B0" }
    function tempUnit(c) { return temp(c) + (fahrenheit ? "F" : "C") }
    function clock(date) { return Qt.formatTime(date, clock24 ? "HH:mm" : "h:mm AP") }

    function tempColor(c) {
        if (c >= 85) return hot;
        if (c >= 70) return warn;
        return good;
    }
}
