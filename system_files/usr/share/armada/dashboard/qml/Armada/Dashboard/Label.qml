import QtQuick

Text {
    property int size: 14
    property bool strong: false
    color: Theme.text
    font.family: Theme.fontFamily
    font.pixelSize: Theme.u(size)
    font.weight: strong ? Font.DemiBold : Font.Normal
    elide: Text.ElideRight
    verticalAlignment: Text.AlignVCenter
}
