import QtQuick
import QtQuick.Shapes

// A tapered streak behind one finger: it shortens as the finger slows and fades on release.
Item {
    id: trail
    required property TouchPoint touch
    readonly property int life: 280
    readonly property real thickness: Theme.u(11)

    property var points: []
    property var outline: []
    property point head: Qt.point(0, 0)
    property point tail: Qt.point(0, 0)

    opacity: touch.pressed ? 1 : 0
    Behavior on opacity { NumberAnimation { duration: trail.touch.pressed ? Theme.durFast : Theme.durPage; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }

    Connections {
        target: trail.touch
        function onPressedChanged() {
            if (trail.touch.pressed) {
                trail.points = [];
                trail.step();
            }
        }
    }

    FrameAnimation {
        running: trail.visible && (trail.touch.pressed || trail.opacity > 0)
        onTriggered: trail.step()
    }

    function step() {
        const now = Date.now();
        const kept = points.filter(p => now - p.t < life);
        if (touch.pressed) {
            const last = kept[kept.length - 1];
            if (!last || Math.hypot(touch.x - last.x, touch.y - last.y) >= 2)
                kept.push({ x: touch.x, y: touch.y, t: now });
            head = Qt.point(touch.x, touch.y);
        }
        points = kept;
        outline = kept.length > 2 ? shape(kept, now) : [];
    }

    // Touches arrive far apart in a fast swipe; a Catmull-Rom spline rounds the gaps.
    function curve(q) {
        const out = [];
        for (let i = 0; i < q.length - 1; i++) {
            const a = q[Math.max(0, i - 1)], b = q[i], c = q[i + 1], d = q[Math.min(q.length - 1, i + 2)];
            const at = (k, t) => (2 * b[k] + (c[k] - a[k]) * t + (2 * a[k] - 5 * b[k] + 4 * c[k] - d[k]) * t * t
                                  + (3 * b[k] - a[k] - 3 * c[k] + d[k]) * t * t * t) / 2;
            for (let t = 0; t < 1; t += 0.25)
                out.push({ x: at("x", t), y: at("y", t) });
        }
        out.push(q[q.length - 1]);
        return out;
    }

    // Both edges of the streak, as wide as each point is recent.
    function shape(from, now) {
        const soft = from.map((q, i) => {
            const a = from[Math.max(0, i - 1)], b = from[Math.min(from.length - 1, i + 1)];
            return { x: (a.x + 2 * q.x + b.x) / 4, y: (a.y + 2 * q.y + b.y) / 4 };
        });
        soft[soft.length - 1] = head;
        const p = curve(soft);
        tail = Qt.point(p[0].x, p[0].y);
        const one = [], other = [];
        for (let i = 0; i < p.length; i++) {
            const a = p[Math.max(0, i - 1)], b = p[Math.min(p.length - 1, i + 1)];
            const length = Math.hypot(b.x - a.x, b.y - a.y) || 1;
            const half = thickness / 2 * i / (p.length - 1);
            const nx = -(b.y - a.y) / length * half, ny = (b.x - a.x) / length * half;
            one.push(Qt.point(p[i].x + nx, p[i].y + ny));
            other.unshift(Qt.point(p[i].x - nx, p[i].y - ny));
        }
        return one.concat(other, [one[0]]);
    }

    Shape {
        anchors.fill: parent
        visible: trail.outline.length > 0
        preferredRendererType: Shape.CurveRenderer
        ShapePath {
            strokeColor: "transparent"
            fillRule: ShapePath.WindingFill
            fillGradient: LinearGradient {
                x1: trail.tail.x; y1: trail.tail.y
                x2: trail.head.x; y2: trail.head.y
                GradientStop { position: 0; color: "#001a9fff" }
                GradientStop { position: 1; color: "#b31a9fff" }
            }
            PathPolyline { path: trail.outline }
        }
    }

    Shape {
        id: glow
        width: Theme.u(64)
        height: width
        x: trail.head.x - width / 2
        y: trail.head.y - height / 2
        preferredRendererType: Shape.CurveRenderer
        ShapePath {
            strokeColor: "transparent"
            fillGradient: RadialGradient {
                centerX: glow.width / 2; centerY: centerX
                focalX: centerX; focalY: centerX
                centerRadius: glow.width / 2
                GradientStop { position: 0; color: "#591a9fff" }
                GradientStop { position: 0.5; color: "#1a1a9fff" }
                GradientStop { position: 1; color: "#001a9fff" }
            }
            PathAngleArc { centerX: glow.width / 2; centerY: centerX; radiusX: centerX; radiusY: centerX; sweepAngle: 360 }
        }
    }
    Rectangle {
        width: trail.thickness
        height: width
        radius: width / 2
        x: trail.head.x - width / 2
        y: trail.head.y - height / 2
        color: Theme.accentBright
    }
}
