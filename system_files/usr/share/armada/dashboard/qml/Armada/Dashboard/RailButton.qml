import QtQuick

Rectangle {
    id: button
    property string text
    property string icon
    property bool selected: false
    signal tapped()

    width: parent ? parent.width : Theme.u(130)
    height: Theme.u(46)
    radius: Theme.radius
    color: selected ? Theme.cardRaised : tap.pressed ? Theme.card : "transparent"
    Behavior on color { ColorAnimation { duration: Theme.durBase; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }

    Rectangle {
        width: Theme.u(3)
        height: button.selected ? parent.height * 0.5 : 0
        radius: width / 2
        anchors.left: parent.left
        anchors.verticalCenter: parent.verticalCenter
        color: Theme.accent
        Behavior on height { NumberAnimation { duration: Theme.durPage; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
    }
    Icon {
        id: glyph
        name: button.icon
        width: Theme.u(20)
        height: width
        x: Theme.u(12)
        anchors.verticalCenter: parent.verticalCenter
        color: button.selected ? Theme.text : Theme.text2
    }
    Label {
        anchors.left: glyph.right
        anchors.leftMargin: Theme.u(10)
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        text: button.text
        size: 14
        strong: button.selected
        color: button.selected ? Theme.text : Theme.text2
    }
    TapHandler {
        id: tap
        onTapped: button.tapped()
    }
}
