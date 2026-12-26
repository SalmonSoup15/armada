import QtQuick

// Passes on at most one value per interval, always ending with the latest.
QtObject {
    id: throttle
    property int interval: 120
    property var pending
    signal fire(var value)

    function push(value) {
        pending = value;
        if (!timer.running)
            timer.start();
    }

    property Timer timer: Timer {
        interval: throttle.interval
        onTriggered: throttle.fire(throttle.pending)
    }
}
