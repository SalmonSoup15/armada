import QtQuick
import QtQuick.Shapes

// Scrolling line graph. Each push() slides the strip left by one step over
// the sample interval, so the graph moves continuously instead of jumping.
Item {
    id: root
    property real minValue: 0
    property real maxValue: 100
    property int capacity: 60
    property int interval: 500
    property color color: Theme.accent
    property bool fill: true
    property bool grid: true
    property var values: []
    readonly property real lineWidth: Theme.u(2)
    readonly property real dx: width / Math.max(1, capacity - 1)

    clip: true

    function push(v) {
        const next = values.slice();
        next.push(v);
        while (next.length > capacity + 1)
            next.shift();
        values = next;
        scroller.restart();
    }

    function yFor(v) {
        const span = Math.max(0.0001, maxValue - minValue);
        const t = Math.max(0, Math.min(1, (v - minValue) / span));
        return height - lineWidth / 2 - t * (height - lineWidth);
    }

    readonly property var linePoints: {
        const pts = [];
        const n = values.length;
        for (let i = 0; i < n; i++)
            pts.push(Qt.point(width - (n - 1 - i) * dx, yFor(values[i])));
        return pts;
    }
    readonly property var fillPoints: {
        if (linePoints.length < 2)
            return [];
        const pts = linePoints.slice();
        pts.push(Qt.point(linePoints[linePoints.length - 1].x, height));
        pts.push(Qt.point(linePoints[0].x, height));
        return pts;
    }

    Repeater {
        model: root.grid ? 3 : 0
        Rectangle {
            required property int index
            width: root.width
            height: 1
            y: Math.round(root.height * (index + 1) / 4)
            color: Theme.divider
        }
    }

    Item {
        id: strip
        width: root.width
        height: root.height

        NumberAnimation on x {
            id: scroller
            running: false
            from: root.dx
            to: 0
            duration: root.interval
        }

        Shape {
            anchors.fill: parent
            preferredRendererType: Shape.CurveRenderer

            ShapePath {
                strokeColor: "transparent"
                fillGradient: LinearGradient {
                    x1: 0; y1: 0
                    x2: 0; y2: root.height
                    GradientStop { position: 0; color: Qt.rgba(root.color.r, root.color.g, root.color.b, root.fill ? 0.32 : 0) }
                    GradientStop { position: 1; color: Qt.rgba(root.color.r, root.color.g, root.color.b, 0) }
                }
                PathPolyline { path: root.fillPoints }
            }
            ShapePath {
                strokeColor: root.color
                strokeWidth: root.lineWidth
                fillColor: "transparent"
                joinStyle: ShapePath.RoundJoin
                capStyle: ShapePath.RoundCap
                PathPolyline { path: root.linePoints }
            }
        }

        Rectangle {
            visible: root.linePoints.length > 0
            readonly property point last: root.linePoints.length ? root.linePoints[root.linePoints.length - 1] : Qt.point(0, 0)
            width: Theme.u(7)
            height: width
            radius: width / 2
            x: last.x - width / 2 - root.dx
            y: last.y - height / 2
            color: root.color
            Behavior on y { NumberAnimation { duration: root.interval; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
        }
    }
}
