import QtQuick

// One environment variable, typed on this screen's own keyboard.
Sheet {
    id: editor
    property string original: ""
    property bool existing: false
    property Item field: nameInput
    readonly property bool valid: /^[A-Za-z_][A-Za-z0-9_]*$/.test(nameInput.text)
    signal saved(string name, string value)
    signal removed(string name)

    fills: true
    panelWidth: Theme.u(640)
    title: existing ? "Edit variable" : "Add variable"

    function edit(name, value, isExisting) {
        original = name;
        existing = isExisting;
        nameInput.text = name;
        valueInput.text = value;
        field = isExisting ? valueInput : nameInput;
        field.cursorPosition = field.text.length;
        board.reset();
        if (!isExisting)
            board.lockShift();
        open = true;
    }

    function type(text) {
        if (field.selectedText)
            field.remove(field.selectionStart, field.selectionEnd);
        const at = field.cursorPosition;
        if (text === "backspace") {
            if (at > 0) field.remove(at - 1, at);
        } else if (text === "Del") {
            field.remove(at, at + 1);
        } else if (text === "left") {
            field.cursorPosition = Math.max(0, at - 1);
        } else if (text === "right") {
            field.cursorPosition = Math.min(field.length, at + 1);
        } else if (text === "Tab" || (text === "enter" && field === nameInput)) {
            field = field === nameInput ? valueInput : nameInput;
            board.reset();
        } else if (text === "enter") {
            if (valid) save.clicked();
        } else if (text === "Esc") {
            dismissed();
        } else if (text.length === 1) {
            // Names take no spaces or symbols; a space becomes the usual underscore.
            const typed = field === nameInput ? text.replace(/[ -]/, "_").replace(/\W/, "") : text;
            if (typed) field.insert(at, typed);
        }
    }

    component Field: Rectangle {
        property alias input: input
        property alias text: input.text
        property string caption
        property bool current: false
        signal picked()
        width: parent.width
        height: Theme.u(44)
        radius: Theme.radius
        color: Theme.card
        border.width: current ? Theme.u(2) : 0
        border.color: Theme.accent
        Label {
            x: Theme.u(12)
            anchors.verticalCenter: parent.verticalCenter
            text: parent.caption
            size: 13
            color: Theme.text3
        }
        TextInput {
            id: input
            anchors.left: parent.left
            anchors.leftMargin: Theme.u(70)
            anchors.right: parent.right
            anchors.rightMargin: Theme.u(12)
            anchors.verticalCenter: parent.verticalCenter
            color: Theme.text
            font.family: Theme.fontFamily
            font.pixelSize: Theme.u(16)
            clip: true
            maximumLength: 4096
            cursorVisible: parent.current
            cursorDelegate: Rectangle {
                width: Theme.u(2)
                color: Theme.accent
                visible: input.cursorVisible
            }
            onActiveFocusChanged: cursorVisible = Qt.binding(() => parent.current)
        }
        MouseArea {
            anchors.fill: parent
            onClicked: mouse => {
                parent.picked();
                input.cursorPosition = input.positionAt(mouse.x - input.x, 0);
            }
        }
    }

    Field { id: nameField; caption: "Name"; current: editor.field === nameInput; onPicked: editor.field = nameInput }
    Field { id: valueField; caption: "Value"; current: editor.field === valueInput; onPicked: editor.field = valueInput }
    readonly property TextInput nameInput: nameField.input
    readonly property TextInput valueInput: valueField.input

    Item {
        id: actions
        width: parent.width
        height: save.height
        SteamButton {
            visible: editor.existing
            objectName: "env-remove"
            text: "Remove"
            onClicked: editor.removed(editor.original)
        }
        Row {
            anchors.right: parent.right
            spacing: Theme.u(8)
            SteamButton { text: "Cancel"; onClicked: editor.dismissed() }
            SteamButton {
                id: save
                objectName: "env-save"
                text: "Save"
                fill: Theme.accent
                enabled: editor.valid
                onClicked: editor.saved(nameInput.text, valueInput.text)
            }
        }
    }

    TouchKeyboard {
        id: board
        objectName: "env-keyboard"
        backend: null
        width: parent.width
        height: parent.height - y
        onTyped: text => editor.type(text)
    }
}
