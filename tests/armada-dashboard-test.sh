#!/usr/bin/env bash

set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
SHELL_SCRIPT="$ROOT/system_files/usr/libexec/armada/bottom-shell"
QML="$ROOT/system_files/usr/share/armada/dashboard/qml/Armada/Dashboard"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

fail() {
    echo "armada-dashboard-test: $*" >&2
    exit 1
}

# Each QML file is listed in the module's qmldir, and nothing else is.
listed=$(awk 'NF >= 3 && $NF ~ /\.qml$/ {print $NF}' "$QML/qmldir" | sort)
present=$(cd "$QML" && ls *.qml | sort)
[[ "$listed" == "$present" ]] || fail "qmldir and QML files differ"

printf '#!/bin/sh\necho "dashboard $*"; env\n' >"$tmp/dashboard"
printf '#!/bin/sh\necho "plasma $*"\n' >"$tmp/plasma"
chmod +x "$tmp/dashboard" "$tmp/plasma"
run() {
    ARMADA_BOTTOM_SHELL_FILE="$tmp/choice" ARMADA_DASHBOARD="$tmp/dashboard" ARMADA_PLASMA_SESSION="$tmp/plasma" \
        LD_PRELOAD=/steam/overlay.so WAYLAND_DISPLAY=gamescope-secondary LC_TIME=C "$@" bash "$SHELL_SCRIPT"
}

# The dashboard is the default, in a clean environment, full screen.
out=$(run)
grep -qx 'dashboard --fullscreen' <<<"$out" || fail "dashboard is not the default"
grep -qx 'WAYLAND_DISPLAY=gamescope-secondary' <<<"$out" || fail "lost the bottom display"
grep -qx 'LC_TIME=C' <<<"$out" || fail "lost locale settings"
grep -q '^QT_QPA_PLATFORM=wayland;xcb$' <<<"$out" || fail "no Qt platform"
! grep -q '^LD_PRELOAD=' <<<"$out" || fail "kept Steam's preload"

echo plasma >"$tmp/choice"
[[ "$(run)" == "plasma bottom" ]] || fail "plasma choice ignored"
echo dashboard >"$tmp/choice"
rm "$tmp/dashboard"
[[ "$(run)" == "plasma bottom" ]] || fail "no fallback when the dashboard is missing"

bash -n "$SHELL_SCRIPT"
sh -n "$ROOT/system_files/usr/bin/armada-dashboard"
printf 'armada-dashboard tests passed\n'
