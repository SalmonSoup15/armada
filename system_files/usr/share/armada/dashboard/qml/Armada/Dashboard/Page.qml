import QtQuick

// Pages left of the current one wait off the left edge and pages to the
// right wait off the right, so changing tabs slides in the direction of travel.
Item {
    id: page
    property int pageIndex: 0
    property int currentIndex: 0
    readonly property bool active: pageIndex === currentIndex
    readonly property int side: pageIndex < currentIndex ? -1 : pageIndex > currentIndex ? 1 : 0
    default property alias contents: column.data
    property alias spacing: column.spacing
    // A fixed column left of the scrolling content, as in Steam's settings.
    property alias rail: railColumn.data
    property real railWidth: 0
    property bool scrolls: true

    function scrollToTop() { flick.contentY = 0 }

    opacity: active ? 1 : 0
    visible: opacity > 0.01
    enabled: active
    transform: Translate {
        x: page.side * Theme.u(80)
        Behavior on x { NumberAnimation { duration: Theme.durPage; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
    }
    Behavior on opacity { NumberAnimation { duration: page.active ? Theme.durPage : Theme.durFast; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }

    onActiveChanged: if (active) flick.contentY = 0

    Column {
        id: railColumn
        width: page.railWidth
        visible: page.railWidth > 0
        spacing: Theme.u(4)
    }

    Flickable {
        id: flick
        anchors.fill: parent
        anchors.leftMargin: page.railWidth > 0 ? page.railWidth + Theme.u(12) : 0
        contentWidth: width
        contentHeight: column.implicitHeight + Theme.u(20)
        boundsBehavior: Flickable.DragOverBounds
        flickableDirection: Flickable.VerticalFlick
        interactive: page.scrolls
        clip: true

        Column {
            id: column
            width: flick.width
            spacing: Theme.u(10)
        }
    }
}
