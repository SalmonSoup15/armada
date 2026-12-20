pragma Singleton
import QtQuick

QtObject {
    // Device pixels per Steam Deck UI pixel: the Thor bottom panel is about
    // 16.5 px/mm against the Deck's 8.6 px/mm.
    property real scale: 1.9
    function u(v) { return Math.round(v * scale) }

    readonly property color bg: "#0b0e13"
    readonly property color bgTop: "#131922"
    readonly property color rail: "#0e1218"
    readonly property color card: "#1b2028"
    readonly property color cardRaised: "#252b35"
    readonly property color well: "#10141a"
    readonly property color divider: "#14ffffff"
    readonly property color track: "#3a404b"
    readonly property color accent: "#1a9fff"
    readonly property color accentBright: "#5cbcff"
    readonly property color accentDeep: "#0b5fa8"
    readonly property color text: "#ffffff"
    readonly property color text2: "#c3c8ce"
    readonly property color text3: "#8b929a"
    readonly property color good: "#59bf40"
    readonly property color warn: "#e7a33e"
    readonly property color hot: "#e2443a"

    readonly property real radius: u(6)
    readonly property real radiusLarge: u(10)

    // Steam client UI timings: opacity .1s/.3s and transform .3s on this curve.
    readonly property var ease: [0.16, 0.86, 0.43, 0.99, 1, 1]
    readonly property int durFast: 100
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
