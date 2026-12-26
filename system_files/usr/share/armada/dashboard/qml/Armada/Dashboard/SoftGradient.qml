import QtQuick

// A two-color fill without visible bands. SoftGradient.frag.qsb is built from
// SoftGradient.frag; tools/dashboard/README.md has the command.
Item {
    id: root
    property real radius: 0
    property color from: "transparent"
    property color to: "transparent"
    property real stop: 1
    property bool horizontal: false

    ShaderEffect {
        anchors.fill: parent
        visible: GraphicsInfo.api !== GraphicsInfo.Software
        readonly property real radius: root.radius
        readonly property real stop: root.stop
        readonly property real horizontal: root.horizontal ? 1 : 0
        readonly property size size: Qt.size(width, height)
        readonly property color from: root.from
        readonly property color to: root.to
        fragmentShader: "SoftGradient.frag.qsb"
    }

    // The software renderer has no shaders.
    Rectangle {
        anchors.fill: parent
        visible: GraphicsInfo.api === GraphicsInfo.Software
        radius: root.radius
        gradient: Gradient {
            orientation: root.horizontal ? Gradient.Horizontal : Gradient.Vertical
            GradientStop { position: 0; color: root.from }
            GradientStop { position: root.stop; color: root.to }
        }
    }
}
