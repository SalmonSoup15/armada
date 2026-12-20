#!/usr/bin/env python3
"""Stand-in for armada-powerd on the session bus, for sync tests.

Serves org.armada.Power1 and the steamos-manager interfaces Steam reaches it
through, from the XML and REMOTE_PROPS in armada-powerd itself, so names and
types cannot drift. Writable properties update and emit PropertiesChanged on
every interface that carries them, like powerd. Fan telemetry ticks once a
second. Manual GPU clocks below 300 MHz are refused, to exercise failed writes.
"""
import re
import sys

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

POWERD = sys.argv[1]
source = open(POWERD, encoding="utf-8").read()
names = dict(re.findall(r'^(IFACE\w*) = "([^"]+)"', source, re.M))
xml = re.search(r'^XML = f"""(.*?)^"""', source, re.M | re.S).group(1)
xml = xml.replace("{{", "{").replace("}}", "}")
for key, value in names.items():
    xml = xml.replace("{" + key + "}", value)
node = Gio.DBusNodeInfo.new_for_xml(xml)
remote_src = re.search(r"^REMOTE_PROPS = (\{.*?^\})", source, re.M | re.S).group(1)
REMOTE = eval(remote_src, {}, dict(names))

LABELS = {"eco": "Eco", "balanced": "Balanced", "performance": "Performance"}
props = {
    "AvailableProfiles": GLib.Variant("as", list(LABELS.values())),
    "Profile": GLib.Variant("s", "Balanced"),
    "SuggestedDefaultProfile": GLib.Variant("s", "Balanced"),
    "AvailableGpuPerformanceLevels": GLib.Variant("as", ["auto", "manual"]),
    "GpuPerformanceLevel": GLib.Variant("s", "auto"),
    "ManualGpuClock": GLib.Variant("u", 680),
    "ManualGpuClockMin": GLib.Variant("u", 220),
    "ManualGpuClockMax": GLib.Variant("u", 680),
    "AvailableCpuScalingGovernors": GLib.Variant("as", ["conservative", "ondemand", "performance", "schedutil"]),
    "CpuScalingGovernor": GLib.Variant("s", "conservative"),
    "FanMode": GLib.Variant("s", "managed"),
    "FanPwm": GLib.Variant("u", 51),
    "FanRpm": GLib.Variant("u", 1200),
    "Temperature": GLib.Variant("u", 50),
}
conn = None


def emit_on(iface_name, changed):
    conn.emit_signal(None, "/org/armada/Power", "org.freedesktop.DBus.Properties", "PropertiesChanged",
                     GLib.Variant("(sa{sv}as)", (iface_name, changed, [])))


def emit(changed):
    emit_on(names["IFACE"], changed)
    for remote_iface, mapping in REMOTE.items():
        mapped = {remote: changed[native] for remote, native in mapping.items() if native in changed}
        if mapped:
            emit_on(remote_iface, mapped)


def native(iface_name, prop):
    return REMOTE.get(iface_name, {}).get(prop, prop)


def on_call(_c, _sender, _path, _iface, method, _params, invocation):
    if method == "GetStatus":
        status = {k.lower(): v for k, v in props.items()}
        invocation.return_value(GLib.Variant("(a{sv})", (status,)))
    else:
        invocation.return_value(None)


def on_get(_c, _sender, _path, iface_name, prop):
    return props[native(iface_name, prop)]


def on_set(_c, _sender, _path, iface_name, prop, value):
    prop = native(iface_name, prop)
    if prop == "ManualGpuClock" and value.get_uint32() < 300:
        return False
    if prop == "Profile":
        label = value.get_string()
        label = LABELS.get(label.lower(), label)
        if label not in LABELS.values():
            return False
        value = GLib.Variant("s", label)
    props[prop] = value
    emit({prop: value})
    return True


def tick():
    temp = props["Temperature"].get_uint32() + 1
    props["Temperature"] = GLib.Variant("u", temp)
    props["FanPwm"] = GLib.Variant("u", min(255, 51 + (temp - 50) * 8))
    emit({"Temperature": props["Temperature"], "FanPwm": props["FanPwm"]})
    return True


def on_bus(c, _name):
    global conn
    conn = c
    for iface_name in [names["IFACE"], *REMOTE]:
        c.register_object("/org/armada/Power", node.lookup_interface(iface_name), on_call, on_get, on_set)


Gio.bus_own_name(Gio.BusType.SESSION, "org.armada.Power", Gio.BusNameOwnerFlags.NONE,
                 on_bus, lambda *_: print("fake-powerd: ready", flush=True), None)
GLib.timeout_add(1000, tick)
GLib.MainLoop().run()
