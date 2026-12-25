import QtQuick
import QtQuick.Window

Window {
    id: win
    width: 1240
    height: 1080
    visible: true
    color: Theme.bg
    title: "Armada Dashboard"
    visibility: fullscreen ? Window.FullScreen : Window.AutomaticVisibility
    flags: fullscreen ? Qt.FramelessWindowHint : Qt.Window

    required property QtObject backend
    property bool fullscreen: false
    property bool blanked: false
    property int currentIndex: backend.startPage

    // Sizes are designed for 1240x1080; scale to whatever the panel reports.
    onWidthChanged: Theme.scale = 1.9 * Math.min(width / 1240, height / 1080)
    onHeightChanged: Theme.scale = 1.9 * Math.min(width / 1240, height / 1080)
    Binding { target: Theme; property: "fahrenheit"; value: win.backend.fahrenheit }
    Binding { target: Theme; property: "clock24"; value: win.backend.clock24 }
    Binding { target: win.backend; property: "asleep"; value: win.blanked }
    Binding { target: win.backend; property: "audioShown"; value: win.currentIndex === 0 }
    // Vela is asked only about a game whose controls are on show.
    Binding {
        target: win.backend.vela
        property: "watch"
        value: win.blanked ? "" : win.currentIndex <= 1 ? win.backend.gameAppid
             : win.currentIndex === win.settingsTab ? settingsPage.gameShown : ""
    }

    Timer {
        id: idle
        interval: Math.max(1, win.backend.dimSeconds) * 1000
        running: win.backend.dimSeconds > 0 && !win.blanked
        onTriggered: win.blanked = true
    }

    readonly property var tabs: [
        { title: "Quick Settings", short: "Quick", icon: "bolt" },
        { title: "Performance", short: "Power", icon: "gauge" },
        { title: "Lighting", short: "LEDs", icon: "bulb" },
        { title: "Performance Monitor", short: "Monitor", icon: "chart" },
        { title: "Recording", short: "Record", icon: "record" },
        { title: "Keyboard and Trackpad", short: "Keys", icon: "keyboard" },
        { title: "Settings", short: "", icon: "gear" }
    ]

    // The keyboard tab opens while Steam wants a keyboard, then gives way to
    // whatever was showing. Leaving it early hands that field back to Steam.
    readonly property int keyboardTab: 5
    readonly property int settingsTab: 6
    property int returnIndex: backend.startPage === keyboardTab ? 0 : backend.startPage
    property bool declined: false
    property var before: null
    readonly property bool keyboardClaimed: backend.autoKeyboard && backend.inputAvailable && !declined
    onKeyboardClaimedChanged: backend.claimSteamKeyboard(keyboardClaimed)
    Component.onCompleted: {
        backend.claimSteamKeyboard(keyboardClaimed);
        followSteamKeyboard();
    }

    function openKeyboard() {
        if (before === null)
            before = { index: currentIndex, mode: keyboardPage.mode, blanked: blanked };
        if (currentIndex !== keyboardTab)
            returnIndex = currentIndex;
        keyboardPage.mode = 0;
        currentIndex = keyboardTab;
        blanked = false;
        if (idle.running)
            idle.restart();
    }
    function followSteamKeyboard() {
        if (backend.steamKeyboard) {
            keyboardGone.stop();
            if (keyboardClaimed)
                openKeyboard();
        } else {
            keyboardGone.restart();
        }
    }
    function selectTab(index) {
        const from = currentIndex;
        if (index === from)
            return;
        if (index === keyboardTab) {
            declined = false;
            if (backend.steamKeyboard) {
                openKeyboard();
                return;
            }
            returnIndex = from;
        } else if (from === keyboardTab) {
            declined = backend.steamKeyboard;
            before = null;
        }
        currentIndex = index;
    }
    function closeKeyboard() {
        if (backend.steamKeyboard && !declined)
            backend.steamKeyboardCommand("close");
        else
            currentIndex = returnIndex;
    }
    Connections {
        target: win.backend
        function onSteamKeyboardChanged() { win.followSteamKeyboard() }
    }
    // Steam closes and reopens its keyboard when focus moves between fields.
    Timer {
        id: keyboardGone
        interval: 250
        onTriggered: {
            win.declined = false;
            const last = win.before;
            win.before = null;
            if (last === null || win.currentIndex !== win.keyboardTab)
                return;
            win.currentIndex = last.index;
            keyboardPage.mode = last.mode;
            win.blanked = last.blanked;
        }
    }

    TabBar {
        id: tabBar
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        height: Theme.u(60)
        tabs: win.tabs
        currentIndex: win.currentIndex
        enabled: !win.blanked
        onSelected: i => win.selectTab(i)
    }

    Item {
        id: header
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.leftMargin: Theme.u(20)
        anchors.rightMargin: Theme.u(20)
        height: Theme.u(62)

        Repeater {
            model: win.tabs
            Label {
                required property int index
                required property var modelData
                readonly property bool current: index === win.currentIndex
                anchors.verticalCenter: parent.verticalCenter
                text: modelData.title
                size: 24
                strong: true
                opacity: current ? 1 : 0
                x: current ? 0 : (index < win.currentIndex ? -Theme.u(16) : Theme.u(16))
                Behavior on opacity { NumberAnimation { duration: current ? Theme.durPage : Theme.durFast; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
                Behavior on x { NumberAnimation { duration: Theme.durPage; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
            }
        }

        Row {
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            spacing: Theme.u(14)

            Rectangle {
                visible: win.backend.mock
                anchors.verticalCenter: parent.verticalCenter
                width: mockLabel.implicitWidth + Theme.u(14)
                height: Theme.u(22)
                radius: height / 2
                color: "#33ffc82c"
                Label { id: mockLabel; anchors.centerIn: parent; text: "MOCK DATA"; size: 10; strong: true; color: Theme.warn }
            }
            Icon {
                anchors.verticalCenter: parent.verticalCenter
                name: "wifi"
                width: Theme.u(20)
                height: width
                color: win.backend.wifiEnabled ? Theme.text : Theme.text3
                opacity: win.backend.wifiEnabled ? 1 : 0.5
            }
            Row {
                anchors.verticalCenter: parent.verticalCenter
                spacing: Theme.u(6)
                Label {
                    anchors.verticalCenter: parent.verticalCenter
                    text: Math.round(win.backend.batteryPercent) + "%"
                    size: 14
                    color: Theme.text2
                }
                BatteryIcon {
                    anchors.verticalCenter: parent.verticalCenter
                    percent: win.backend.batteryPercent
                    charging: win.backend.charging
                }
            }
            Label {
                id: clock
                anchors.verticalCenter: parent.verticalCenter
                size: 15
                strong: true
                property date now: new Date()
                text: Theme.clock(now)
                Timer {
                    interval: 1000
                    running: !win.blanked
                    triggeredOnStart: true
                    repeat: true
                    onTriggered: clock.now = new Date()
                }
            }
        }
    }

    Item {
        id: content
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: header.bottom
        anchors.bottom: tabBar.top
        anchors.leftMargin: Theme.u(16)
        anchors.rightMargin: Theme.u(16)
        clip: true
        enabled: !win.blanked

        QuickPage { anchors.fill: parent; pageIndex: 0; currentIndex: win.currentIndex; backend: win.backend; onBlankRequested: win.blanked = true }
        PerformancePage { anchors.fill: parent; pageIndex: 1; currentIndex: win.currentIndex; backend: win.backend }
        LightingPage { anchors.fill: parent; pageIndex: 2; currentIndex: win.currentIndex; backend: win.backend }
        MonitorPage { anchors.fill: parent; pageIndex: 3; currentIndex: win.currentIndex; backend: win.backend }
        RecordingPage { anchors.fill: parent; pageIndex: 4; currentIndex: win.currentIndex; backend: win.backend }
        SettingsPage { id: settingsPage; anchors.fill: parent; pageIndex: win.settingsTab; currentIndex: win.currentIndex; backend: win.backend }
        KeyboardPage {
            id: keyboardPage
            objectName: "keyboard-page"
            anchors.fill: parent
            pageIndex: win.keyboardTab
            currentIndex: win.currentIndex
            backend: win.backend
            onCloseRequested: win.closeKeyboard()
        }
    }

    // Black draws no power on an OLED panel; any tap brings the dashboard back.
    Rectangle {
        anchors.fill: parent
        color: "#000000"
        visible: opacity > 0
        opacity: win.blanked ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: Theme.durPage; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }
        TapHandler { onTapped: win.blanked = false }
    }

    // Above everything, so every touch resets the dim timer; it never takes the touch.
    Item {
        anchors.fill: parent
        z: 1000
        PointHandler {
            objectName: "activity"
            target: null
            grabPermissions: PointerHandler.ApprovesTakeOverByAnything
            onActiveChanged: if (active && idle.running) idle.restart()
        }
    }
}
