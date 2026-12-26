import QtQuick
import QtQuick.Shapes

// Fan curve as temperature (x) against PWM duty (y). Switching curves morphs
// the line between them; the dot is the fan's live operating point.
Item {
    id: root
    property var points: []
    property real temperature: 50
    property real pwm: 51
    readonly property real tMin: 30
    readonly property real tMax: 100

    property var fromPoints: []
    property var toPoints: []
    property real morph: 1
    property bool ready: false

    onPointsChanged: {
        if (!ready || fromPoints.length !== points.length) {
            fromPoints = points;
            toPoints = points;
            ready = true;
            return;
        }
        fromPoints = displayed;
        toPoints = points;
        morphAnim.restart();
    }

    NumberAnimation {
        id: morphAnim
        target: root
        property: "morph"
        from: 0
        to: 1
        duration: 520
        easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease
    }

    readonly property var displayed: {
        const out = [];
        for (let i = 0; i < toPoints.length; i++) {
            const a = fromPoints[i] || toPoints[i];
            const b = toPoints[i];
            out.push([a[0] + (b[0] - a[0]) * morph, a[1] + (b[1] - a[1]) * morph]);
        }
        return out;
    }

    readonly property real plotX: Theme.u(34)
    readonly property real plotW: width - plotX - Theme.u(6)
    readonly property real plotH: height - Theme.u(22)

    function px(t) { return plotX + (Math.max(tMin, Math.min(tMax, t)) - tMin) / (tMax - tMin) * plotW }
    function py(p) { return plotH - p / 255 * plotH }

    readonly property var linePoints: {
        const pts = [Qt.point(px(tMin), py(pwmAt(tMin)))];
        for (const p of displayed)
            if (p[0] > tMin)
                pts.push(Qt.point(px(p[0]), py(p[1])));
        pts.push(Qt.point(px(tMax), py(pwmAt(tMax))));
        return pts;
    }

    function pwmAt(t) {
        const pts = displayed;
        if (!pts.length) return 0;
        if (t <= pts[0][0]) return pts[0][1];
        for (let i = 1; i < pts.length; i++) {
            if (t <= pts[i][0]) {
                const a = pts[i - 1], b = pts[i];
                return a[1] + (b[1] - a[1]) * (t - a[0]) / (b[0] - a[0]);
            }
        }
        return pts[pts.length - 1][1];
    }

    Repeater {
        model: [0, 25, 50, 75, 100]
        Item {
            required property var modelData
            width: root.width
            y: root.py(modelData / 100 * 255)
            Rectangle { x: root.plotX; width: root.plotW; height: 1; color: Theme.divider }
            Label {
                width: root.plotX - Theme.u(6)
                y: -height / 2
                horizontalAlignment: Text.AlignRight
                text: parent.modelData + "%"
                size: 10
                color: Theme.text3
            }
        }
    }
    Repeater {
        model: [30, 50, 70, 90]
        Label {
            required property var modelData
            x: root.px(modelData) - width / 2
            y: root.plotH + Theme.u(6)
            text: Theme.tempUnit(modelData)
            size: 10
            color: Theme.text3
        }
    }

    Shape {
        anchors.fill: parent
        preferredRendererType: Shape.CurveRenderer

        ShapePath {
            strokeColor: "transparent"
            fillGradient: LinearGradient {
                x1: 0; y1: 0
                x2: 0; y2: root.plotH
                GradientStop { position: 0; color: "#661a9fff" }
                GradientStop { position: 1; color: "#001a9fff" }
            }
            PathPolyline {
                path: root.linePoints.concat([Qt.point(root.px(root.tMax), root.plotH), Qt.point(root.px(root.tMin), root.plotH)])
            }
        }
        ShapePath {
            strokeColor: Theme.accent
            strokeWidth: Theme.u(2.5)
            fillColor: "transparent"
            joinStyle: ShapePath.RoundJoin
            capStyle: ShapePath.RoundCap
            PathPolyline { path: root.linePoints }
        }
    }

    Item {
        id: tempLine
        x: root.px(root.temperature)
        height: root.plotH
        Behavior on x { NumberAnimation { duration: 480; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }

        Shape {
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
                strokeColor: Theme.text3
                strokeWidth: Theme.u(1.5)
                strokeStyle: ShapePath.DashLine
                dashPattern: [2, 3]
                capStyle: ShapePath.FlatCap
                fillColor: "transparent"
                startX: 0
                startY: 0
                PathLine { x: 0; y: tempLine.height }
            }
        }
        Rectangle {
            anchors.horizontalCenter: parent.left
            y: -Theme.u(2)
            width: tempText.implicitWidth + Theme.u(8)
            height: tempText.implicitHeight
            radius: Theme.u(3)
            color: Theme.card
            Label {
                id: tempText
                anchors.centerIn: parent
                text: Theme.tempUnit(root.temperature)
                size: 10
                strong: true
                color: Theme.text2
            }
        }
    }
}
