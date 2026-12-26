import QtQuick

Page {
    id: page
    objectName: "recording-page"
    required property QtObject backend
    readonly property QtObject recorder: backend.recorder
    readonly property var info: recorder.state
    readonly property bool usable: recorder.ready
    readonly property bool inGame: usable && info.game !== ""
    readonly property bool recording: usable && info.since > 0
    readonly property var lengths: [10, 30, 60, 120, 300]
    readonly property var qualities: ["low", "medium", "high", "ultra"]
    property real now: Date.now()
    property bool justSaved: false

    function length(seconds) { return seconds < 60 || seconds % 60 ? seconds + " s" : seconds / 60 + " min" }
    function clock(seconds) {
        const pad = n => String(n).padStart(2, "0");
        const s = Math.max(0, Math.floor(seconds));
        return (s >= 3600 ? Math.floor(s / 3600) + ":" + pad(Math.floor(s / 60) % 60) : Math.floor(s / 60)) + ":" + pad(s % 60);
    }

    Timer { interval: 500; repeat: true; running: page.active && page.recording; triggeredOnStart: true; onTriggered: page.now = Date.now() }
    Timer { id: savedNote; interval: 2500; onTriggered: page.justSaved = false }
    Connections {
        target: page.recorder
        function onSaved() { page.justSaved = true; savedNote.restart() }
    }

    Card {
        width: parent.width
        padding: Theme.u(12)
        tint: page.usable && page.info.flashback ? "#552a6fb8" : "transparent"
        spacing: Theme.u(10)

        ToggleRow {
            objectName: "flashback-toggle"
            label: "Flashback"
            icon: "rewind"
            divider: false
            enabled: page.usable
            checked: page.info.flashback === true
            onToggled: on => page.recorder.set({ flashback: on })
        }

        Rectangle {
            id: saveButton
            objectName: "flashback-save"
            readonly property bool can: page.inGame && page.info.flashback && !page.recorder.busy
            width: parent.width
            height: Theme.u(60)
            radius: Theme.radius
            enabled: can
            opacity: can || page.recorder.busy || page.justSaved ? 1 : 0.5
            color: saveTap.pressed ? "#ffffff" : page.usable && page.info.flashback ? Theme.accent : Theme.track
            Behavior on color { ColorAnimation { duration: saveTap.pressed ? 0 : Theme.durBase; easing.type: Easing.BezierSpline; easing.bezierCurve: Theme.ease } }

            Row {
                anchors.centerIn: parent
                spacing: Theme.u(12)
                Icon {
                    anchors.verticalCenter: parent.verticalCenter
                    name: page.justSaved ? "check" : "rewind"
                    width: Theme.u(28)
                    height: width
                    color: saveTap.pressed ? Theme.bg : "#ffffff"
                }
                Label {
                    objectName: "flashback-label"
                    anchors.verticalCenter: parent.verticalCenter
                    size: 20
                    strong: true
                    color: saveTap.pressed ? Theme.bg : "#ffffff"
                    text: !page.usable ? "Waiting for Steam" : page.info.saving ? "Saving..." : page.justSaved ? "Saved"
                        : !page.info.flashback ? "Flashback is off" : !page.inGame ? "Start a game"
                        : "Save last " + page.length(page.info.seconds)
                }
            }
            TapHandler { id: saveTap; onTapped: page.recorder.save() }
        }

        SegmentedControl {
            objectName: "flashback-length"
            readonly property var steps: page.lengths.indexOf(page.info.seconds) >= 0 ? page.lengths
                : page.lengths.concat([page.info.seconds]).sort((a, b) => a - b)
            enabled: page.usable
            opacity: enabled ? 1 : 0.5
            model: steps.map(page.length)
            currentIndex: steps.indexOf(page.info.seconds)
            onActivated: i => page.recorder.set({ seconds: steps[i] })
        }
        Label {
            objectName: "recording-error"
            visible: text !== ""
            width: parent.width
            text: page.recorder.error
            size: 12
            color: Theme.warn
            wrapMode: Text.WordWrap
            elide: Text.ElideNone
        }
    }

    Card {
        width: parent.width
        spacing: Theme.u(10)

        SettingRow {
            label: page.recording ? "Recording" : "Record"
            icon: "record"
            divider: false
            Row {
                spacing: Theme.u(14)
                Label {
                    objectName: "recording-time"
                    anchors.verticalCenter: parent.verticalCenter
                    visible: page.recording
                    text: page.clock((page.now - page.info.since) / 1000)
                    size: 18
                    strong: true
                }
                SteamButton {
                    objectName: "recording-button"
                    enabled: page.recording || (page.inGame && !page.recorder.busy)
                    text: page.recording ? "Stop" : "Start"
                    fill: page.recording ? Theme.hot : "#26ffffff"
                    onClicked: page.recorder.record(!page.recording)
                }
            }
        }
        Row {
            width: parent.width
            spacing: Theme.u(10)
            SegmentedControl {
                objectName: "recording-quality"
                width: (parent.width - parent.spacing) * 0.64
                enabled: page.usable
                opacity: enabled ? 1 : 0.5
                model: page.qualities.map(Theme.capital)
                currentIndex: Math.max(0, page.qualities.indexOf(page.info.quality))
                onActivated: i => page.recorder.set({ quality: page.qualities[i] })
            }
            SegmentedControl {
                objectName: "recording-fps"
                width: (parent.width - parent.spacing) * 0.36
                enabled: page.usable
                opacity: enabled ? 1 : 0.5
                model: ["30 FPS", "60 FPS"]
                currentIndex: page.info.fps > 30 ? 1 : 0
                onActivated: i => page.recorder.set({ fps: i ? 60 : 30 })
            }
        }
    }

    Card {
        width: parent.width
        title: "Clips"
        visible: page.usable

        Grid {
            id: grid
            width: parent.width
            columns: 3
            spacing: Theme.u(10)
            visible: page.recorder.clips.length > 0
            readonly property real cell: (width - spacing * (columns - 1)) / columns

            Repeater {
                model: page.recorder.clips
                Item {
                    id: clip
                    required property var modelData
                    required property int index
                    objectName: "clip-" + index
                    width: grid.cell
                    height: art.height + Theme.u(24)
                    opacity: clipTap.pressed ? 0.6 : 1
                    Behavior on opacity { NumberAnimation { duration: Theme.durFast } }

                    Rectangle {
                        id: art
                        width: parent.width
                        height: Math.round(width * 9 / 16)
                        radius: Theme.radius
                        color: Theme.track
                        Icon { anchors.centerIn: parent; visible: picture.status !== Image.Ready; name: "record"; color: Theme.text3 }
                        Image {
                            id: picture
                            objectName: "thumb-" + clip.index
                            anchors.fill: parent
                            source: clip.modelData.thumb || ""
                            fillMode: Image.PreserveAspectCrop
                            asynchronous: true
                            clip: true
                        }
                        Rectangle {
                            anchors.right: parent.right
                            anchors.bottom: parent.bottom
                            anchors.margins: Theme.u(4)
                            width: duration.implicitWidth + Theme.u(8)
                            height: Theme.u(18)
                            radius: Theme.radius
                            color: "#b3000000"
                            Label { id: duration; anchors.centerIn: parent; text: page.clock(clip.modelData.seconds); size: 11; strong: true }
                        }
                    }
                    Label { anchors.top: art.bottom; anchors.topMargin: Theme.u(4); width: parent.width; text: clip.modelData.name; size: 12; color: Theme.text2 }
                    TapHandler { id: clipTap; onTapped: page.recorder.open(clip.modelData.id) }
                }
            }
        }
        Label {
            visible: page.recorder.clips.length === 0
            text: page.info.loading ? "Loading..." : "No clips yet"
            size: 14
            color: Theme.text3
        }
        Row {
            width: parent.width
            spacing: Theme.u(10)
            SteamButton { objectName: "open-media"; width: (parent.width - parent.spacing) / 2; text: "Open Media"; onClicked: page.recorder.open("media") }
            SteamButton { width: (parent.width - parent.spacing) / 2; text: "Button combos"; onClicked: page.recorder.open("settings") }
        }
    }
}
